"""Build the local Windows scorekeeper. Rebuilding leaves the SQLite file intact."""
import argparse
import shutil
from base64 import b64encode
from pathlib import Path


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def asset(name):
    return b64encode((ROOT / "launcher/assets" / name).read_bytes()).decode("ascii")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--output", type=Path, default=ROOT / "dist/文明海斗记分台")
    folder = parser.parse_args().output
    app = folder / "app"
    app.mkdir(exist_ok=True, parents=True)
    html = (HERE / "index.html").read_text(encoding="utf-8")
    for name in ("style.css", "scoring.js", "poster.js", "app.js"):
        html = html.replace("{{" + name + "}}", (HERE / name).read_text(encoding="utf-8"))
    html = html.replace("{{icon}}", asset("hextech.ico")).replace("{{art}}", asset("campaign.jpg"))
    (app / "index.html").write_text(html, encoding="utf-8")
    for name in ("scoring.js", "server.js"):
        shutil.copyfile(HERE / name, app / name)
    launcher = folder / "启动记分台.cmd"
    launcher.write_text(r"""@echo off
chcp 65001 >nul
cd /d "%~dp0"
set "runtime=%USERPROFILE%\.cache\codex-runtimes\codex-primary-runtime\dependencies\node\bin\node.exe"
if not exist "%runtime%" set "runtime=node"
"%runtime%" app\server.js
if errorlevel 1 pause
""", encoding="ascii", newline="\r\n")
    print(launcher)
