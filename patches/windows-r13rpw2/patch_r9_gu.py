#!/usr/bin/env python3
"""Patch R9 (gu_g2): env STRATA_GU_G2=1 toggles alternate gate/up grid divisor (2 vs 4)
in s27_gu_kernel (default off = original 4-row path).

Usage:
    python patch_r9_gu.py <STRATA_DIR>
    # or set STRATA_DIR env var
"""
import hashlib
import os
import sys
from pathlib import Path

strata_dir = Path(sys.argv[1] if len(sys.argv) > 1 else os.environ.get("STRATA_DIR", "."))
target = strata_dir / "engine" / "src" / "kernels" / "cuda" / "iq_kernels.cu"

data = target.read_bytes()
print("before sha256:", hashlib.sha256(data).hexdigest(), "bytes:", len(data))
eol = b"\r\n" if b"\r\n" in data else b"\n"
print("eol:", "CRLF" if eol == b"\r\n" else "LF")


def rep(buf: bytes, old: bytes, new: bytes, tag: str) -> bytes:
    n = buf.count(old)
    print(f"count[{tag}] = {n}")
    if n != 1:
        print("ABORT:", tag)
        sys.exit(2)
    return buf.replace(old, new)


old_a = b"            const dim3 ggu((unsigned) (2 * L.n_ff / (GU_ROWS * 4)), (unsigned) cap_groups);"
new_a = eol.join([
    b'            static const bool gu_g2 = [] { const char* v = std::getenv("STRATA_GU_G2"); return v && v[0] == \'1\'; }();',
    b"            const dim3 ggu((unsigned) (2 * L.n_ff / (GU_ROWS * (gu_g2 ? 2 : 4))), (unsigned) cap_groups);",
])
data = rep(data, old_a, new_a, "grid line + env static")

old_b = b"            if (L.gu_type == 12) s27_gu_kernel<12, true, 4, false><<<ggu, 256, 0, s>>>(grp_ptr, grp_start, n_groups, ent_tok, X, L, gate, up);"
new_b = eol.join([
    b"            if (gu_g2) { if (L.gu_type == 12) s27_gu_kernel<12, false, 2, false><<<ggu, 256, 0, s>>>(grp_ptr, grp_start, n_groups, ent_tok, X, L, gate, up); else s27_gu_kernel<13, false, 2, false><<<ggu, 256, 0, s>>>(grp_ptr, grp_start, n_groups, ent_tok, X, L, gate, up); }",
    b"            else if (L.gu_type == 12) s27_gu_kernel<12, true, 4, false><<<ggu, 256, 0, s>>>(grp_ptr, grp_start, n_groups, ent_tok, X, L, gate, up);",
])
data = rep(data, old_b, new_b, "gu launch branch")

target.write_bytes(data)
print("after sha256:", hashlib.sha256(data).hexdigest(), "bytes:", len(data))
print("PATCH_OK r9_gu_envgate")
