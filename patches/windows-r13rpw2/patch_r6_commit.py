#!/usr/bin/env python3
"""Patch R6 (commit_async_mgpu): enable STRATA_COMMIT_ASYNC_MGPU=1 on multi-GPU HIP/CUDA.

Usage:
    python patch_r6_commit.py <STRATA_DIR>
    # or set STRATA_DIR env var
"""
import hashlib
import os
import sys
from pathlib import Path

strata_dir = Path(sys.argv[1] if len(sys.argv) > 1 else os.environ.get("STRATA_DIR", "."))
vp = strata_dir / "engine" / "src" / "core" / "verify.cpp"
gp = strata_dir / "engine" / "src" / "program" / "generate.cpp"


def load(p: Path) -> bytes:
    d = p.read_bytes()
    print(p.name, "before sha256:", hashlib.sha256(d).hexdigest(), "bytes:", len(d))
    return d


def rep(data: bytes, old: bytes, new: bytes, tag: str) -> bytes:
    n = data.count(old)
    print(f"count[{tag}] = {n}")
    if n != 1:
        print("ABORT:", tag)
        sys.exit(2)
    return data.replace(old, new)


# ---- verify.cpp ----
v = load(vp)
v = rep(
    v,
    b"bool g_commit_async = false; }",
    b'bool g_commit_async = false; const bool g_commit_async_mgpu = (std::getenv("STRATA_COMMIT_ASYNC_MGPU") != nullptr && std::getenv("STRATA_COMMIT_ASYNC_MGPU")[0] == \'1\'); }',
    "verify g_commit_async def",
)
v = rep(
    v,
    b"if (!g_commit_async || next_ != nullptr || after_commit) {",
    b"if (!g_commit_async || after_commit || (next_ != nullptr && !g_commit_async_mgpu)) {",
    "verify commit() condition",
)
vp.write_bytes(v)
print("verify.cpp after sha256:", hashlib.sha256(v).hexdigest(), "bytes:", len(v))

# ---- generate.cpp ----
g = load(gp)
g = rep(
    g,
    b"strata::core::Verifier::set_commit_async(!multi_gpu);",
    b'{ static const bool mgpu_async = (std::getenv("STRATA_COMMIT_ASYNC_MGPU") != nullptr && std::getenv("STRATA_COMMIT_ASYNC_MGPU")[0] == \'1\'); strata::core::Verifier::set_commit_async(mgpu_async || !multi_gpu); }',
    "generate set_commit_async call",
)
gp.write_bytes(g)
print("generate.cpp after sha256:", hashlib.sha256(g).hexdigest(), "bytes:", len(g))
print("PATCH_OK r6_commit_async_mgpu")
