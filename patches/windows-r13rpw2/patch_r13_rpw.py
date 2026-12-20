#!/usr/bin/env python3
"""Patch R13 (gr_down_rpw): env STRATA_GR_DOWN_RPW in {2,8} selects alternate rows-per-warp
instantiations of gr_down_q8_fast_kernel at launch_q8_t (default RPW=4 unchanged).

Usage:
    python patch_r13_rpw.py <STRATA_DIR>
    # or set STRATA_DIR env var
"""
import os
import sys
from pathlib import Path

strata_dir = Path(sys.argv[1] if len(sys.argv) > 1 else os.environ.get("STRATA_DIR", "."))
target = strata_dir / "engine" / "src" / "kernels" / "cuda" / "fused_gr.cu"
data = target.read_bytes()


def rep(old: bytes, new: bytes, cnt: int = 1) -> None:
    global data
    for nl in (b"\n", b"\r\n"):
        o = old.replace(b"\n", nl)
        if data.count(o) == cnt:
            data = data.replace(o, new.replace(b"\n", nl), cnt)
            print(f"ok (nl={nl!r}, n={cnt}): {old[:60]!r}...")
            return
    print(
        f"ANCHOR FAIL: lf={data.count(old)} crlf={data.count(old.replace(b'\\n', b'\\r\\n'))} "
        f"want={cnt} :: {old[:70]!r}"
    )
    sys.exit(1)


HELPER = b"""// R13 (gr_down_rpw): env-selected rows-per-warp for the fast down kernel.
// unset/other = production RPW=4; 2 or 8 select alternate instantiations.
static int gr_down_rpw() {
    static const int v = [] { const char* e = std::getenv("STRATA_GR_DOWN_RPW"); return e != nullptr ? std::atoi(e) : 0; }();
    return v;
}

static int hc_q8_bf16tc_mode() {"""
rep(b"static int hc_q8_bf16tc_mode() {", HELPER)

OLD_A = b"""    if (ts && pfs) gr_down_q8_fast_kernel<T, 4, true><<<dim3(LR / (WARPS * 4) + 1, Q8_NKC), THREADS, 0, st>>>(m, part, ssg);"""
NEW_A = b"""    const int rpw = gr_down_rpw();
    if (ts && pfs) { if (rpw == 2) gr_down_q8_fast_kernel<T, 2, true><<<dim3(LR / (WARPS * 2) + 1, Q8_NKC), THREADS, 0, st>>>(m, part, ssg); else if (rpw == 8) gr_down_q8_fast_kernel<T, 8, true><<<dim3(LR / (WARPS * 8) + 1, Q8_NKC), THREADS, 0, st>>>(m, part, ssg); else gr_down_q8_fast_kernel<T, 4, true><<<dim3(LR / (WARPS * 4) + 1, Q8_NKC), THREADS, 0, st>>>(m, part, ssg); }"""
rep(OLD_A, NEW_A)

OLD_B = b"""        else gr_down_q8_fast_kernel<T, 4><<<dim3(LR / (WARPS * 4) + 1, Q8_NKC), THREADS, 0, st>>>(m, part, ssg);"""
NEW_B = b"""        else { if (rpw == 2) gr_down_q8_fast_kernel<T, 2><<<dim3(LR / (WARPS * 2) + 1, Q8_NKC), THREADS, 0, st>>>(m, part, ssg); else if (rpw == 8) gr_down_q8_fast_kernel<T, 8><<<dim3(LR / (WARPS * 8) + 1, Q8_NKC), THREADS, 0, st>>>(m, part, ssg); else gr_down_q8_fast_kernel<T, 4><<<dim3(LR / (WARPS * 4) + 1, Q8_NKC), THREADS, 0, st>>>(m, part, ssg); }"""
rep(OLD_B, NEW_B, cnt=2)

target.write_bytes(data)
print("PATCH_R13_RPW_DONE")
