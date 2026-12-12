#!/usr/bin/env python3
"""Drop the usbtemp mV double-scaling in the published vendor battery driver.

The ADC driver's IIO_CHAN_INFO_PROCESSED path already returns millivolts, and
the stock C25s binary stores that value directly.  The published android-13
oplus_battery_mtk6769R.c rescales it a second time with
``usbtemp_volt = (usbtemp_volt * 1500) >> 12;``, which skews the temperature
reading.  Replace both occurrences (right and left channel) with a marker
comment so the file stays idempotent.
"""

import argparse
import sys
from pathlib import Path

DEFAULT_VENDOR = "../vendor/oplus"
MARKER = "C25S_USBTEMP_MV"

TARGET = "kernel/charger/charger_ic/oplus_battery_mtk6769R.c"

LINE = "\tusbtemp_volt = (usbtemp_volt * 1500) >> 12;\n"
REPLACEMENT = (
    "\t/* C25S_USBTEMP_MV: ADC PROCESSED already returns mV; stock stores it"
    " directly. */\n"
)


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
    target = vendor / TARGET
    if not target.exists():
        print(f"ERROR: {target} not found", file=sys.stderr)
        return 1

    source = target.read_text(encoding="utf-8")
    if MARKER in source:
        print("already patched")
        return 0

    count = source.count(LINE)
    if count != 2:
        print(
            f"ERROR: expected exactly 2 usbtemp double-scaling lines in {target},"
            f" found {count}",
            file=sys.stderr,
        )
        return 1

    patched = source.replace(LINE, REPLACEMENT)

    if args.check:
        print("PASS: usbtemp double-scaling lines found (2)")
        return 0

    target.write_text(patched, encoding="utf-8")
    print("patched usbtemp mV double-scaling (2 lines)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
