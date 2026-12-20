# GitHub Publishing Metadata & Community Field Report

## 1. Recommended Repository Metadata
- **Repository Name**: `rx7900xtx-qwen4-strata-tuning`
- **One-Line Description**:
  > Reproducible tuning kit, OCuLink PCIe diagnostics, `r13rpw2` patches, and same-methodology benchmarks for Qwen4-35B-A3B on AMD RX 7900 XTX (Linux ROCm 7.1 & Windows 11 Dual GPU) vs. RTX 5060 Ti 16G (Basalt NVFP4).
- **GitHub Topics**:
  `amd`, `rx7900xtx`, `rdna3`, `gfx1100`, `rocm`, `strata`, `qwen4`, `moe`, `oculink`, `egpu`, `llm-inference`, `benchmarks`

---

## 2. Ready-to-Post English Field Report (for `Niko1221/Strata` / `nicejunjie/Strata-rdna3` Discussions or Issues)

### Title
**Field Report: RX 7900 XTX (`gfx1100`) Linux ROCm 7.1 (OCuLink eGPU) + `r13rpw2` Patches on Qwen4-35B-A3B — From `0.9 GB/s` / `107 tok/s` to `7.1 GB/s` / `183.8 tok/s` (Same-Methodology vs. RTX 5060 Ti 16G Basalt NVFP4)**

### Body
Sharing a reproducible field report and tuning kit from testing `Qwen4-35B-A3B` (`UD-Q4_K_M`, 256K `int8` KV, New MTP 12-07) on a single **RX 7900 XTX 24 GiB (`gfx1100`)** over OCuLink under **Linux (Fedora 44 / ROCm 7.1)**, compared under the exact same benchmark script against **Windows 11 Dual RX 7900 XTX** and **RTX 5060 Ti 16G (Basalt `v0.10.0`, `NVFP4`)**:

1. **OCuLink PCIe Root-Port Downgrade Trap (`0.9 → 7.1 GB/s`, 7.9×)**:
   - Even when the GPU endpoint reports `16.0 GT/s x16`, the upstream OCuLink root port can silently downgrade to `PCIe 1.0 x4 (2.5 GT/s)`, causing Strata `PCIe probe: 0.9 GB/s` and `pcie_frac 0.01`.
   - Adding `iommu=pt`, cleaning PCIe gold fingers, and cold-booting dock-first (3–5s) restored full **`16.0 GT/s x4` (AER=0)** and `PCIe probe: 7.1 GB/s` (`pcie_frac 0.05`).
   - On identical `v0.2.33` settings (`reserve=1500, PF=4096, S4/P50`), this alone lifted **PF 4K `365 → 2,332 tok/s` (+539%)**, **PF 16K `455 → 3,019 tok/s` (+564%)**, and **Struct Decode `107.2 → 140.5 tok/s` (+31%)**.

2. **`r13rpw2` Patches on Linux ROCm 7.1 (`gfx1100`)**:
   - Porting the 3 `r13rpw2` switches (`STRATA_GR_DOWN_RPW=2`, `STRATA_COMMIT_ASYNC_MGPU=1`, `STRATA_GU_G2=0`) plus safe RDNA3 flags (`STRATA_RDNA_Q6K=1`, `STRATA_MTP_QFUSE=1`, `STRATA_MTP_MULTICOPY=1`, `STRATA_VERIFY_COHERENT=1`, keeping `STRATA_GR_RDNA=0` and Windows Wave-2 flags `0`) delivered another **+21%–25% Decode**:
     - **`R13_A_safe`** (`res=1500, PF auto:32768, S4/P50`, no `--kv-grow`): Conv **`154.6`**, Struct **`174.9`**, Prose **`150.7 tok/s`** (Pred), PF 4K `2,860` / 16K `3,177 tok/s`, **5/5 Arith + 6/6 NIAH (8K/16K) + JSON `tool_calls` ALL PASS**, `1,292 MiB` free VRAM.
     - **`R13_B_fast`** (`--kv-grow, res=512, PF auto:32768, S5/P45`): Conv **`155.6`**, Struct **`183.9`**, Prose **`150.2 tok/s`** (Pred), Hit **`99.5%`**, **5/5 Arith PASS**, zero OOM.
   - Bonus: `r13rpw2` also eliminated an arithmetic regression we observed on upstream `v0.2.33` under `--kv-grow --vram-reserve-mib 512` (where `999+2048-513` failed with `enable_thinking=False`). Note that combining `--spec 6` with `--kv-grow --vram-reserve-mib 512` still OOMs at 16K prefill (`292 MiB` free) and should be avoided on 24G cards.

3. **Objective Perspective vs. RTX 5060 Ti 16G (Basalt `v0.10.0`, `NVFP4`)**:
   - Under the exact same script, RTX 5060 Ti 16G (`Qwen4-35B-A3B-NVFP4.basalt` = `32.02 GiB` on disk, `63.1%` experts resident in VRAM, `97.1%–98.5%` hit) hits Conv `179.0` / Struct `256.4` / Prose `177.2 tok/s` and PF 16K `9,705 tok/s`.
   - Since single-op RDNA3 Decode GEMV already hits `93.6%–98.4%` of 960 GB/s peak bandwidth, rewriting GEMV bandwidth kernels yields ~0% end-to-end gain; the remaining Prefill gap (~3×) is fundamentally Blackwell's hardware FP4 Tensor Core advantage.

Full configs, `check_oculink_pcie.sh`, patch scripts, and stdlib benchmark runner are published in this repo under MIT license.
