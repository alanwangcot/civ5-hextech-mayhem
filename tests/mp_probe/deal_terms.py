# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Write deals the way PeaceGate.inl reads them, and read its report."""

GOLD, INCOME, RESOURCE, CITY, BORDERS, PACT, RESEARCH = 0, 1, 3, 4, 6, 7, 8
PEACE, THIRD_PEACE, THIRD_WAR, EMBASSY, FRIENDSHIP, VOTES = 13, 14, 15, 17, 18, 19
LAST = {THIRD_WAR: 999, PEACE: 1000}
ACTIONS = ("offer", "accept", "decline", "withdraw", "counter")
RELATION = ("war", "truce", "warTurns", "ourEmbassy", "theirEmbassy", "ourBorders", "theirBorders", "pact",
            "research", "friends", "friendTurns", "denounced", "denouncedBy")


def deal(*items):
    """List items as (type, giver, values...). Giver 0 made the offer, giver 1 answers it."""
    rows = sorted((LAST.get(kind, kind), giver, *values, *[0] * (3 - len(values)), kind) for kind, giver, *values in items)
    return [n for _, giver, a, b, c, kind in rows for n in (kind * 4 + giver, a, b, c)]


def both(*kinds):
    return [(kind, giver) for kind in kinds for giver in (0, 1)]


def command(seat, action, other, terms):
    return f"duel deal {seat} {action} {other} " + " ".join(map(str, terms))


def click(seat, action, other, terms, turn=0):
    """The held order the game reports after the player's click."""
    return [turn, seat, -110, ACTIONS.index(action), other, 0, len(terms), 0]


def offers(view):
    return [row for row in view.get("deals", []) if row[2] == -1]


def relation(view, other):
    """Everything in force with one player. Leave out what is not."""
    row = next((row for row in view.get("relations", []) if row[0] == other), [])
    return {name: value for name, value in zip(RELATION, row[1:]) if value}
