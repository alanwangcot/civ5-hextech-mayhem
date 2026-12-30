"""Run simulated network schedules through two independent BNW game cores."""
import json
from random import Random

from peer import Peer
from run import DLL, prepare
from windows import PROFILES, check_windows, contest


def check_result(scenario, initial, first, second, winner):
    assert initial["winner"] == -1 and not initial["accepted"]
    assert first["winner"] == winner and first["accepted"], first
    assert second == dict(first, accepted=False), second
    if scenario == "ruin":
        assert initial["ruin"] and initial["legal"] == [True, True]
        assert not second["ruin"] and second["occupant"] == winner
        assert second["legal"] == [False, False]
    else:
        assert initial["hp"] == [1, 1]
        assert second["hp"][winner] == 1 and second["hp"][1 - winner] == 0


def exercise(work, folder, save, scenario, schedule):
    def launch(seat):
        return Peer(work, DLL, folder / seat, save, {"CHM_TEST_MP": "1"}, scenario)

    with launch("a") as a, launch("b") as b:
        def both(command):
            result = a.send(command)
            assert result == b.send(command), (folder, command)
            return result

        assert a.p.pid != b.p.pid and both("state")["net"]
        winner, other = schedule["priority"]
        initial = both("contest setup")
        first = both(f"contest {winner}")
        second = both(f"contest {other}")
        check_result(scenario, initial, first, second, winner)
        assert both("contest state") == second
        return dict(scenario=scenario, schedule=schedule, initial=initial, first=first, second=second)


def main():
    work, run, save, baseline = prepare("races-", __doc__)
    summary = check_windows()
    print(summary, flush=True)
    results = []
    for scenario in ("ruin", "ranged"):
        # Use the same draw across all four profiles and exercise both legal orders.
        for seed in (0, 1):
            for profile in PROFILES:
                schedule = contest(profile, [110, 110], Random(seed), Random(1750 + seed))
                assert schedule["priority"][0] == seed
                case = f"{scenario}-{seed}-" + "-".join(map(str, profile))
                result = exercise(work, run / case, save, scenario, schedule)
                print("PASS", case, schedule["arrival_ms"], result["second"], flush=True)
                results.append(result)
    report = dict(build=baseline["build"], timing=summary, cases=results)
    (run / "results.json").write_text(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
