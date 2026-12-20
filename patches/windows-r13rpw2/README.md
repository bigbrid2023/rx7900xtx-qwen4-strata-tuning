# `r13rpw2` Patches for Strata (RX 7900 XTX / `gfx1100`)

These three minimal, env-gated patches were validated on both **Windows 11 dual RX 7900 XTX** and **Linux ROCm 7.1 single RX 7900 XTX** (`gfx1100`):

| Script | Env Switch | Target File(s) | Purpose & Verified Effect |
| :--- | :--- | :--- | :--- |
| `patch_r6_commit.py` | `STRATA_COMMIT_ASYNC_MGPU=1` | `engine/src/core/verify.cpp`, `engine/src/program/generate.cpp` | Enables asynchronous commit overlap on multi-GPU setups (and aligns verifier commit behavior). |
| `patch_r13_rpw.py` | `STRATA_GR_DOWN_RPW=2` | `engine/src/kernels/cuda/fused_gr.cu` | Adds `RPW=2` / `RPW=8` rows-per-warp instantiations to `gr_down_q8_fast_kernel` for better RDNA3 occupancy (`RPW=2` won on `gfx1100`). |
| `patch_r9_gu.py` | `STRATA_GU_G2=0\|1` | `engine/src/kernels/cuda/iq_kernels.cu` | Exposes an A/B toggle for gate/up kernel grid divisor (`0` = default 4-row path recommended on `gfx1100`). |

## Applicable Upstream Base
- Validated against Strata `r13rpw2` branch based on `03bb4f4` (`v0.1.72` era) and `Niko1221/Strata` / `nicejunjie/Strata-rdna3` RDNA3 builds.
- Note for Linux `v0.2.33` pack compatibility: if building the `03bb4f4`-era tree against a `v0.2.33` packed model containing GGUF-only shape rows (e.g., `blk.40.nextn.hc_head_down.weight` with `code_bits=8, dst_bytes=0`), port the `index_shape_only()` skip guard in `engine/src/program/generate.cpp`.

## Apply & Build (Linux ROCm 7.1 `gfx1100` Example)
```bash
python3 patch_r6_commit.py <STRATA_DIR>
python3 patch_r13_rpw.py <STRATA_DIR>
python3 patch_r9_gu.py <STRATA_DIR>

cmake -S <STRATA_DIR>/engine -B <STRATA_DIR>/build-r13rpw2-gfx1100 -G Ninja \
  -DCMAKE_BUILD_TYPE=Release \
  -DSTRATA_ENABLE_HIP=ON \
  -DCMAKE_HIP_ARCHITECTURES=gfx1100 \
  -DSTRATA_GEOMETRY=q4_lite \
  -DSTRATA_AMD_COMMUNITY_TUNING=ON

cmake --build <STRATA_DIR>/build-r13rpw2-gfx1100 -j
```

## Recommended Runtime Env (`gfx1100`)
- **Linux ROCm 7.1**: Keep `STRATA_GR_RDNA=0`, `ROCR_VISIBLE_DEVICES=0`, do **NOT** set `HSA_OVERRIDE_GFX_VERSION`, explicitly disable Windows Wave-2 flags (`STRATA_PF_FUSED=0`, `STRATA_PF_F16=0`, `STRATA_PF_DM16=0`, `STRATA_PF_P1A=0`, `STRATA_PF_P1A_L2=0`, `STRATA_HIP_FAST_DEC=0`), and enable:
  - `GPU_MAX_HW_QUEUES=8`
  - `STRATA_GR_DOWN_RPW=2`
  - `STRATA_GU_G2=0`
  - `STRATA_RDNA_Q6K=1`
  - `STRATA_MTP_QFUSE=1`
  - `STRATA_MTP_MULTICOPY=1`
  - `STRATA_VERIFY_COHERENT=1`
  - `STRATA_COMMIT_ASYNC_MGPU=1`
