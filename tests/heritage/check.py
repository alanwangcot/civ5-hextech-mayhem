"""Run the borrowed building, training, flanking and Nau rules on deterministic cities."""

import os
from pathlib import Path
import runpy
import shutil
import sqlite3
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[2]


def main():
    with sqlite3.connect(":memory:") as db:
        db.executescript((ROOT / "gameplay/CHM_Rules.sql").read_text(encoding="utf8"))
        assert db.execute("SELECT Tier,RoundMask,NativeCiv FROM CHM_Augments WHERE Code='P56'").fetchone() == (
            "PRISMATIC", 112, "CIVILIZATION_CHINA")
    with tempfile.TemporaryDirectory(prefix="chm-heritage-") as folder:
        work = Path(folder)
        src = ROOT / "tests/heritage/Heritage.cpp"
        rules = (ROOT / "native/heritage/CHMHeritage.cpp").read_text(encoding="utf8")
        (work / "Heritage.inc").write_text("\n".join(
            line for line in rules.splitlines() if not line.startswith("#include")), encoding="utf8")
        exe = work / ("heritage.exe" if os.name == "nt" else "heritage")
        compiler = shutil.which("c++") or shutil.which("clang++")
        if compiler:
            subprocess.run([compiler, "-std=c++17", "-I" + folder, src, "-o", exe], cwd=work, check=True)
        else:
            env = runpy.run_path(str(ROOT / "tools/build_msi.py"))["compiler_environment"]()
            cl = shutil.which("cl.exe", path=next(v for k, v in env.items() if k.upper() == "PATH"))
            subprocess.run([cl, "/nologo", "/std:c++17", "/EHsc", "/I" + folder, src, "/Fe:" + str(exe)],
                           cwd=work, env=env, check=True)
        subprocess.run([exe], cwd=work, check=True)


if __name__ == "__main__":
    main()
