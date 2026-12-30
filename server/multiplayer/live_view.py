# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""The match server's own view of the map, for the website.

The packaged broadcast reader (ui/CHMWorld.lua) runs inside the server's game.
It draws nothing, changes nothing and has no seat. The game writes CHMWorld.jsonl
and CHMSpectator.jsonl to one private folder. The website decides what each
viewer may see before anything is sent.
"""
from pathlib import Path

HERE = Path(__file__).resolve().parent
# A server package keeps every script beside this file.
UI = HERE if (HERE / "CHMWorld.lua").exists() else HERE.parents[1] / "ui"
READERS = dict(CHMWebDirector="CHMDirector", CHMWebData="CHMObserverData", CHMWebPeople="CHMObserverPeople",
               CHMWebWonderSource="CHMObserverWonderSource", CHMWebWonders="CHMObserverWonders",
               CHMWebDiplomacy="CHMObserverDiplomacy", CHMWebAlerts="CHMObserverAlerts")
SCRIPTS = [UI / f"{name}.lua" for name in ("CHMWorld", *READERS.values())]
LARGEST = 24 << 20  # Bytes before the map log starts over with a complete map.
SLICE = 4  # Milliseconds of work before the game is free for an order again.

RUNNER = """
do
local source, main = {%s}, %s
local env, tick, fresh, work, stop = setmetatable({}, {__index = _G}), nil, false, nil, 0
env._G = env
env.ChmPause = function()
    if work and os.clock() >= stop then coroutine.yield() end
end
env.ContextPtr = {SetUpdate = function(_, update) tick = update end}
env.include = function(name) return setfenv(assert(loadstring(assert(source[name], name), name)), env)() end
env.Game = setmetatable({IsFinalInitialized = function() return not fresh and Game.IsFinalInitialized() end}, {__index = Game})
-- The server has no interface events. The readers only use them for animation.
local quiet = {Add = function() end, Remove = function() end}
env.Events = setmetatable({}, {__index = function() return quiet end})
local loaded, problem = pcall(setfenv(assert(loadstring(main, "CHMWorld")), env))
local previous = DuelRequest
function DuelRequest(text, state)
    local seconds, restart = text:match("^duel view world ([%%d.]+)( ?%%a*)$")
    if not seconds then return previous(text, state) end
    if loaded and tick then
        if not work then
            if restart ~= "" then
                fresh = true
                pcall(tick, 1)
                fresh = false
            end
            work = coroutine.create(tick)
        end
        stop = os.clock() + %g
        loaded, problem = coroutine.resume(work, tonumber(seconds))
        if coroutine.status(work) == "dead" then work = nil end
    end
    return string.format('{"ok":%%s,"more":%%s,"problem":%%q}', tostring(loaded and tick ~= nil), tostring(work ~= nil),
        (tostring(problem or ""):gsub("[^%%w%%p ]", " ")))
end
end
"""


def _quoted(path):
    text = path.read_text(encoding="utf-8")
    mark = "=" * 6
    assert f"]{mark}]" not in text
    return f"[{mark}[\n{text}]{mark}]"


def script():
    """Lua to append to the server's own game script."""
    sources = ",\n".join(f'["{name}"]={_quoted(UI / (file + ".lua"))}' for name, file in READERS.items())
    return "\n" + RUNNER % (sources, _quoted(UI / "CHMWorld.lua"), SLICE / 1000)


class LiveView:
    def __init__(self, folder):
        self.folder, self.at, self.failed, self.more = Path(folder), None, False, False
        self.folder.mkdir(parents=True, exist_ok=True)

    def refresh(self, game, now):
        """One short step of a refresh, about once a second, while no player's order is waiting.

        True while the refresh has more steps. Let waiting orders through between them.
        """
        if self.failed or not self.more and self.at is not None and now - self.at < 1000:
            return False
        seconds, full = 0, False
        if not self.more:
            seconds = 1 if self.at is None else min(3, (now - self.at) / 1000)
            self.at = now
            world = self.folder / "CHMWorld.jsonl"
            full = world.exists() and world.stat().st_size > LARGEST
        answer = game.send(f"duel view world {seconds:.2f}{' fresh' if full else ''}")
        self.more = answer["ok"] and answer["more"]
        if not answer["ok"]:
            # The match matters more than the picture of it.
            self.failed = True
            print(f"Live view stopped: {answer['problem']}", flush=True)
        return self.more
