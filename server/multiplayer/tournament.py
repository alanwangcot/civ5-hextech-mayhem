# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""The tournament map and rules for each match size, as one new-game request."""

# Map script options are numbered from one in the order the setup screen lists
# them. Every option is explicit, so a changed default cannot alter a match.
HIGHLANDS = dict(script="Assets/Maps/Highlands.lua", options={
    "1": 2,  # Temperate
    "2": 2,  # Normal rainfall
    "3": 5,  # Strategic balance
    "4": 1,  # Ridgelines
    "5": 1,  # Dense mountains
    "6": 3,  # Seas
})
PANGAEA = dict(script="Assets/Maps/Pangaea.lua", options={
    "1": 2,  # Four billion years
    "2": 2,  # Temperate
    "3": 2,  # Normal rainfall
    "4": 2,  # Medium sea level
    "5": 5,  # Strategic balance
})
# Civ V has no Diplomatic Victory without the World Congress.
VICTORIES = ["VICTORY_TIME", "VICTORY_SPACE_RACE", "VICTORY_DOMINATION", "VICTORY_CULTURAL"]
WORLDS = {2: "WORLDSIZE_DUEL", 4: "WORLDSIZE_TINY", 6: "WORLDSIZE_SMALL", 8: "WORLDSIZE_STANDARD"}


def match_spec(civs, seeds=None):
    """One entry per seat, in seat order. The world size follows the seat count."""
    if len(civs) not in WORLDS or len(set(civs)) != len(civs):
        raise ValueError("A tournament match needs 2, 4, 6 or 8 different civilizations")
    small = len(civs) <= 4
    spec = dict(
        map=dict(HIGHLANDS if small else PANGAEA, size=WORLDS[len(civs)]),
        speed="GAMESPEED_QUICK",
        difficulty="HANDICAP_DEITY",
        slots=[dict(slot=i, civ=civ) for i, civ in enumerate(civs)],
        gameOptions={"GAMEOPTION_COMPLETE_KILLS": 1, "GAMEOPTION_NO_LEAGUES": 1},
        victories=VICTORIES,
    )
    if small:
        # Six and eight players keep the world size's own city-state count.
        spec["cityStates"] = 0
        spec["gameOptions"]["GAMEOPTION_NO_BARBARIANS"] = 1
    if seeds:
        spec["seeds"] = dict(seeds)
    return spec
