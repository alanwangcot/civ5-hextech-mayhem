# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Exercise a separate forest chop, road, removal and horse connection on two assigned games."""
from functools import partial

from launcher_live import play
from launcher_live_turns import turns
from online import arguments
from promotion_live import PromotionPlayer


if __name__ == "__main__":
    play(arguments(__doc__), partial(turns, fieldwork=True), PromotionPlayer, assigned=True)
