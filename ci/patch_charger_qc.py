#!/usr/bin/env python3
"""Match the stock 4.19.191 charger QC/HVDCP behaviour in vendor/oplus.

The published android-13 vendor tree carries forced-HVDCP paths that the
stock C25s kernel does not have (bq2589x_switch_to_hvdcp at boot and in the
BC1.2 retry work).  On the C25s the block then switches to 9 V and detaches
after ~12 s.  The stock kernel only runs the generic oplus_bq2589x_set_qc_config
logic, which honours disable_qc/disable_QC.  Keep disable_qc at 0, block the
custom sy6970 forced-9 V path with disable_QC = 1, drop the boot-time HVDCP
block and make the BC1.2 HVDCP retry a no-op.
"""

import argparse
import sys
from pathlib import Path

DEFAULT_VENDOR = "../vendor/oplus"
MARKER = "C25S_NO_HVDCP"

BQ = "kernel/charger/charger_ic/oplus_bq2589x.c"
SY = "kernel/charger/charger_ic/oplus_sy6970_charger.c"

# HVDCP enabled at boot inside bq2589x_init_work_handler(); drop the whole
# block but keep the surrounding chgdet_en(false)/msleep/chgdet_en(true).
HVDCP_BOOT_BLOCK = (
    "\t\t\t/*Enable hvdcp to fix PD 45w/65w charger can't identify as QC Charger.*/\n"
    "\t\t\tif (!g_bq->is_bq2589x) {\n"
    "\t\t\t\tbq2589x_switch_to_hvdcp(g_bq, HVDCP_9V);\n"
    "\t\t\t}\n"
    "\t\t\tbq2589x_enable_hvdcp(g_bq);\n"
    "\n"
)

BC12_ANCHOR = (
    "static void bq2589x_hvdcp_bc12_work_handler(struct work_struct *work)\n"
    "{\n"
    "\tif (!g_bq) {\n"
    "\t\treturn;\n"
    "\t}\n"
)
BC12_GUARD = "\treturn; /* C25S_NO_HVDCP: stock has no forced BC1.2 HVDCP retry */\n"

SY_DECL_OLD = "static bool disable_QC = 0;"
SY_DECL_NEW = "static bool disable_QC = 1; /* C25S_NO_HVDCP */"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument(
        "vendor_pos",
        nargs="?",
        default=None,
        help="vendor/oplus tree (same as --vendor; the CI passes it positionally)",
    )
    parser.add_argument("--vendor", default=DEFAULT_VENDOR)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()

    vendor = Path(args.vendor_pos if args.vendor_pos is not None else args.vendor)
    bq_path = vendor / BQ
    sy_path = vendor / SY
    for path in (bq_path, sy_path):
        if not path.exists():
            print(f"ERROR: {path} not found", file=sys.stderr)
            return 1

    bq = bq_path.read_text(encoding="utf-8")
    sy = sy_path.read_text(encoding="utf-8")
    if MARKER in bq or MARKER in sy:
        print("already patched")
        return 0

    # disable_qc stays 0 (unchanged) as in the stock driver.
    if "static bool disable_qc = 0;" not in bq:
        print("ERROR: bq2589x disable_qc declaration not found", file=sys.stderr)
        return 1
    if HVDCP_BOOT_BLOCK not in bq:
        print("ERROR: bq2589x init_work_handler HVDCP block not found",
              file=sys.stderr)
        return 1
    if BC12_ANCHOR not in bq:
        print("ERROR: bq2589x_hvdcp_bc12_work_handler anchor not found",
              file=sys.stderr)
        return 1
    if SY_DECL_OLD not in sy:
        print("ERROR: sy6970 disable_QC declaration not found", file=sys.stderr)
        return 1

    bq_new = bq.replace(HVDCP_BOOT_BLOCK, "", 1)
    bq_new = bq_new.replace(BC12_ANCHOR, BC12_ANCHOR + BC12_GUARD, 1)
    sy_new = sy.replace(SY_DECL_OLD, SY_DECL_NEW, 1)

    if args.check:
        print("PASS: anchors found, stock QC/HVDCP patch would apply")
        return 0

    bq_path.write_text(bq_new, encoding="utf-8")
    sy_path.write_text(sy_new, encoding="utf-8")
    print("patched charger QC/HVDCP path (disable_QC=1 + no boot/BC1.2 HVDCP)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
