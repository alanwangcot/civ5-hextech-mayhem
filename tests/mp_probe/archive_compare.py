"""Compare real unit and city SDK checks with the receiving core's live archive."""
import argparse
from contextlib import ExitStack
from pathlib import Path
import shutil
import tempfile

from fields import archives, clear_archives, confirm
from peer import Peer
from run import DLL


def compare(target, source, sample, kind, owner, number, mismatches):
    packet = source.run / f"{sample}-{owner}-{kind}-{owner}-{number}.bin"
    incoming = target.run / "incoming.bin"
    shutil.copyfile(packet, incoming)
    result = target.send(f"duel view archive {kind} {owner} {number}")
    assert result == dict(mismatches=mismatches, bytes=packet.stat().st_size), result
    assert incoming.read_bytes() == packet.read_bytes()
    return result["bytes"]


def play(work, save, run, owner, early):
    with ExitStack() as stack:
        def local(name):
            return stack.enter_context(Peer(work, DLL, run / name, save,
                                            dict(CHM_TEST_MP="1", CHM_TEST_SEAT=name), "duel"))

        server, client = local("server"), local(str(owner))
        read = f"duel view {owner}"
        for seat in (0, 1):
            draft = server.send(f"duel view {seat}")["player"]["draft"]
            pick = f"duel draft {seat} pick {draft['round']} {2-seat} {draft['revision']}"
            for game in (server, client):
                game.duel_order(pick, 0, False)
        for game in (server, client):
            game.duel_order("duel encounter ranged", 0, False)
            clear_archives(game)
            order = game.send("gate queue 4 0")["orders"][owner]
            assert confirm(game, 4, order)["applied"]
            game.send("duel state")
        reference = server.send(read)
        assert client.send(read) == reference
        archer = next(u for u in reference["player"]["units"] if u["type"] == "UNIT_ARCHER")
        assert archer["hp"] == 1 and archer["xp"] == 2
        unit = archer["id"]
        target = f"{owner} {unit} {archer['x']} {archer['y']} 2 1"
        repair = f"duel archer repair 0 {target}"
        # The winner never took damage. The referee's delta omits that field.
        archives(server, owner, "reference", server=True)
        drift = client.send("duel archer fault")
        assert dict(archer, hp=2) in drift["units"]
        original = compare(client, server, "reference", "unit", owner, unit, 0)
        if early:
            archives(client, owner, "early")
            compare(server, client, "early", "unit", owner, unit, 1)
        assert client.send(f"duel archer repair 0 {1-owner} {unit} {archer['x']} {archer['y']} 2 1") is False
        assert client.send(repair) is True
        assert client.send(repair) is False
        assert client.send(read) == reference
        archives(client, owner, "corrected")
        corrected = compare(server, client, "corrected", "unit", owner, unit, 0)
        assert corrected == (12 if early else original + 8)
        print("Archer", owner, original, corrected, "bytes", flush=True)

        for game in (server, client):
            for command in ("duel prepare", "duel complete 0", "duel complete 1"):
                game.duel_order(command, 0, command == "duel complete 1")
        reference = server.send(read)
        assert client.send(read) == reference
        drift = client.send("duel archer fault")
        assert client.send(repair) is False and client.send(read)["player"] == drift
        assert client.send(f"duel archer repair 1 {target}") is True
        assert client.send(read) == reference

        city = reference["city"]
        assert city["production100"] > 0
        archives(server, owner, "production", server=True)
        drift = client.send("city fault")
        assert drift["production100"] == city["production100"] + 100
        compare(client, server, "production", "city", owner, city["id"], 1)
        fields = [city[k] for k in ("turn", "owner", "id", "unit", "building")]
        fields += [drift["production100"], city["production100"]]
        client.send("city repair " + " ".join(map(str, fields)))
        compare(client, server, "production", "city", owner, city["id"], 0)
        assert client.send(read) == reference
        print("PASS corrected archer, stale turn and city comparison", owner, flush=True)


def main():
    if not __debug__:
        raise SystemExit("Run without -O so the probe assertions execute.")
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--work", type=Path, required=True)
    parser.add_argument("--save", type=Path, required=True)
    args = parser.parse_args()
    work, save = args.work.resolve(), args.save.resolve(strict=True)
    run = Path(tempfile.mkdtemp(prefix="archive-compare-", dir=work))
    print(run, flush=True)
    play(work, save, run / "before", 0, early=False)
    play(work, save, run / "after", 1, early=True)


if __name__ == "__main__":
    main()
