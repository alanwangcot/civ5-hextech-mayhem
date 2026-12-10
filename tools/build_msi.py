"""Build the Windows multiplayer installer from the published regular DLC ZIP."""
import argparse
import hashlib
import os
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import uuid
import xml.etree.ElementTree as ET
import zipfile

ROOT = Path(__file__).resolve().parents[1]
MSI = ROOT / "packaging/msi"
GUID_NAMESPACE = uuid.UUID("e7b6da70-b3ec-46f7-8fb7-d1645e62e36b")


def guid(key):
    return str(uuid.uuid5(GUID_NAMESPACE, key)).upper()


def compiler_environment():
    if os.environ.get("VSCMD_ARG_TGT_ARCH") == "x86" and shutil.which("cl"):
        return dict(os.environ)
    locator = Path(os.environ["ProgramFiles(x86)"]) / "Microsoft Visual Studio/Installer/vswhere.exe"
    install = subprocess.check_output([locator, "-latest", "-products", "*", "-requires",
                                       "Microsoft.VisualStudio.Component.VC.Tools.x86.x64",
                                       "-property", "installationPath"], text=True).strip()
    setup = Path(install) / "VC/Auxiliary/Build/vcvars32.bat"
    output = subprocess.check_output(f'cmd.exe /d /u /c call "{setup}" >nul && set')
    return dict(line.split("=", 1) for line in output.decode("utf-16-le").splitlines()
                if "=" in line and not line.startswith("="))


def add_payload(directory, work):
    xml = ET.Element("Wix", xmlns="http://schemas.microsoft.com/wix/2006/wi")
    fragment = ET.SubElement(xml, "Fragment")
    group = ET.SubElement(fragment, "ComponentGroup", Id="DlcFiles")
    def add_files(parent, folder):
        for source in sorted(folder.iterdir()):
            relative = source.relative_to(directory).as_posix().lower()
            suffix = hashlib.sha256(relative.encode()).hexdigest()[:24]
            if source.is_dir():
                add_files(ET.SubElement(parent, "Directory", Id="D"+suffix, Name=source.name), source)
            else:
                component = ET.SubElement(parent, "Component", Id="C"+suffix, Guid=guid(relative))
                ET.SubElement(component, "File", Id="F"+suffix, Source=str(source),
                              Name=source.name, KeyPath="yes")
                ET.SubElement(group, "ComponentRef", Id="C"+suffix)
    add_files(ET.SubElement(fragment, "DirectoryRef", Id="CHMDIR"), directory)
    ET.ElementTree(xml).write(work / "Payload.wxs", encoding="utf-8", xml_declaration=True)


def build(archive, wix):
    with tempfile.TemporaryDirectory(prefix="chm-msi-") as temp:
        work = Path(temp)
        with zipfile.ZipFile(archive) as package:
            version = package.read("HextechMayhem/build-id.txt").decode("ascii").strip()
            match = re.fullmatch(r"(\d+)\.(\d+)\.(\d+)(?:-alpha(\d+))?", version)
            if not match or archive.name != f"HextechMayhem-{version}.zip":
                raise ValueError("Use the regular multiplayer ZIP and its original filename")
            package.extractall(work)
        major, minor, patch, alpha = match.groups()
        # MSI compares three numeric fields. Reserve the last slot of each patch for stable.
        sequence = int(alpha) if alpha else 999
        build_number = int(patch) * 1000 + sequence
        if (alpha and sequence >= 999) or build_number > 65535:
            raise ValueError("Build ID exceeds the MSI version range")
        add_payload(work / "HextechMayhem", work)
        dll = work / "Detector.dll"
        env = compiler_environment()
        cl = shutil.which("cl.exe", path=next(v for k, v in env.items() if k.upper()=="PATH"))
        subprocess.run([cl, "/nologo", "/EHsc", "/std:c++17", "/O1", "/MT", "/LD",
                        str(MSI / "DetectGame.cpp"), "/link", "/OUT:"+str(dll), "msi.lib", "advapi32.lib",
                        "/EXPORT:DetectGame=_DetectGame@4", "/EXPORT:CheckGame=_CheckGame@4",
                        "/EXPORT:SkipSameBuild=_SkipSameBuild@4"],
                       cwd=work, env=env, check=True)
        subprocess.run([wix / "candle.exe", "-nologo", "-arch", "x86",
                        "-dBuildId="+version, "-dProductId="+guid("product/"+version),
                        f"-dMsiVersion={major}.{minor}.{build_number}", "-dDetector="+str(dll),
                        str(MSI / "Installer.wxs"), "Payload.wxs"], cwd=work, check=True)
        target = archive.with_suffix(".msi")
        subprocess.run([wix / "light.exe", "-nologo", "-ext", "WixUIExtension", "-cultures:zh-cn",
                        "-loc", str(MSI / "zh-cn.wxl"), "-out", target.name, "Installer.wixobj",
                        "Payload.wixobj"], cwd=work, check=True)
        shutil.copyfile(work / target.name, target)
        print(target)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    parser.add_argument("--wix", required=True, type=Path, help="WiX 3.14 bin directory")
    args = parser.parse_args()
    build(args.archive.resolve(), args.wix.resolve())
