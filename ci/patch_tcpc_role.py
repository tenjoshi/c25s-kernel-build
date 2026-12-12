#!/usr/bin/env python3
"""Apply the C25s TCPC sink-role patch to the published AndroidT usb20_host.c."""

import argparse
import sys
from pathlib import Path

DEFAULT_TARGET = "drivers/misc/mediatek/usb20/mt6768/usb20_host.c"
MARKER = "C25S_TCPC_SNK_ROLE"
ANCHOR = "void mt_usb_otg_init(struct musb *musb)\n{\n"

HELPERS = '''/* C25S_TCPC_SNK_ROLE: project 0x2167C is TCPC-controlled. The published
 * AndroidT tree registers the IDDIG host EINT and never programs the TCPC
 * role, while the stock C25s driver keeps the port in sink and switches it
 * to DRP only when OTG is requested. Without this the TCPC stays in its
 * default source/DRP role: a charger sees a source on CC and never applies
 * VBUS, and a PC sees a conflicting source. */
#ifdef CONFIG_TCPC_CLASS
static struct delayed_work register_otg_work;
static struct tcpc_device *otg_tcpc_dev;

static void do_register_otg_work(struct work_struct *data)
{
\tif (!otg_tcpc_dev)
\t\totg_tcpc_dev = tcpc_dev_get_by_name("type_c_port0");
\tif (!otg_tcpc_dev) {
\t\tDBG(0, "get type_c_port0 fail, retry\\n");
\t\tqueue_delayed_work(mtk_musb->st_wq, &register_otg_work,
\t\t\t\t   msecs_to_jiffies(500));
\t\treturn;
\t}
\tDBG(0, "register OTG <%p>, set typec role SNK\\n", otg_tcpc_dev);
\ttcpm_typec_change_role(otg_tcpc_dev, TYPEC_ROLE_SNK);
}

void musb_ctrl_host(bool on_off)
{
\tif (!otg_tcpc_dev)
\t\totg_tcpc_dev = tcpc_dev_get_by_name("type_c_port0");
\tif (!otg_tcpc_dev) {
\t\tDBG(0, "host not inited, directly return\\n");
\t\treturn;
\t}
\tDBG(0, "musb_ctrl_host(%d)\\n", on_off);
\ttcpm_typec_change_role(otg_tcpc_dev,
\t\t\t       on_off ? TYPEC_ROLE_DRP : TYPEC_ROLE_SNK);
}
EXPORT_SYMBOL(musb_ctrl_host);
#endif

'''

OLD_IDDIG = (
    '\tDBG(0, "host controlled by IDDIG\\n");\n'
    '\tiddig_int_init();\n'
    '\tvbus_control = 1;\n'
)
NEW_TCPC = (
    '\t/* C25S_TCPC_SNK_ROLE: the stock driver keeps the port in sink; the\n'
    '\t * TCPC role is programmed by do_register_otg_work()/musb_ctrl_host().\n'
    '\t * Do not register the IDDIG host EINT: this board has no ID pin. */\n'
    '\tDBG(0, "host controlled by TYPEC/TCPC\\n");\n'
    '\tvbus_control = 0;\n'
    '\tINIT_DELAYED_WORK(&register_otg_work, do_register_otg_work);\n'
    '\tqueue_delayed_work(mtk_musb->st_wq, &register_otg_work, 0);\n'
)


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
        print("usb20 TCPC SNK role already patched")
        return 0

    if ANCHOR not in source:
        print("ERROR: mt_usb_otg_init anchor not found", file=sys.stderr)
        return 1
    if OLD_IDDIG not in source:
        print("ERROR: mt_usb_otg_init IDDIG block not found", file=sys.stderr)
        return 1

    patched = source.replace(ANCHOR, HELPERS + ANCHOR, 1)
    patched = patched.replace(OLD_IDDIG, NEW_TCPC, 1)

    if args.check:
        print("PASS: anchors found, TCPC SNK role patch would apply")
        return 0

    target.write_text(patched)
    print("patched usb20 TCPC SNK role + dropped IDDIG host switch")
    return 0


if __name__ == "__main__":
    sys.exit(main())
