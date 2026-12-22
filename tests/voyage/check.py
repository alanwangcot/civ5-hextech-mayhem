"""Run the actual active cards against deterministic city, unit and currency state."""
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import tempfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def main():
    with tempfile.TemporaryDirectory(prefix="chm-voyage-") as directory:
        work = Path(directory)
        source = (ROOT / "native/voyage/VoyageActions.cpp").read_text(encoding="utf8")
        (work / "Actions.inc").write_text(source[source.index("namespace ChmVoyage"):], encoding="utf8")
        exe = work / ("actions.exe" if os.name == "nt" else "actions")
        cpp = HERE / "Actions.cpp"
        compiler = shutil.which("c++") or shutil.which("clang++")
        if compiler:
            subprocess.run([compiler, "-std=c++17", "-I"+directory, cpp, "-o", exe], cwd=work, check=True)
        else:
            env = runpy.run_path(str(ROOT/"tools/build_msi.py"))["compiler_environment"]()
            cl = shutil.which("cl.exe", path=next(v for k,v in env.items() if k.upper()=="PATH"))
            subprocess.run([cl, "/nologo", "/std:c++17", "/EHsc", "/I"+directory, cpp, "/Fe:"+str(exe)],
                           cwd=work, env=env, check=True)
        subprocess.run([exe], cwd=work, check=True)


if __name__ == "__main__":
    main()
