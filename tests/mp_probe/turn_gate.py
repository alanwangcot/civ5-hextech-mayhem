"""Hold real BNW End Turn controls through the first SDK sync on two human seats."""
import argparse
from contextlib import ExitStack
import json
from pathlib import Path
import tempfile

from fields import archives, clear_archives
from peer import Peer
from run import DLL


def confirm(game, order):
    return game.send("turngate confirm " + " ".join(map(str, order)))


def main():
    if not __debug__:
        raise SystemExit("Run without -O so the probe assertions execute.")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work", type=Path, required=True)
    parser.add_argument("--save", type=Path, required=True)
    args = parser.parse_args()
    work, save = args.work.resolve(), args.save.resolve(strict=True)
    run = Path(tempfile.mkdtemp(prefix="turn-gate-", dir=work))
    print(run, flush=True)
    with ExitStack() as stack:
        def launch(seat, folder, seed=save):
            env = dict(CHM_TEST_MP="1", CHM_TEST_SEAT=str(seat))
            return stack.enter_context(Peer(work, DLL, run / folder, seed, env, "duel"))

        games = [launch(i, str(i)) for i in range(2)]
        referee = launch("server", "server")
        drafts = [game.send("state")["draft"] for game in games]
        referee.send("state")
        for game in [referee, *games]:
            clear_archives(game)
            if game != referee:
                game.send("turngate begin 1")
            game.send("duel prepare")
            # With no BNW blockers left, both controls must still respect CHM.
            if game != referee:
                for action in ("click", "force"):
                    blocked = game.send("turngate " + action)
                    assert blocked["canEnd"] and blocked["blocker"] == -1
                    assert not blocked["held"] and blocked["sent"] == 0
            for seat, draft in enumerate(drafts):
                game.send(f"duel draft {seat} pick {draft['round']} 2 {draft['revision']}")

        held, sizes = [], []
        for i, game in enumerate(games):
            action = ("click", "force")[i]
            ready = game.send("turngate " + action)
            assert ready["held"] == [1, 0, i, (13, 15)[i]] and ready["sent"] == 0, ready
            assert ready["ready"] == [False, False] and not ready["all"]
            assert game.send("turngate click") == game.send("turngate force") == ready
            for field in range(4):
                altered = ready["held"].copy()
                altered[field] += 1
                assert confirm(game, altered) == ready
            sample = archives(game, i, 1)
            assert sample == archives(referee, i, 1, server=True)
            assert {key.split("-")[0] for key in sample} == {"unit", "city"}
            assert game.send("turngate state") == ready
            held.append(ready)
            sizes.append({key: len(data) // 2 for key, data in sample.items()})

        for i, game in enumerate(games):
            sent = confirm(game, held[i]["held"])
            assert sent["applied"] and sent["sent"] == 1 and not sent["held"]
            assert sent["ready"] == [i == 0, i == 1] and not sent["all"]
            assert confirm(game, held[i]["held"]) == dict(sent, applied=False)
            assert game.send("turngate barrier 0") == dict(sent, applied=False)
            assert not archives(game, i, 2)

        for i, game in enumerate(games):
            # Simulate separate TurnComplete and TurnAllComplete messages from
            # the engine. A local send alone cannot cross this barrier.
            remote = game.send(f"turngate remote 0 {1-i}")
            assert remote["ready"] == remote["active"] == [True, True] and not remote["all"]
            assert game.send("turngate state") == dict(remote, applied=False)
            assert game.send("turngate barrier 0") == dict(remote, all=True)
            for _ in range(2000):
                if game.send("duel state") == dict(turn=1, active=[True, True]):
                    break
            else:
                raise AssertionError("Turn did not advance")
            assert not confirm(game, held[i]["held"])["applied"]

        # Ready units block the button on turn 1, but Shift+Enter can proceed.
        # Finish externally while that request is still waiting for a reply.
        for i, game in enumerate(games):
            game.send("turngate begin 2")
            assert game.send("turngate click")["held"] == []
            pending = game.send("turngate force")
            assert not pending["canEnd"] and pending["held"] == [2, 1, i, 15]
            game.send("duel prepare")
            if i == 0:
                loaded = launch(i, "reloaded", game.send("save"))
                stale = confirm(loaded, pending["held"])
                assert stale["turn"] == 1 and not stale["applied"] and not stale["held"] and not stale["sent"]
            game.duel_order("duel complete 0", 1, False)
            game.duel_order("duel complete 1", 1, True)
            stale = confirm(game, pending["held"])
            assert stale["turn"] == 2 and not stale["applied"] and not stale["held"] and stale["sent"] == 1
            game.send("duel prepare")
            direct = game.send(("turngate click", "turngate force")[i])
            assert direct["sent"] == 2 and not direct["held"] and direct["ready"][i]
        (run / "results.json").write_text(json.dumps(dict(held=held, sync_bytes=sizes), indent=2))
        print("PASS manual and force, draft blocking, pre-send sync, barrier, stale and unarmed controls")


if __name__ == "__main__":
    main()
