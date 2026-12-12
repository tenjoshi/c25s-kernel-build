#!/usr/bin/env python3
"""Suppress the charger QC/HVDCP path on the published vendor/oplus ICs.

The C25s PMIC wall block reports register 0x0B = 0x86 (vbus_stat 4 = HVDCP),
so oplus_bq2589x hands the block to the QC path, switches it to HVDCP 9V and
the block detaches after ~12 s.  The stock 4.14 driver reads 0xd6 (NON_STD),
never enables HVDCP, keeps subtype 0 and charges at ICHG 1000 mA.  Disable the
QC/HVDCP path explicitly: no boot-time HVDCP switch, no BC1.2 HVDCP retry.
"""

import argparse
import sys
from pathlib import Path

DEFAULT_VENDOR = "../vendor/oplus"
MARKER = "C25S_NO_QC_HVDCP"

BQ = "kernel/charger/charger_ic/oplus_bq2589x.c"
SY = "kernel/charger/charger_ic/oplus_sy6970_charger.c"

BQ_DECL_OLD = "static bool disable_qc = 0;"
BQ_DECL_NEW = "static bool disable_qc = 1; /* C25S_NO_QC_HVDCP */"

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
BC12_GUARD = "\tif (disable_qc) /* C25S_NO_QC_HVDCP */\n\t\treturn;\n"

SY_DECL_OLD = "static bool disable_QC = 0;"
SY_DECL_NEW = "static bool disable_QC = 1; /* C25S_NO_QC_HVDCP */"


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

    if BQ_DECL_OLD not in bq:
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

    bq_new = bq.replace(BQ_DECL_OLD, BQ_DECL_NEW, 1)
    bq_new = bq_new.replace(HVDCP_BOOT_BLOCK, "", 1)
    bq_new = bq_new.replace(BC12_ANCHOR, BC12_ANCHOR + BC12_GUARD, 1)
    sy_new = sy.replace(SY_DECL_OLD, SY_DECL_NEW, 1)

    if args.check:
        print("PASS: anchors found, QC/HVDCP patch would apply")
        return 0

    bq_path.write_text(bq_new, encoding="utf-8")
    sy_path.write_text(sy_new, encoding="utf-8")
    print("patched charger QC/HVDCP path (disable_qc + disable_QC + no boot HVDCP)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
