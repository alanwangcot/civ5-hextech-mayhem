# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Write the website's augment names, tiers and reference effects from the game's own card text.

Run it again after changing the card catalogue or effect text.
"""
import json
from pathlib import Path
import runpy
import sys

ROOT = Path(__file__).resolve().parents[2]
OUTPUT = Path(__file__).with_name("cards.json")
HELP = OUTPUT.with_name("card_help.json")


def cards():
    """{card ID: [tier 0 to 2, Simplified Chinese name, English name, code]}. A card out of the draft has no code."""
    sys.path.insert(0, str(ROOT / "tools/spectator"))
    from catalog import _simplify
    source = runpy.run_path(str(ROOT / "tools/ui_strings.py"))
    text = runpy.run_path(str(ROOT / "tools/round_text.py"))["speed_templates"]
    zh, en = text("ZH_HANT_HK"), text("en_US")
    name = "TXT_KEY_CHM_{Code}_NAME".format_map
    return {str(card["CardID"]): [source["TIERS"].index(card["Tier"]), _simplify(zh[name(card)]), en[name(card)],
                                  *([card["Code"]] if card["RoundMask"] else [])]
            for card in source["read_card_catalog"]()}


def effects():
    """A current Quick reference. An old game's exact balance and pick rounds can differ."""
    sys.path.insert(0, str(ROOT / "tools/spectator"))
    from catalog import _simplify
    catalog = runpy.run_path(str(ROOT / "tools/ui_strings.py"))["read_card_catalog"]()
    text = runpy.run_path(str(ROOT / "tools/round_text.py"))["dictionaries"]
    zh, en = text("ZH_HANT_HK"), text("en_US")
    key = "TXT_KEY_CHM_{Code}_HELP".format_map
    return {str(card["CardID"]): [_simplify(zh[key(card)]), en[key(card)]] for card in catalog}


def encode(rows):
    return "{\n" + ",\n".join(f'  "{k}": {json.dumps(v, ensure_ascii=False)}' for k, v in rows.items()) + "\n}\n"


if __name__ == "__main__":
    OUTPUT.write_bytes(encode(cards()).encode("utf-8"))
    HELP.write_bytes(encode(effects()).encode("utf-8"))
    print(OUTPUT)
