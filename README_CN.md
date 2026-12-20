# RX 7900 XTX (`gfx1100`) 运行 Qwen4-35B-A3B 调优套件、排雷手册与同口径基准

[English Main README (README.md)](./README.md)

本项目面向 **AMD Radeon RX 7900 XTX 24 GiB (`gfx1100`)** 用户（覆盖 **Linux ROCm 7.1 单卡 / OCuLink 扩展坞** 与 **Windows 11 无 P2P 双卡 48 GiB**），提供一套经过原始日志严格核验的 `Qwen4-35B-A3B` 调优配置、OCuLink 链路排障脚本、`r13rpw2` 补丁集、同口径压测工具，以及与 **RTX 5060 Ti 16G (Basalt `v0.10.0` `NVFP4`)** 的客观三方对照。

---

## 核心结论与三类差距归因

### 1. 先查 PCIe 全链路，再调引擎参数
OCuLink 外接显卡极易出现“显卡端显示 `16.0 GT/s x16`，但主板根口 `Root Port <-> Switch` 悄悄掉到 **PCIe 1.0 x4 (`2.5 GT/s`)**”的假象，导致实测 H2D 仅 **`0.9 GB/s`**。通过 **橡皮清洁显卡金手指 + 顺序冷启（先开扩展坞等 3–5 秒再开主机）+ 内核写入 `iommu=pt`**，实测 Strata `PCIe probe` 从 **`0.9 GB/s` 暴涨至 `7.1 GB/s`（7.9×）**，同配置下 4K/16K Prefill 直接暴涨 **+539% / +564%**（`455 → 3,019 tok/s`），Decode 同步提升 **+15%–34%**。

### 2. 补齐 `r13rpw2` 补丁：Linux 单卡 7900 XTX 再涨 +21%–25% 且修复算术回归
- **`R13_A_safe`**（`res=1500, PF auto:32768, S4/P50`, 无 `--kv-grow`）：**Conv `154.60` / Struct `174.90` / Prose `150.70` tok/s (Pred)**，PF 4K `2,860` / 16K `3,177 tok/s`，**5 题算术 5/5 + 8K/16K NIAH 6/6 + JSON `tool_calls` 全部通过**，空闲显存 `1,292 MiB`。
- **`R13_B_fast`**（`--kv-grow, res=512, PF auto:32768, S5/P45`）：**Conv `155.55` / Struct `183.85` / Prose `150.15` tok/s (Pred)**，Hit **`99.5%`**，**算术门 5/5 通过**，零 OOM。

### 3. 客观归因：RX 7900 XTX 与 RTX 5060 Ti 16G 的真实差距来源
**重要事实澄清**：RTX 5060 Ti 16G 运行的 `Qwen4-35B-A3B-NVFP4.basalt` 磁盘体积为 **`32.02 GiB`**（总装载 `40.5 GiB`，显存仅驻留 **`63.1%`** 路由专家，缓存命中率 `97.1%–98.5%`），**并非“16 GiB 全显存常驻”**。真实差距来自三层叠加：
1. **物理链路 / 系统层可救回的**：OCuLink 掉速至 Gen1 x4（`0.9 → 7.1 GB/s`）、Linux `iommu=pt`，以及 Windows WDDM 显存驱逐保护铁律（显示卡预留 ~4500 MiB / 无头卡预留 ~3072 MiB）。
2. **软件补丁 / 引擎层可继续挖的**：`r13rpw2` 三个补丁（`STRATA_GR_DOWN_RPW=2`、`STRATA_COMMIT_ASYNC_MGPU=1`、`STRATA_GU_G2=0`）与 Linux 融合 Decode 核（参见 [`nicejunjie/Strata-rdna3`](https://github.com/nicejunjie/Strata-rdna3) 社区探索及本仓库实测数据）。
3. **不可跨越的硬件边界**：RDNA3 缺少原生 FP4/FP8 Tensor Core，导致 16K Prefill 存在 ~3 倍算力代差（`3,177` vs `9,705 tok/s`）；同时微基准已实证 `gfx1100` 单算子 Decode GEMV 带宽利用率已达理论峰值 **93.6%–98.4%**，**提醒社区不要再盲目重写 RDNA3 GEMV 带宽核**。

---

## 三方同口径实测汇总

统一采用 [`benchmarks/bench_qwen4_matrix.py`](./benchmarks/bench_qwen4_matrix.py) 实测（`temperature=0`，1 次预热 + 2 次计量，256K `int8` KV）。详细记录见 [`benchmarks/results_summary.md`](./benchmarks/results_summary.md)。

| 实验配置 | 链路 / 引擎 | Conv (Pred / Wall) | Struct (Pred / Wall) | Prose (Pred / Wall) | PF 4K | PF 16K | Hit% | 门禁结果 |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: | :---: | :--- |
| `Gen1_A_base`（Linux 单卡 7900 XTX） | Gen1 x4 (`0.9 GB/s`), `v0.2.33` | 107.55 / 100.49 | 107.15 / 102.76 | 107.75 / 103.56 | 365.1 | 454.6 | 97.4% | NIAH 6/6 PASS |
| `G4_A_base`（Linux 单卡 7900 XTX） | Gen4 x4 (`7.1 GB/s`), `v0.2.33` | 125.85 / 123.42 | 140.45 / 137.72 | 124.00 / 122.22 | 2,331.9 | 3,018.7 | 98.5% | 算术 5/5 PASS |
| `G4_B1E2_champ`（Linux 单卡 7900 XTX） | Gen4 x4 (`7.1 GB/s`), `v0.2.33` | 137.10 / 134.91 | 138.75 / 136.31 | 120.30 / 118.62 | 2,893.7 | 3,185.9 | 99.6% | NIAH 6/6 & Tool PASS；**算术 4/5 ❌** |
| `G4_B1E2_S6_P40`（Linux 单卡 7900 XTX） | Gen4 x4 (`7.1 GB/s`), `v0.2.33` | 118.80 / 117.17 | 152.75 / 149.98 | 122.95 / 121.17 | 2,905.6 | ⚠️ 16K OOM | 99.3% | 算术 4/5 ❌ / 16K OOM 重启 |
| **`R13_A_safe`（Linux 单卡 7900 XTX）** 🏆 | **Gen4 x4 (`7.1 GB/s`), `r13rpw2`** | **154.60 / 152.10** | **174.90 / 171.75** | **150.70 / 148.30** | **2,859.6** | **3,177.1** | 97.5% | **算术 5/5 + NIAH 6/6 + Tool 全 PASS ✅** |
| **`R13_B_fast`（Linux 单卡 7900 XTX）** 🚀 | **Gen4 x4 (`7.1 GB/s`), `r13rpw2`** | **155.55 / 152.68** | **183.85 / 180.29** | **150.15 / 147.81** | **2,882.1** | **3,173.8** | **99.5%** | **算术 5/5 PASS ✅**（零 OOM） |
| **Win11 双卡 7900 XTX 48G（无 P2P）** | Strata `r13rpw2`, `UD-IQ4_XS` 1M | 166.8–184.1 (MED) | 224.3–252.2 (CODE5) | — | — | 4,636–5,243 (26K–53K) | — | 生产已验收 |
| **Win11 单卡 RTX 5060 Ti 16G** | Basalt `v0.10.0`, `NVFP4` (`32.02 GiB`) | **179.00** | **256.35** | **177.15** | **7,660.6** | **9,705.3** | 97.1%–98.5% | NIAH 6/6 PASS（63.1% 专家驻留显存） |

---

## 排雷红线（务必遵守）
1. **ROCm 7.1 (`gfx1100`) 环境变量红线**：保持 `STRATA_GR_RDNA=0`、`ROCR_VISIBLE_DEVICES=0`、`--mtp-hnorm stream --mtp-q4 all`；**严禁设置 `HSA_OVERRIDE_GFX_VERSION`**；显式将 6 个 Windows Wave-2 开关（`STRATA_PF_FUSED`、`STRATA_PF_F16`、`STRATA_PF_DM16`、`STRATA_PF_P1A`、`STRATA_PF_P1A_L2`、`STRATA_HIP_FAST_DEC`）设为 `0`。
2. **严禁在加载 `amdgpu` 驱动时用 `setpci` 软触发 PCIe Link Retrain**：带 PCIe Switch 的扩展坞极易触发 Surprise Down 导致内核死机，务必断电物理重插并按“先开扩展坞等 3–5 秒 → 再开主机”顺序冷启。
3. **如实记录的已知边界**：
   - 原版 `v0.2.33` 开启 `--kv-grow --vram-reserve-mib 512` 在关闭 thinking 的 5 题算术门中稳定回归至 `4/5`（Q3 `999+2048-513` 错答 `2434`/`1734`）；补齐 `r13rpw2` 后已恢复 `5/5`。
   - 单卡 24G 不可同时叠加 `--kv-grow --vram-reserve-mib 512` 与 `--spec 6`（加载后仅剩 `292 MiB` 空闲显存，16K Prefill 会触发 `no memory for the activations` OOM 重启）。

---

## 目录说明
- [`diagnostics/check_oculink_pcie.sh`](./diagnostics/check_oculink_pcie.sh)：只读一键排查全 PCIe 拓扑（`Root Port -> Switch -> GPU`）、AER 报错、`iommu=pt` 与大页状态。
- [`configs/linux-single-7900xtx/`](./configs/linux-single-7900xtx/)：Linux 单卡 7900 XTX 脱敏配置模板（含 `G4_A_base` 稳态配置、`R13_A_safe` 全门禁冠军、`R13_B_fast` 峰值配置）。
- [`configs/windows-dual-7900xtx/`](./configs/windows-dual-7900xtx/)：Windows 双卡无 P2P 7900 XTX 脱敏配置模板（`UD-IQ4_XS` 1M 冠军与 `UD-Q4_K_M` 1M）。
- [`patches/windows-r13rpw2/`](./patches/windows-r13rpw2/)：参数化脱敏的 3 个补丁脚本（`patch_r6_commit.py`、`patch_r13_rpw.py`、`patch_r9_gu.py`）与编译说明。
- [`benchmarks/bench_qwen4_matrix.py`](./benchmarks/bench_qwen4_matrix.py)：零外部依赖的同口径压测与门禁验证脚本（Conv/Struct/Prose + 4K/16K PF + 8K/16K NIAH + 5 题算术门 + JSON `tool_calls` 门）。

---

## 致谢与生态定位
- 上游推理引擎：[`Niko1221/Strata`](https://github.com/Niko1221/Strata)
- RDNA3 社区内核探索：[`nicejunjie/Strata-rdna3`](https://github.com/nicejunjie/Strata-rdna3)
- 对标基线引擎（RTX 5060 Ti NVFP4）：[`jesdga95/basalt`](https://github.com/jesdga95/basalt)

## 开源协议
MIT License — 详见 [`LICENSE`](./LICENSE)。
