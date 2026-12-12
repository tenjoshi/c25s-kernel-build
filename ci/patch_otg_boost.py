#!/usr/bin/env python3
"""C25s: restore the bq2589x buckboost path stubbed by the published 6769R tree.

The stock kernel enables OTG VBUS through the bq2589x charger
(oplus_bq2589x_enable_otg/disable). The published mt6769R vendor charger has
set_chr_enable_otg() and the oplus_otg_*_by_buckboost() compat symbols as
no-ops, so REG00 OTG_CONFIG stays 0 and an OTG device gets no power even
though TCPC/MUSB switch to host mode.
"""

import sys
from pathlib import Path

vendor = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("vendor/oplus")
charger_ic = vendor / "kernel/charger/charger_ic"
battery = charger_ic / "oplus_battery_mtk6769R.c"
bq = charger_ic / "oplus_sy6970_charger.c"

source = battery.read_text()
if "C25S_OTG_BOOST" in source:
    print("C25S OTG boost patch already present")
else:
    old_set = "int set_chr_enable_otg(unsigned int enable)\n{\n\treturn 0;\n}"
    new_set = """/* C25S_OTG_BOOST: the published 6769R variant stubs the buckboost path.
 * Call the real bq2589x OTG enable/disable used by the stock charger ops. */
extern int oplus_bq2589x_enable_otg(void);
extern int oplus_bq2589x_disable_otg(void);

static bool c25s_otg_boost_on;

int set_chr_enable_otg(unsigned int enable)
{
\tint ret;

\tif (enable) {
\t\tret = oplus_bq2589x_enable_otg();
\t\tif (!ret)
\t\t\tc25s_otg_boost_on = true;
\t\treturn ret;
\t}
\t/* Do not touch the charger at boot/OTG-off if the boost was never on:
\t * bq2589x_disable_otg() there breaks the wall-charger power path. */
\tif (!c25s_otg_boost_on)
\t\treturn 0;
\tc25s_otg_boost_on = false;
\treturn oplus_bq2589x_disable_otg();
}"""
    if old_set not in source:
        raise SystemExit("set_chr_enable_otg stub not found")
    source = source.replace(old_set, new_set, 1)

    old_switch = (
        '\t\tprintk(KERN_ERR "[OPLUS_CHG][%s]: otg switch[%d]\\n", __func__, value);\n'
        "\t\tmusb_ctrl_host(value);\n"
    )
    new_switch = (
        '\t\tprintk(KERN_ERR "[OPLUS_CHG][%s]: otg switch[%d]\\n", __func__, value);\n'
        "\t\tmusb_ctrl_host(value);\n"
        "\t\t/* C25S_OTG_BOOST: let TCPC reach Attached.SRC before VBUS. */\n"
        "\t\tif (value)\n"
        "\t\t\tmsleep(800);\n"
        "\t\tset_chr_enable_otg(value);\n"
    )
    if old_switch not in source:
        raise SystemExit("oplus_set_otg_switch_status pattern not found")
    source = source.replace(old_switch, new_switch, 1)

    old_stub = (
        "bool oplus_otgctl_by_buckboost(void) { return false; }\n"
        "int oplus_otg_enable_by_buckboost(void) { return 0; }\n"
        "int oplus_otg_disable_by_buckboost(void) { return 0; }"
    )
    new_stub = (
        "bool oplus_otgctl_by_buckboost(void) { return c25s_otg_boost_on; }\n"
        "int oplus_otg_enable_by_buckboost(void) { return set_chr_enable_otg(1); }\n"
        "int oplus_otg_disable_by_buckboost(void) { return set_chr_enable_otg(0); }"
    )
    if old_stub in source:
        source = source.replace(old_stub, new_stub, 1)
    else:
        print("warning: compat stub block not found; set_chr_enable_otg path still patched")

    battery.write_text(source)
    print("patched C25S OTG buckboost (battery)")

bq_source = bq.read_text()
if "C25S_BQ_GLOBAL_GUARD" in bq_source:
    print("C25S bq2589x global guard already present")
else:
    old_en = "int oplus_bq2589x_enable_otg(void)\n{\n\tint ret = 0;\n"
    new_en = (
        "int oplus_bq2589x_enable_otg(void)\n{\n\tint ret = 0;\n\n"
        "\t/* C25S_BQ_GLOBAL_GUARD: set_chr_enable_otg may run before probe */\n"
        "\tif (!g_bq)\n\t\treturn -ENODEV;\n"
    )
    old_dis = "int oplus_bq2589x_disable_otg(void)\n{\n\tint ret = 0;\n"
    new_dis = (
        "int oplus_bq2589x_disable_otg(void)\n{\n\tint ret = 0;\n\n"
        "\t/* C25S_BQ_GLOBAL_GUARD: set_chr_enable_otg may run before probe */\n"
        "\tif (!g_bq)\n\t\treturn -ENODEV;\n"
    )
    if old_en not in bq_source:
        raise SystemExit("oplus_bq2589x_enable_otg pattern not found")
    if old_dis not in bq_source:
        raise SystemExit("oplus_bq2589x_disable_otg pattern not found")
    bq_source = bq_source.replace(old_en, new_en, 1)
    bq_source = bq_source.replace(old_dis, new_dis, 1)
    bq.write_text(bq_source)
    print("patched C25S bq2589x global guards")
