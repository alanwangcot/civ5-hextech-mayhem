"""Small turn-zero scenarios shared by the authority and the two Windows clients."""


def warrior(state):
    return next(u for u in state["units"] if u["owner"] == 0 and u["type"] == "UNIT_WARRIOR")


def visible_archer(view):
    """Find the opposing archer in a ranged contest fixture."""
    owner = 1 - view["seat"]
    archers = [dict(owner=owner, id=int(key.split("-")[1]), x=row[1], y=row[2], hp=row[3])
               for key, row in view["player"]["hostiles"].items()
               if key.startswith(f"{owner}-") and row[0] == "UNIT_ARCHER"]
    return min(archers, key=lambda unit: unit["id"], default=None)


def confirm(game, sequence, order):
    return game.send(f"gate confirm {sequence} " + " ".join(map(str, order)))


def setup(game, scenario):
    state = game.send("pick 2")
    if scenario == "city":
        initial = game.send("city setup")
        game.send("clear city")
    elif scenario == "damage":
        initial = game.send("damage setup")
        game.send("clear")
    else:
        initial = dict(warrior(state), turn=state["turn"])
        game.send("clear")
    return initial


def apply_order(game, initial):
    if "production100" in initial:
        game.send("turn")
        return game.send("city state")
    if "damage" in initial:
        game.send("damage fire")
        return game.send("damage state")
    game.send(f"move {initial['id']} 7 6")
    # BNW changes ACTIVITY_MISSION to ACTIVITY_AWAKE on the next update, even
    # on a healthy client. Compare all three cores after that transition.
    return snapshot(game, "move")


def snapshot(game, scenario):
    if scenario in ("city", "damage"):
        return game.send(f"{scenario} state")
    state = game.send("state")
    return dict(warrior(state), turn=state["turn"])


def delta(game, item, label):
    """Sample the outgoing SDK message before another update can change it."""
    kind = "city" if "production100" in item else "unit"
    path = game.run / f"{kind}-{item['owner']}-{item['id']}.bin"
    game.send("sync city" if kind == "city" else "sync")
    data = path.rename(game.run / f"{label}.bin").read_bytes()
    assert any(data), path
    return data


def clear_archives(game):
    game.send("clear")
    game.send("clear city")


def archives(game, seat, sequence, server=False):
    """Read the SDK's actual outgoing city and unit checks for one human."""
    samples = {}
    for kind, command in (("unit", "sync"), ("city", "sync city")):
        game.send(command + (" 1" if server and seat else ""))
        for path in sorted(game.run.glob(f"{kind}-*.bin")):
            owner = int(path.name.split("-")[1])
            data = path.rename(game.run / f"{sequence}-{seat}-{path.name}").read_bytes()
            if owner == seat:
                samples[path.name] = data.hex()
            elif not server or owner == 1 - seat:
                raise RuntimeError(f"Seat {seat} sent another player's {path.name}")
    return samples


def follow_up(game, scenario, initial):
    if scenario == "damage":
        reply = game.send("damage reply")
        assert reply["enemyDamage"] > 0
        for command in ("duel prepare", "duel complete 0", "duel complete 1"):
            game.duel_order(command, initial["turn"], command == "duel complete 1")
        return dict(reply=reply, state=game.send("duel view 0"), object=snapshot(game, scenario))
    if scenario == "move":
        state = game.send(f"move {initial['id']} 7 7")
        assert warrior(state)["moves"] == 0
    following = game.send("turn")
    return dict(state=following, object=snapshot(game, scenario))
