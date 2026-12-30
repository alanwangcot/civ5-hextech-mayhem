"""Create a private server test archive and the matching local seed. Never publish this archive."""
from pathlib import Path
import sys
import tarfile
import json

from run import BUILD, DLL, ROOT, prepare


def worker_files():
    # Ship the exact referee and reports used when preparing the opening.
    # Keep invitations and saved games out of this code list.
    for name in ("coordinator.py", "choice_fields.txt", "peer.py", "fields.py", "windows.py", "wine_worker.py", "new_match.py", "isolate.sh",
                 "peer.lua", "city.lua", "ruin.lua", "ranged.lua", "march.lua", "selection.lua", "duel.lua"):
        yield Path(__file__).with_name(name)
    for name in ("seat_access.py", "forward_invites.py", "host_match.py", "run_match.py", "match_rules.py", "match_watch.py", "tournament.py", "game_setup.py", "live_view.py"):
        yield ROOT / "server/multiplayer" / name
    sys.path.insert(0, str(ROOT / "server/multiplayer"))
    from live_view import SCRIPTS
    yield from SCRIPTS


def write_archive(work, run, save, baseline):
    def permissions(member):
        # The dynamic worker must read the payload while only its operator
        # can change the game or the launcher scripts.
        member.mode = 0o755 if member.isdir() or member.name == "civ5headless.exe" else 0o644
        return member

    (run / "baseline.json").write_text(json.dumps(baseline, indent=2))
    exe = Path((work / "host/out/latest.txt").read_text().strip()) / "civ5headless.exe"
    files = (exe, DLL, *BUILD.glob("CHM_Gameplay.sql"), work / "Civ5DebugDatabase.db",
             work / "Localization-Merged.db", work / "game", work / "host/profiles", save,
             BUILD / "build-id.txt", *worker_files())
    plain = ROOT / "build/mp-bnw"
    with tarfile.open(run / "game.tar.gz", "w:gz", compresslevel=3) as archive:
        for path in files:
            archive.add(path, arcname=path.name, filter=permissions)
        # The same package also serves rooms for plain Brave New World.
        if (plain / "build-id.txt").is_file():
            for name in (DLL.name, "build-id.txt"):
                archive.add(plain / name, arcname="bnw/" + name, filter=permissions)
    print("Private test data", run / "game.tar.gz")


if __name__ == "__main__":
    write_archive(*prepare("online-", __doc__))
