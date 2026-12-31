# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Name what a package is made of, so that a push publishes only what it changed.

Players download every new package. A key covers all committed files except those that can't reach
the package. A new kind of file therefore counts until it is listed here.
"""
from hashlib import sha256
from pathlib import Path
import re
import subprocess

ROOT = Path(__file__).resolve().parents[1]
# Tests, documents, the website and the workflow never reach a package. The launcher has its own version
# number. Only its patch notes are also in the packages.
NEITHER = re.compile(r"(server|design|docs|packaging|\.github)/|tests/(?!mp_probe/)|launcher/(?!assets/PatchNotes\.json)|"
                     r"tools/(ci_\w+\.py|launcher\w*|spectator/|scorekeeper/|wonders/)|[^/]+$")
# What makes the match server's game: its hooks, the headless host and the interface files.
MATCH = re.compile(r"tests/mp_probe/(?:\w+\.(?:h|inl|xml)|(?!font_guard_test|font_race_test|lua_guard_test)\w+\.cpp|(?:Denounce|DraftHud|JoinServer|OrderFeedback|PolicyInput|ResearchInput|"
                   r"RoomScreen|Server\w+)\.lua|(?:build_host|fresh_stage|hooks|join_ui|stage|run|choice_fields)\.(?:py|txt))")


def tracked():
    """Every committed file with its content's hash, the same on any PC."""
    lines = subprocess.check_output(["git", "-C", ROOT, "ls-tree", "-r", "HEAD"], text=True, encoding="utf-8").splitlines()
    return [(line.split("\t")[1], line.split()[2]) for line in lines]


def key(match, *more, files=None):
    """The mod's key, or with match that of the match server's game. more names other inputs."""
    chosen = [f"{path} {blob}" for path, blob in files or tracked()
              if (match and MATCH.fullmatch(path)) or not (path.startswith("tests/mp_probe/") or NEITHER.match(path))]
    return sha256("\n".join([*sorted(chosen), *more]).encode()).hexdigest()[:20]
