#!/usr/bin/env python3
"""Add the stock-derived C25s OTG Type-C role helper to usb20_host.c.

The stock 4.19.191 kernel keeps the generic MTK mt_usb_otg_init (IDDIG host
EINT + vbus_control = 1) unchanged and changes the Type-C role from the vendor
battery driver through tcpm_typec_change_role_postpone(): SNK when OTG is off,
TRY_SRC when it is on, with postpone=true.  This script only adds that helper;
it does not touch mt_usb_otg_init.
"""

import argparse
import sys
from pathlib import Path

DEFAULT_TARGET = "drivers/misc/mediatek/usb20/mt6768/usb20_host.c"
MARKER = "C25S_STOCK_OTG_ROLE"
ANCHOR = "void mt_usb_otg_init(struct musb *musb)\n{\n"

HELPERS = '''/* C25S_STOCK_OTG_ROLE: mirror the stock 4.19 oplus_set_otg_switch_status().
 * The stock kernel keeps the generic MTK mt_usb_otg_init (IDDIG +
 * vbus_control=1), changes the Type-C role from the vendor battery driver
 * via tcpm_typec_change_role_postpone() and then switches the MUSB
 * controller with mt_usb_host_connect()/mt_usb_host_disconnect() as the
 * stock otg_tcp_notifier_call() does. SNK when OTG is off, TRY_SRC when it
 * is on, with postpone=true. Do not use DRP or an immediate role change. */
#ifdef CONFIG_TCPC_CLASS
void musb_ctrl_host(bool on_off)
{
\tstruct tcpc_device *tcpc = tcpc_dev_get_by_name("type_c_port0");

\tif (!tcpc) {
\t\tDBG(0, "musb_ctrl_host: type_c_port0 not ready\\n");
\t\treturn;
\t}
\tif (!mtk_musb) {
\t\tDBG(0, "musb_ctrl_host: mtk_musb not ready\\n");
\t\treturn;
\t}
\tDBG(0, "musb_ctrl_host(%d): %s\\n", on_off,
\t    on_off ? "TRY_SRC" : "SNK");
\ttcpm_typec_change_role_postpone(tcpc,
\t    on_off ? TYPEC_ROLE_TRY_SRC : TYPEC_ROLE_SNK, true);
\tif (on_off)
\t\tmt_usb_host_connect(0);
\telse
\t\tmt_usb_host_disconnect(0);
}
EXPORT_SYMBOL(musb_ctrl_host);
#endif

'''


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--target", default=DEFAULT_TARGET)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()

    target = Path(args.target)
    if not target.exists():
        print(f"ERROR: {target} not found", file=sys.stderr)
        return 1

    source = target.read_text()
    if MARKER in source:
        print("usb20 OTG role helper already patched")
        return 0

    if ANCHOR not in source:
        print("ERROR: mt_usb_otg_init anchor not found", file=sys.stderr)
        return 1

    patched = source.replace(ANCHOR, HELPERS + ANCHOR, 1)

    if args.check:
        print("PASS: mt_usb_otg_init anchor found, OTG role helper would apply")
        return 0

    target.write_text(patched)
    print("patched usb20 OTG role helper (postpone SNK/TRY_SRC, no IDDIG change)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
