# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Relay BNW chat to everyone and to one player during a card selection, outside the match journal."""
from pathlib import Path
from time import monotonic, sleep

from draft_live import DraftClient
from launcher_live import play
from launcher_live_opening import collect
from online import arguments


class ChatClient(DraftClient):
    def _launch(self, args, settings):
        source = Path(__file__).with_name("ServerChat.lua").read_text(encoding="utf-8")
        with (self.run / "peer.lua").open("a", encoding="utf-8") as script:
            script.write("""
do
local Network = {SendChat = function() error("Chat escaped to the native lobby") end}
local Locale = {GetCurrentLanguage = function() return { Type = "en_US" } end}
local failures = 0
local Events = {GameplayAlertMessage = function() failures = failures + 1 end}
local ChatTargetTypes = {CHATTARGET_TEAM=1, CHATTARGET_PLAYER=2}
local g_iChatTeam, g_iChatPlayer = -1, -1
local lines = {}
local function OnChat(from, to, text, kind)
    if from == -2 then return end
    assert(kind == (to >= 0 and 2 or -1))
    local which = text == "Hello ［ICON_GOLD］" and 1 or text == ("好"):rep(255) and 2 or 0
    lines[#lines+1] = string.format("[%d,%d,%d]", from, to, which)
end
""" + source + """
local duel = DuelRequest
function DuelRequest(text, state)
    local ask, to = text:match("^duel view chat (%d) (%-?%d)$")
    if ask then
        g_iChatPlayer = tonumber(to)
        local words = {"Hello [ICON_GOLD]", ("好"):rep(255), "   "}
        return tostring(chmSendChat(words[tonumber(ask)]))
    end
    if text == "duel view chat" then
        return string.format('[%d,[%s]]', failures, table.concat(lines, ","))
    end
    return duel(text, state)
end
end
""")
        super()._launch(args, settings)


def chat(games, receipt, report, outage):
    before = games[0].send("duel view 0")["player"]["draft"]
    assert games[0].send("duel view hand pick 2")["pending"]
    assert games[0].send("duel view chat 1 -1")
    assert games[1].send("duel view chat 2 0")  # chat_test.py covers a third player who must not see it.
    assert not games[1].send("duel view chat 2 1")  # Nobody writes to themselves.
    assert games[1].send("duel view chat 3 -1")  # A blank message is refused only to the sender.
    assert collect(receipt, report) == f"duel draft 0 pick {before['round']} 2 {before['revision']}"
    for seat, game in enumerate(games):
        until = monotonic() + 5
        while True:
            failures, lines = game.send("duel view chat")
            if len(lines) >= 2 and failures == 2 * seat:
                break
            assert monotonic() < until, (seat, failures, lines)
            sleep(.05)
        assert sorted(lines) == [[0, -1, 1], [1, 0, 2]], (seat, lines)
        report.setdefault("chat", []).append(lines)
    assert report["chat"][0] == report["chat"][1]
    assert games[0].send("duel view 0")["player"]["draft"]["locked"] == before["slots"][1][0]
    print("Both seats received the same two lines and only the card choice entered the journal.")


if __name__ == "__main__":
    play(arguments(__doc__), chat, ChatClient, assigned=True)
