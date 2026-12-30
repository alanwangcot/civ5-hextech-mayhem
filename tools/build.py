"""Build the BNW game core with the Firaxis project inputs and the x86 VC9 compiler."""

import argparse
import filecmp
import os
import runpy
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET


ROOT = Path(__file__).resolve().parents[1]
SDK_PROJECT = "CvGameCoreDLL_Expansion2"
PROJECT_FILE = SDK_PROJECT + ".vs2013.vcxproj"
NS = {"m": "http://schemas.microsoft.com/developer/msbuild/2003"}
DEFAULT_SDK = Path(os.environ.get("ProgramFiles(x86)", "C:/Program Files (x86)")) / (
    "Steam/steamapps/common/Sid Meier's Civilization V SDK/CvGameCoreSource"
)


def run_response(tool, args, path, env, cwd):
    path.write_text("\n".join(subprocess.list2cmdline([str(arg)]) for arg in args),
                    encoding="mbcs")
    subprocess.run([str(tool), "@" + str(path)], cwd=cwd, env=env, check=True)


def locate(base, files):
    for path in files:
        path = base / path
        if path.exists():
            return path
    raise SystemExit(f"Missing {files[0]} under {base}. See packaging/BUILD.md.")


def sdk_dirs(prop, source):
    return [str(source / item.replace("$(SolutionDir)", "").strip("\\/"))
            for item in prop.split(";") if "$(SolutionDir)" in item]


def stage_project(root, stage, flavor):
    excluded = shutil.ignore_patterns("BuildTemp", "BuildOutput", ".vs", "*.sdf", "*.suo")
    def changed_only(src, dst):
        dst = Path(dst)
        if not dst.exists() or not filecmp.cmp(src, dst, shallow=False):
            shutil.copyfile(src, dst)
        return str(dst)
    # The integration edits rely on exact original anchors. Patch a clean SDK,
    # then update only changed inputs in the compiler's stable PCH directory.
    with tempfile.TemporaryDirectory(dir=stage.parent) as temp:
        patched = Path(temp) / "sdk"
        shutil.copytree(root, patched, ignore=excluded)
        if flavor == "bnw-observer":
            runpy.run_path(str(ROOT / "native/integration/apply_sdk.py"))["apply_stock"](root, patched)
        elif flavor == "mp-bnw":
            probe = runpy.run_path(str(ROOT / "tests/mp_probe/hooks.py"))["apply"]
            runpy.run_path(str(ROOT / "native/integration/apply_sdk.py"))["apply_match"](root, patched, probe)
        elif flavor in ("mp-probe", "sp-smoke"):
            hooks = runpy.run_path(str(ROOT / "tests/mp_probe/hooks.py"))
            probe = hooks["apply_smoke" if flavor == "sp-smoke" else "apply"]
            runpy.run_path(str(ROOT / "native/integration/apply_sdk.py"))["apply"](root, patched, probe)
        elif flavor != "stock":
            subprocess.run([sys.executable, str(ROOT / "native/integration/apply_sdk.py"),
                            "--source", str(root), "--stage", str(patched)], check=True)
        shutil.copytree(patched, stage, dirs_exist_ok=True, copy_function=changed_only)


def build(args):
    flavor = args.flavor
    if args.build_id.endswith(("-dev", "-fixture")):
        raise SystemExit("Pass the base Build ID; --dev-panel and --fixture add their respective suffixes")
    # Both match builds end the same way, so one launcher and server accept either.
    suffix = "bnw-mp-probe" if flavor == "mp-bnw" else flavor
    version = args.build_id + ("-" + suffix if flavor in ("dev", "fixture", "bnw-observer", "mp-probe", "mp-bnw", "sp-smoke") else "")
    if any(ch not in "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789._-" for ch in version):
        raise SystemExit("Build ID must use letters, digits, dot, hyphen or underscore")
    root = args.sdk.resolve()
    if not (root / SDK_PROJECT / PROJECT_FILE).is_file():
        raise SystemExit(f"Firaxis Expansion2 SDK not found in {root}")
    vc = args.vc.resolve()
    platform_sdk = args.windows_sdk.resolve()
    compiler = locate(vc, ["bin/cl.exe", "bin/x86/cl.exe"])
    linker = locate(vc, ["bin/link.exe", "bin/x86/link.exe"])
    windows_h = locate(platform_sdk, ["Include/Windows.h"])
    kernel_lib = locate(platform_sdk, ["Lib/kernel32.lib", "Lib/x86/kernel32.lib"])
    manifest_tool = locate(platform_sdk, ["Bin/mt.exe", "Bin/x86/mt.exe"])
    vc_lib = locate(vc, ["lib/msvcrt.lib", "lib/x86/msvcrt.lib"])
    bindir = compiler.parent
    env = os.environ.copy()
    env["PATH"] = os.pathsep.join([str(bindir), str(vc.parent / "Common7/IDE"),
                                   str(manifest_tool.parent), env["PATH"]])
    compiler_banner = subprocess.run([str(compiler)], env=env, capture_output=True).stderr
    if b"15.00." not in compiler_banner:
        raise SystemExit(f"Expected a Microsoft VC9 (15.00) x86 compiler at {compiler}")
    env["INCLUDE"] = os.pathsep.join([str(vc / "include"), str(windows_h.parent)])
    env["LIB"] = os.pathsep.join([str(vc_lib.parent), str(kernel_lib.parent)])

    folder = ROOT / "build" / flavor
    stage, objects = folder / "sdk", folder / "obj"
    objects.mkdir(parents=True, exist_ok=True)
    stage_project(root, stage, flavor)
    project = stage / SDK_PROJECT

    config = ET.parse(project / PROJECT_FILE)
    compile_config = config.find(".//m:ItemDefinitionGroup/m:ClCompile", NS)
    link_config = config.find(".//m:ItemDefinitionGroup/m:Link", NS)
    include = objects / "ChmBuildId.h"
    defines = '#define CHM_BUILD_ID "' + version + '"\n'
    if flavor == "fixture":
        defines += "#define CHM_M1_FIXTURE 1\n"
    elif flavor == "dev":
        defines += "#define CHM_DEV_PANEL 1\n"
    elif flavor == "bnw-observer":
        defines += "#define CHM_BNW_OBSERVER 1\n"
    elif flavor == "mp-probe":
        # The same recorder as dev builds. Only the match server turns it on.
        defines += "#define CHM_MATCH_VIEW 1\n"
    elif flavor == "mp-bnw":
        defines += "#define CHM_MATCH_VIEW 1\n#define CHM_PLAIN_MATCH 1\n"
    elif flavor == "sp-smoke":
        defines += "#define CHM_SP_SMOKE 1\n"
    if not include.exists() or include.read_text() != defines:
        include.write_text(defines, encoding="ascii")

    cflags = ["/nologo", "/c", "/MD", "/EHsc", "/O2", "/Ob2", "/Oi", "/Oy",
              "/GS-", "/Gy", "/fp:strict", "/W3", "/Z7", "/Zm180", "/I" + str(project),
              "/FI" + str(include), "/Fo" + str(objects) + "\\"]
    if flavor not in ("stock", "bnw-observer", "mp-bnw"):
        cflags.append("/DCHM_GAMECORE")
    cflags.extend("/I" + inc for inc in sdk_dirs(
        compile_config.findtext("m:AdditionalIncludeDirectories", namespaces=NS), stage))
    cflags.extend("/D" + flag for flag in compile_config.findtext(
        "m:PreprocessorDefinitions", namespaces=NS).split(";") if flag and "%" not in flag)

    sources = []
    pch = None
    plain = []
    for item in config.findall(".//m:ItemGroup/m:ClCompile", NS):
        path = project / item.attrib["Include"]
        if item.findtext("m:ExcludedFromBuild", namespaces=NS) == "true":
            continue
        policy = item.findtext("m:PrecompiledHeader", namespaces=NS)
        if policy == "Create":
            pch = path
        elif policy == "NotUsing" or path.name == "ChmDraft.cpp":
            plain.append(path)
        else:
            sources.append(path)
    if pch is None:
        raise SystemExit("Missing precompiled header source")
    all_sources = [pch] + sources + plain
    obj_names = [p.stem.lower() for p in all_sources]
    if len(obj_names) != len(set(obj_names)):
        raise SystemExit("Project has colliding object filenames")
    pchfile = objects / "BNW.pch"
    pchflags = ["/Fp" + str(pchfile)]
    # Baseline and CHM builds have separate objects. A change to a header rebuilds
    # all consumers. Source-only edits compile only the affected translation unit.
    headers = [p for p in project.rglob("*") if p.suffix.lower() in (".h", ".hpp", ".inl")]
    newest_header = max(p.stat().st_mtime for p in headers + [include, Path(__file__)])
    def stale(path):
        obj = objects / (path.stem + ".obj")
        return not obj.exists() or obj.stat().st_mtime < max(newest_header, path.stat().st_mtime)
    if stale(pch) or not pchfile.exists():
        run_response(compiler, cflags + pchflags + ["/YcCvGameCoreDLLPCH.h", pch],
                     objects / "pch.rsp", env, project)
    for group, extra, prefix in [(sources, pchflags + ["/YuCvGameCoreDLLPCH.h"], "core"),
                                 (plain, [], "plain")]:
        changed = [p for p in group if stale(p)]
        if changed:
            run_response(compiler, cflags + extra + ["/MP" + str(args.jobs)] + changed,
                         objects / (prefix + ".rsp"), env, project)
    dll = folder / "CvGameCore_Expansion2.dll"
    # Express does not ship the MFC resource header. This SDK resource only
    # needs the Win32 language and VERSIONINFO constants from WinResrc.h.
    rc_text = (project / "CvGameCoreDLL.rc").read_text(encoding="mbcs")
    rc = objects / "version.rc"
    rc.write_text(rc_text.replace('"afxres.h"', '"WinResrc.h"'), encoding="mbcs")
    res = objects / "version.res"
    subprocess.run([str(locate(platform_sdk, ["Bin/rc.exe", "Bin/x86/rc.exe"])),
                    "/i", str(project), "/fo", str(res), str(rc)], env=env, check=True)
    paths = sdk_dirs(link_config.findtext("m:AdditionalLibraryDirectories", namespaces=NS), stage)
    deps = [x for x in link_config.findtext("m:AdditionalDependencies", namespaces=NS).split(";")
            if x and "%" not in x]
    lflags = ["/nologo", "/DLL", "/MACHINE:X86", "/INCREMENTAL:NO", "/LARGEADDRESSAWARE",
              "/OPT:REF", "/OPT:ICF", "/DEF:" + str(project / "CvGameCoreDLL.def"),
              "/OUT:" + str(dll), "/MAP:" + str(folder / ("CvGameCore_" + version + ".map")),
              "/MANIFEST", "/MANIFESTFILE:" + str(objects / "dll.manifest")]
    run_response(linker, lflags + ["/LIBPATH:" + s for s in paths] + deps + [res]
                 + [objects / (p.stem + ".obj") for p in all_sources],
                 objects / "link.rsp", env, project)
    subprocess.run([str(manifest_tool), "-nologo", "-manifest", str(objects / "dll.manifest"),
                    "-outputresource:" + str(dll) + ";#2"], env=env, check=True)
    (folder / "build-id.txt").write_text(("stock" if flavor == "stock" else version) + "\n", encoding="ascii")
    print(f"Built {dll}", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sdk", type=Path, default=DEFAULT_SDK)
    parser.add_argument("--vc", type=Path, required=True, help="Visual C++ 2008 VC directory")
    parser.add_argument("--windows-sdk", type=Path, required=True, help="Windows SDK with matching headers and libs")
    parser.add_argument("--jobs", type=int, default=6)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--sp-smoke", dest="flavor", action="store_const", const="sp-smoke",
                       help="Build the private single-player selection test")
    modes.add_argument("--mp-probe", dest="flavor", action="store_const", const="mp-probe",
                       help="Build the isolated movement correction experiment")
    modes.add_argument("--mp-bnw", dest="flavor", action="store_const", const="mp-bnw",
                       help="Build the match core for plain Brave New World, without CHM")
    modes.add_argument("--fixture", dest="flavor", action="store_const", const="fixture", help="Enable the fixed T0 test hand")
    modes.add_argument("--dev-panel", dest="flavor", action="store_const", const="dev", help="Build the developer panel with normal random drafts")
    modes.add_argument("--stock", dest="flavor", action="store_const", const="stock", help="Build unmodified Firaxis sources as an environment check")
    modes.add_argument("--bnw-observer", dest="flavor", action="store_const", const="bnw-observer",
                       help="Build the vanilla BNW core with local observer accounting only")
    parser.set_defaults(flavor="release")
    parser.add_argument("--build-id", default="0.1.0-local", help="Base Build ID, without a package-mode suffix")
    build(parser.parse_args())
