// Copyright (c) 2026 Alan Wang
// SPDX-License-Identifier: GPL-3.0-only
#pragma once

// Civ V draws Chinese text by copying each new character out of a small buffer,
// as wide as Windows says the character is. It never checks that call. After a
// failure the width is left over stack data and the copy runs off the buffer.
// A width of 0 is as bad: the game uploads an empty picture, and NVIDIA's driver
// divides by its width. Answer the game's two width calls with one that always fits.
// Civ V also lets one thread draw a character that another has not measured yet, which
// gives the same empty picture. Hand over characters only when they are complete.
namespace FontGuard
{
    void install();
    // The game must not keep calling into a core that is being unloaded.
    void remove();
    // Main thread only. Write what was corrected to Logs/CHMFont.log.
    void update();
}
