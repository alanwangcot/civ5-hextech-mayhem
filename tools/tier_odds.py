"""Build public draft probabilities from the same weights used by Draft::rollSchedule."""
from collections import defaultdict
from itertools import product
from pathlib import Path
import re


def distribution():
    source = (Path(__file__).resolve().parents[1] / "native/ChmDraft.cpp").read_text(encoding="utf8")
    weights = re.search(r"const int weights.*?= (.*?);", source)[1]
    rows = [(s, g, 100 - s - g) for s, g in
            (map(int, pair) for pair in re.findall(r"\{(\d+),(\d+)\}", weights))]
    mixed = int(re.search(r"if \(mode >= (\d+)\)", source)[1])
    cutoff = int(re.search(r"mode < (\d+) \? skyEvent", source)[1])
    def event(name):
        return re.search(name + r"\[\] = \{(.*?)\}", source)[1].replace(",", "").replace(" ", "")
    special = {event("skyEvent"): cutoff - mixed, event("silverEvent"): 100 - cutoff}

    # The third round guarantee is applied before rejecting the two special
    # outcomes in mixed games. Coalesce rolls that produce the same schedule.
    mass = defaultdict(int)
    for rolls in product(range(3), repeat=len(rows)):
        key = "".join(map(str, rolls))
        if 2 not in rolls[:2]:
            key = key[:2] + "2" + key[3:]
        if key not in special:
            weight = 1
            for row, tier in zip(rows, rolls):
                weight *= row[tier]
            mass[key] += weight
    total = sum(mass.values())
    probabilities = {key: weight * mixed / total for key, weight in mass.items()}
    probabilities.update(special)
    return probabilities, [mixed, cutoff - mixed, 100 - cutoff]


def catalog_odds():
    schedules, mix = distribution()
    rows = [[0.0] * 3 for _ in next(iter(schedules))]
    for schedule, chance in schedules.items():
        for row, tier in zip(rows, schedule):
            row[int(tier)] += chance
    return {"tierOdds": rows, "scheduleMix": mix}


def write_odds(directory):
    schedules, mix = distribution()
    # All possible schedules, independent of any particular match.
    lines = ["CHMScheduleMix = {" + ",".join(map(str, mix)) + "}", "CHMScheduleOdds = {"]
    lines.extend(f'    ["{key}"] = {chance:.15g},' for key, chance in schedules.items())
    (directory / "CHM_TierOdds.lua").write_text("\n".join(lines + ["}", ""]), encoding="ascii")
