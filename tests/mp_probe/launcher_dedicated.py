# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Join a running match with no player host, including when both seats have left."""
from contextlib import ExitStack
import json
from pathlib import Path
import tempfile

from launcher import Launcher, check_dispatch
from online import arguments


def main():
    args = arguments(__doc__)
    stage = args.stage.resolve()
    run = Path(tempfile.mkdtemp(prefix="dedicated-", dir=stage))
    print(run, flush=True)
    clients = [None, None]
    stacks = [ExitStack(), ExitStack()]
    sequence = 0
    history, views = [], {}

    def check(actor):
        state = clients[actor].call("check")
        assert not state["repaired"] and state["sequence"] == sequence and state["reconnect"] is None
        assert state["view"]["seat"] == actor
        return state["view"]

    def enter(actor):
        assert clients[actor] is None
        client = stacks[actor].enter_context(Launcher(args, stage, run / str(len(history)), actor, restore=True))
        clients[actor] = client
        entry = client.call("enter")
        joined = entry["restored"]
        assert entry["bytes"] > 0 and joined["room"] and joined["build"]
        assert joined["sequence"] == sequence and joined["replayed"] == sequence - entry["checkpoint"]
        if history:
            for key in ("coordinator", "worker", "room", "build"):
                assert joined[key] == history[0]["restored"][key]
        assert client.call("try_start") == {"denied": True}
        assert client.call("end") == {"denied": True}
        entry["seat"] = actor
        history.append(entry)
        print("Seat", actor, "entered at", sequence, "worker", joined["worker"],
              "replayed", joined["replayed"], flush=True)
        return check(actor)

    def leave(actor):
        stacks[actor].close()
        assert clients[actor].p.returncode == 0
        clients[actor] = None

    def act(actor, op, **data):
        nonlocal sequence
        result = clients[actor].call(op, **data)
        if op != "select":
            assert result == dict(turn=0, sequence=sequence)
        sequence += 1
        for i, client in enumerate(clients):
            if client:
                assert client.call("next") == dict(turn=0, sequence=sequence)
                if op == "select":
                    check_dispatch(client.call("movement"), result if actor == i else None)

    def play_alone(actor):
        assert clients[1-actor] is None
        act(actor, "pick")
        option = clients[actor].call("choices")[0]
        target = [option["toX"], option["toY"]]
        act(actor, "select", sequence=sequence+1, unit=option["unit"], target=target)
        view = check(actor)
        assert view["player"]["draft"]["locked"]
        moved = next(u for u in view["player"]["units"] if u["id"] == option["unit"])
        assert [moved["x"], moved["y"]] == target
        return view

    with stacks[0], stacks[1]:
        # Slot 1 is the first player. Leave the server entirely empty after
        # committing a draft and a move, then let the other player continue.
        assert not enter(1)["city"]
        views[1] = play_alone(1)
        leave(1)
        assert not enter(0)["city"]
        views[0] = play_alone(0)
        returned = enter(1)
        # The other player's newly confirmed card belongs in public history.
        assert returned["player"] == views[1]["player"]
        assert returned["picks"] == views[0]["picks"] == [
            [i, 1, views[i]["player"]["draft"]["locked"], "pick"] for i in (1, 0)]
        # Remove slot zero while the first player is still connected.
        leave(0)
        assert check(1) == returned
        settler = next(u for u in returned["player"]["units"] if u["type"] == "UNIT_SETTLER")
        act(1, "found", unit=settler["id"], target=[settler["x"], settler["y"]])
        settled = check(1)
        assert settled["city"]["owner"] == 1
        leave(1)
        # Both original games have exited. Neither new process creates a room.
        assert enter(0)["player"] == views[0]["player"]
        assert enter(1) == settled
        assert check(0)["city"] is None
        print("Same match survived two empty intervals and both exits, decisions", sequence, flush=True)
        (run / "results.json").write_text(json.dumps(dict(entries=history, settled=settled), indent=2))


if __name__ == "__main__":
    main()
