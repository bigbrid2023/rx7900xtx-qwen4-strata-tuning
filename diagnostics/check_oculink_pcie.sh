#!/usr/bin/env bash
# Read-only PCIe / OCuLink / IOMMU / HugePages diagnostic script for AMD RX 7900 XTX (Navi 31, 1002:744c)
# Usage: bash diagnostics/check_oculink_pcie.sh [--sudo]
#
# SAFE & READ-ONLY: Never triggers live PCIe Link Retrain (setpci) while amdgpu is bound.

set -euo pipefail

USE_SUDO=0
if [[ "${1:-}" == "--sudo" ]]; then
  USE_SUDO=1
fi

echo "============================================================"
echo " RX 7900 XTX / OCuLink PCIe Link & Kernel Diagnostic (RO)"
echo "============================================================"

echo ""
echo "[1/4] Kernel cmdline (check iommu=pt, amdgpu.gttsize, pcie_aspm)"
CMDLINE="$(cat /proc/cmdline)"
echo "  $CMDLINE"
if grep -qw "iommu=pt" /proc/cmdline; then
  echo "  -> iommu=pt: ENABLED"
else
  echo "  -> iommu=pt: NOT SET (recommended on Linux OCuLink/eGPU hosts: grubby --update-kernel=ALL --args='iommu=pt')"
fi

echo ""
echo "[2/4] HugePages & Transparent HugePages"
grep -E "^(HugePages_Total|HugePages_Free|Hugepagesize):" /proc/meminfo | sed 's/^/  /'
if [[ -r /sys/kernel/mm/transparent_hugepage/enabled ]]; then
  echo "  THP: $(cat /sys/kernel/mm/transparent_hugepage/enabled)"
fi

echo ""
echo "[3/4] Full PCIe Topology Chain (Root Port -> Switch -> GPU 1002:744c) + AER"
python3 - <<'PY'
import glob, os

found = 0
for dev in sorted(glob.glob("/sys/bus/pci/devices/*")):
    try:
        v = open(os.path.join(dev, "vendor")).read().strip()
        d = open(os.path.join(dev, "device")).read().strip()
    except OSError:
        continue
    if v == "0x1002" and d == "0x744c":
        found += 1
        rp = os.path.realpath(dev)
        parts = [p for p in rp.split("/") if p.startswith("0000:")]
        print(f"  GPU #{found} chain: " + " -> ".join(parts))
        for bdf in parts:
            p = os.path.join("/sys/bus/pci/devices", bdf)
            def rd(name):
                fp = os.path.join(p, name)
                return open(fp).read().strip() if os.path.exists(fp) else "?"
            sp, wd = rd("current_link_speed"), rd("current_link_width")
            msp, mwd = rd("max_link_speed"), rd("max_link_width")
            aer = []
            for af in sorted(glob.glob(os.path.join(p, "aer_dev_*"))):
                try:
                    for line in open(af):
                        if line.strip() and not line.strip().endswith(" 0"):
                            aer.append(f"{os.path.basename(af)}:{line.strip()}")
                except OSError:
                    pass
            flag = ""
            if "2.5 GT/s" in sp:
                flag = "  <-- WARNING: DOWNGRADED TO PCIe 1.0 (~0.9 GB/s H2D bottleneck!)"
            elif sp != msp or (bdf == parts[0] and wd != mwd):
                flag = f"  <-- NOTICE: below max ({msp} x{mwd})"
            print(f"    {bdf}: cur={sp} x{wd} (max={msp} x{mwd}) aer={aer or ['ZERO']}{flag}")

if not found:
    print("  No RX 7900 XTX (1002:744c) found on PCIe bus.")
PY

echo ""
echo "[4/4] Detailed LnkCap / LnkSta / LnkCtl2 (optional --sudo for full lspci -vvv)"
if [[ "$USE_SUDO" -eq 1 ]]; then
  for bdf in $(python3 -c '
import glob, os
seen = []
for dev in sorted(glob.glob("/sys/bus/pci/devices/*")):
    try:
        if open(dev+"/vendor").read().strip()=="0x1002" and open(dev+"/device").read().strip()=="0x744c":
            for p in os.path.realpath(dev).split("/"):
                if p.startswith("0000:") and p not in seen:
                    seen.append(p)
    except OSError:
        pass
print(" ".join(seen))
'); do
    echo "  --- $bdf ---"
    sudo lspci -s "$bdf" -vvv | grep -e "LnkCap:" -e "LnkSta:" -e "LnkCtl2:" -e "CESta:" -e "UESta:" || true
  done
else
  echo "  Skipped (re-run with --sudo to inspect LnkCtl2 Target Link Speed and AER registers)."
fi
