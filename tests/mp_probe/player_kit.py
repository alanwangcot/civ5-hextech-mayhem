# Copyright (c) 2026 Alan Wang
"""Bundle an already built private player. Never archive a staged game or installed DLC."""
import argparse
from hashlib import sha256
from io import BytesIO
from pathlib import Path
import re
import runpy
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

from join_ui import HERE, ROOT, package


def runtime_files(archives):
    # SHA-256 from Python's release SPDX and PyPI's wheel details. Keep
    # both packages intact, including their bundled third-party licenses.
    hashes = (
        "4acbed6dd1c744b0376e3b1cf57ce906f9dc9e95e68824584c8099a63025a3c3",  # 3.12.10 embed amd64
        "9e196ade2400c0c737d93465327d1ae7c06c7cb8a1756121ebf54b06ca183c7f",  # NumPy 2.3.2 cp312 win_amd64
    )
    files = {}
    for path, expected in zip(archives, hashes, strict=True):
        data = path.read_bytes()
        if sha256(data).hexdigest() != expected:
            raise ValueError(f"Unexpected setup runtime archive: {path}. See PLAYER.md for the exact files.")
        with ZipFile(BytesIO(data)) as source:
            for name in source.namelist():
                files["Runtime/" + name] = source.read(name)
    return files


def mod_files():
    # No directory scans. Even the normal project tree can contain locally
    # generated Firaxis sound mixes and patched BNW or EUI files.
    yield from (
        "build-id.txt", "CvGameCore_Expansion2.dll", "LICENSE", "PLAYTEST.md",
        "CHM_Gameplay.sql", "CHM_Encyclopedia.json", "CHM_EncyclopediaIcons.png", "CHM_PatchNotes.json",
    )
    for name in (
        "CHMActions.lua", "CHMCityYieldTooltips.lua", "CHMCombatNames.lua", "CHMCombatPreview.lua",
        "CHMDraft.lua", "CHMDraft.xml", "CHMPoolSGActions.lua", "CHMTierPanel.lua", "CHMTollIncome.lua",
        "CHMWonderCompletion.lua", "CHM_English.lua", "CHM_TraditionalChinese.lua", "CHM_TierOdds.lua",
        # CHM wrappers. The original scripts are read on the player's PC.
        "EUI_tooltip_server.lua", "InfoTooltipInclude.lua", "TechButtonInclude.lua", "TechHelpInclude.lua",
        "TopPanel.lua",
    ):
        yield "UI/" + name
    for name in """
        AtlanteanPlatform256 AtlanteanPlatform36 AtlanteanPlatform45 AtlanteanPlatform50 AtlanteanPlatform64
        AugmentPromotion256 AugmentPromotion32 AugmentPromotion45 AugmentPromotion64
        Canal256 Canal36 Canal45 Canal50 Canal64 Categories Controls
        Drone128 Drone256 Drone45 Drone64 Drone80 DroneFlag32 FamilyIcons Formations45 Formations64
        FoxApostle128 FoxApostle256 FoxApostle45 FoxApostle64 FoxApostle80 FoxApostleFlag32
        Frame0 Frame1 Frame2 G1 G2 G31 IconActions IconCivic IconCulture IconIndustry IconLandfall
        IconSea IconStates IconTerrain IconTrade IconVoyage IconWar IconYugong Interface Landscapes
        ObservationBalloon128 ObservationBalloon256 ObservationBalloon45 ObservationBalloon64
        ObservationBalloon80 ObservationBalloonFlag32 P1 P2 PrismLight S1 S2 TargetIcons
    """.split():
        yield f"UI/CHM_{name}.dds"
    for name in ("Canal_DIFF", "Canal_SREF", "Landmarks_DIFF", "Landmarks_SREF",
                 "SV_Atlantis", "SV_Beacon", "SV_Canal", "SV_Quay"):
        yield f"Art/CHM_{name}.dds"
    for name in ("Atlantis", "Beacon", "Canal_Works", *(f"Canal_{i}" for i in range(639))):
        yield f"Art/CHM_{name}.gr2"
        yield f"Art/CHM_{name}.fxsxml"


def files(assets):
    player = ROOT / "build/mp-player"
    yield "README.md", HERE / "KIT.md"
    yield "CHM-Setup.exe", player / "CHM-Setup.exe"
    yield "setup.py", HERE / "prepare_player.py"
    for name in ("join_ui.py", "JoinServer.lua", "ServerChat.lua", "ServerStatus.lua",
                 "ServerName.lua", "OrderFeedback.lua", "PolicyInput.lua", "ResearchInput.lua",
                 "ServerClock.lua", "RoomScreen.lua", "RoomScreen.xml"):
        yield name, HERE / name
    for name in ("LICENSE", "tools/package.py", "tools/make_chm_sounds.py",
                 "native/cityui/income.py", "native/units/preview_patch.py", "packaging/CHM.Civ5Pkg",
                 "sounds/XML/CHM_AudioDefines.xml", "sounds/XML/CHM_Audio2DScripts.xml"):
        yield name, ROOT / name
    for name in ("README.md", "LICENSE"):
        yield "OpenCC/" + name, ROOT / "launcher/assets/opencc" / name
    for name in ("CHM-Play.exe", "CHM-Network.exe"):
        yield "Player/" + name, player / name
    for name in mod_files():
        yield "Player/HextechMayhem/" + name, assets / name


def write_kit(assets, target, runtime):
    with ZipFile(target, "w") as archive:
        for name, path in sorted(files(assets)):
            # ZipInfo fixes the timestamp. Repacking the same inputs produces
            # the same bytes, regardless of the checkout or staging times.
            archive.writestr(ZipInfo(name), path.read_bytes(), compress_type=ZIP_DEFLATED)
        for name, data in sorted(runtime.items()):
            archive.writestr(ZipInfo(name), data, compress_type=ZIP_DEFLATED)


def build(game, runtime):
    folder = ROOT / "build/mp-probe"
    version = (folder / "build-id.txt").read_text().strip()
    if not re.fullmatch(r"[A-Za-z0-9._-]+-mp-probe", version):
        raise ValueError("Build the private game DLL first.")
    output = ROOT / "build/mp-player" / f"CHM-Player-{version}.zip"
    observer = runpy.run_path(str(ROOT / "tools/package_observer.py"))
    with TemporaryDirectory(dir=output.parent) as tmp:
        assets = Path(tmp) / "mod"
        package["stage_assets"](game, folder, assets, version, "mp-probe", observer)
        bundle = Path(tmp) / output.name
        write_kit(assets, bundle, runtime)
        bundle.replace(output)
    return output


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--game", type=Path, required=True, help="Read-only local BNW installation")
    parser.add_argument("--runtime", required=True, type=Path, nargs=2, metavar=("PYTHON_ZIP", "NUMPY_WHEEL"))
    args = parser.parse_args()
    print(build(args.game, runtime_files(args.runtime)))
