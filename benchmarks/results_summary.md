# Benchmark Results Summary (Same-Methodology Matrix)

All Linux single RX 7900 XTX and RTX 5060 Ti 16G runs below were measured using the exact same prompt suite, sampling (`temperature=0`, 1 warmup + 2 measured runs), 4K/16K mixed-code prefill, 8K/16K 3-needle strict-JSON NIAH, 5-question deterministic arithmetic gate (`enable_thinking=False`), and OpenAI `tool_calls` JSON closure gate (`benchmarks/bench_qwen4_matrix.py`).

## 1. Linux Single RX 7900 XTX 24G (ROCm 7.1, OCuLink eGPU, `UD-Q4_K_M`, 256K `int8` KV)

| Arm | Link / Build | Config Highlights | Conv (Pred / Wall) | Struct (Pred / Wall) | Prose (Pred / Wall) | PF 4K | PF 16K | Hit% | MTP Acc% | Gates (Arith / NIAH / Tool) |
| :--- | :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| `Gen1_A_base` | Gen1 x4 (`0.9 GB/s`), `v0.2.33` | `res=1500, PF=4096, S4/P50` | 107.55 / 100.49 | 107.15 / 102.76 | 107.75 / 103.56 | 365.1 | 454.6 | 97.4% | 68.6% | NIAH 6/6 PASS |
| `Gen1_B1_res512` | Gen1 x4 (`0.9 GB/s`), `v0.2.33` | `kv-grow, res=512, PF=4096, S4/P50` | 130.65 / 124.64 | 139.35 / 132.49 | 127.20 / 121.49 | 682.9 | 963.9 | 99.2% | 68.8% | — |
| `G4_A_base` | Gen4 x4 (`7.1 GB/s`), `v0.2.33` | `res=1500, PF=4096, S4/P50` | 125.85 / 123.42 | 140.45 / 137.72 | 124.00 / 122.22 | 2,331.9 | 3,018.7 | 98.5% | 67.1% | **Arith 5/5 PASS** |
| `G4_B1E2_champ` | Gen4 x4 (`7.1 GB/s`), `v0.2.33` | `kv-grow, res=512, PF auto:32768, S4/P50` | 137.10 / 134.91 | 138.75 / 136.31 | 120.30 / 118.62 | 2,893.7 | 3,185.9 | **99.6%** | 67.3% | Arith 4/5 ❌ / NIAH 6/6 PASS / Tool PASS |
| `G4_B1E2_S5_P45` | Gen4 x4 (`7.1 GB/s`), `v0.2.33` | `kv-grow, res=512, PF auto:32768, S5/P45` | 132.55 / 130.53 | 154.15 / 151.30 | 123.95 / 122.15 | 2,878.3 | **3,219.3** | 99.4% | 60.3% | Arith 4/5 ❌ |
| `G4_B1E2_S6_P40` | Gen4 x4 (`7.1 GB/s`), `v0.2.33` | `kv-grow, res=512, PF auto:32768, S6/P40` | 118.80 / 117.17 | 152.75 / 149.98 | 122.95 / 121.17 | 2,905.6 | ⚠️ OOM | 99.3% | 50.9% | Arith 4/5 ❌ / 16K OOM restart |
| **`R13_A_safe`** 🏆 | **Gen4 x4 (`7.1 GB/s`), `r13rpw2`** | **`res=1500, PF auto:32768, S4/P50`** | **154.60 / 152.10** | **174.90 / 171.75** | **150.70 / 148.30** | **2,859.6** | **3,177.1** | 97.5% | **68.6%** | **Arith 5/5 + NIAH 6/6 + Tool ALL PASS ✅** |
| **`R13_B_fast`** 🚀 | **Gen4 x4 (`7.1 GB/s`), `r13rpw2`** | **`kv-grow, res=512, PF auto:32768, S5/P45`** | **155.55 / 152.68** | **183.85 / 180.29** | **150.15 / 147.81** | **2,882.1** | **3,173.8** | **99.5%** | 61.5% | **Arith 5/5 PASS ✅** (Zero OOM) |

## 2. Three-Way Platform Comparison

| Platform & Engine | Weight Footprint & VRAM Residency | Conv (Pred) | Struct / Code (Pred) | Prose (Pred) | PF 4K | PF 16K | Est. Eff. VRAM BW Util. |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| **Linux Single RX 7900 XTX 24G** (ROCm 7.1, Strata `r13rpw2`, `UD-Q4_K_M`, Gen4 x4 `7.1 GB/s`) | 32.9 GiB weights; 73%–92% routed experts in VRAM (`97.5%–99.5%` hit) | `154.60 – 155.55` | `174.90 – 183.85` | `150.15 – 150.70` | `2,860 – 2,882` | `3,174 – 3,177` | ~39%–43% of 960 GB/s |
| **Windows 11 Dual RX 7900 XTX 48G** (No-P2P, Strata `r13rpw2`, `UD-IQ4_XS` 1M) | ~28 GiB weights across 2 GPUs (1M KV) | `166.8 – 184.1` (MEDIAN) | `224.3 – 252.2` (CODE5) | — | — | `4,636 – 5,243` (26K–53K) | ~20%–25% of 1,920 GB/s |
| **Windows 11 Single RTX 5060 Ti 16G** (Basalt `v0.10.0`, `NVFP4`, 256K `int8` KV + MTP) | **32.02 GiB** `.basalt` on disk (40.5 GiB loaded); **63.1%** routed experts in VRAM (`97.1%–98.5%` hit) | **`179.00`** | **`256.35`** | **`177.15`** | **`7,660.6`** | **`9,705.3`** | ~52%–85% of 448 GB/s |

## 3. Known Boundaries & Failure Modes Documented Honestly
1. **`v0.2.33` `--kv-grow` arithmetic regression**: All three `v0.2.33` arms using `--kv-grow --vram-reserve-mib 512` failed Q3 (`999+2048-513 = 2534`, answered `2434`/`1734`) with `enable_thinking=False`, whereas `r13rpw2` (`R13_B_fast`) passed **5/5** with the exact same `--kv-grow --vram-reserve-mib 512 --spec 5 --spec-min-p 0.45`.
2. **`--spec 6` + `--kv-grow --vram-reserve-mib 512` 16K Prefill OOM**: Leaves only ~292 MiB free VRAM after capturing the 8-token verify window, triggering `prefill: int8 experts: no memory for the activations` and engine restart. Do not combine `--spec 6` with `reserve=512` on single 24G cards.
