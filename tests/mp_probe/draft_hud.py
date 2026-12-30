# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Drive the packaged CHM HUD through the controls declared by its own XML."""
from pathlib import Path
import xml.etree.ElementTree as ET


def attach_hud(run, package):
    ui = package / "UI"
    assert ET.parse(ui / "InGame.xml").find("LuaContext[@ID='CHMDraft']") is not None
    context = ET.parse(ui / "CHMDraft.xml").getroot()
    with (run / "peer.lua").open("a", encoding="utf-8") as f:
        f.write("\ndo\nlocal DraftLayout = {\n")
        for instance in [*context.findall("Instance"), context]:
            if instance is not context:
                context.remove(instance)
            f.write(f'{instance.get("Name") or instance.get("ID")} = {{')
            for node in instance.iter():
                if node.get("ID"):
                    f.write(f'["{node.get("ID")}"] = {"true" if node.get("Hidden") == "1" else "false"},')
            f.write("},\n")
        f.write("}\n")
        f.write(Path(__file__).with_name("DraftHud.lua").read_text(encoding="utf-8"))
        f.write("\nend\n")
