# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""The turn clock, pauses, votes and absent players of one hosted match.

The game core still decides every order. This file decides when a turn's time
is up, whose turn the server finishes, and when the players end the match.
"""
import asyncio
from collections import deque
import json
import os
import re
from random import shuffle
from time import perf_counter
from types import SimpleNamespace

COMMANDS = {
    "pause": "pause", "暂停": "pause", "暫停": "pause",
    "unpause": "unpause", "resume": "unpause", "继续": "unpause", "繼續": "unpause",
    "ff": "ff", "gg": "ff", "concede": "ff", "认输": "ff", "認輸": "ff", "投降": "ff",
    "draw": "draw", "平局": "draw", "和局": "draw",
    "remake": "remake", "重开": "remake", "重開": "remake",
    "yes": "yes", "y": "yes", "同意": "yes", "no": "no", "n": "no", "反对": "no", "反對": "no",
    "help": "help", "帮助": "help", "幫助": "help", "who": "who", "状态": "who", "狀態": "who",
    "time": "time", "加时": "time", "加時": "time", "claim": "claim", "判胜": "claim", "判勝": "claim",
    "kick": "kick", "踢": "kick", "踢出": "kick",
}
PAUSED, EXPIRED = 1, 2
TICK = .25
# A link that drops at the last second gets a moment to return. A player whose
# game is loading gets longer. After time is up, a connected game has GRACE to
# finish its queued routes and close its own turn.
RETURNING, LOADING, GRACE = 5000, 90000, 30000
# A game that still runs, but which everyone has waited for this long, loads the match again.
# One that hangs loses its connection after 30 seconds, see GameLink.cs. It counts as absent.
SILENT = 90000
# A vote that has not passed by then is cancelled.
VOTE = 30000
# A side whose players have all been gone this long loses to a claim.
CLAIM = 300000
# What /time adds to a turn, and how often each player may use it in a match.
MORE, MORE_USES = 60000, 3


# Who plays a seat from the next turn on. Civ V does for a player who has
# left, until they return, and for good after a vote to remove them. A player
# barred by the administrator counts as absent and can't return until restored.
BACK, ABSENT, REMOVED = 0, 1, 2
# The same kind of order changes a player's augments.
GRANT, REVOKE = 3, 4
# What the developer panel in the watching copy sends: a seat, a card and for a grant the round whose power it uses.
TOOL = re.compile(r"/(?:grant (\d) (\d{1,4}) (\d)|revoke (\d) (\d{1,4}))", re.ASCII)
# Stands for the administrator where a notice names a player.
HOST = -1


def ms():
    return perf_counter() * 1000


def command(text):
    """The command a chat line asks for and any name after it. "" is an unknown one, None ordinary chat."""
    # A Chinese keyboard can type the full-width slash.
    if text[0] not in "/／":
        return None, ""
    text = text[1:].strip()
    word = COMMANDS.get(text.lower(), "")
    first, _, name = text.partition(" ")
    if not word and COMMANDS.get(first.lower()) == "kick":
        return "kick", name.strip()
    return word, ""


class MatchRules:
    def __init__(self, match, settings):
        self.match = match
        self.first = settings.get("first", 0)  # The turn number the match started on
        self.remake_before = self.first + settings["remakeBefore"]
        match.log.execute("CREATE TABLE IF NOT EXISTS match_rules (name TEXT PRIMARY KEY, value TEXT)")
        match.log.execute("CREATE TABLE IF NOT EXISTS stand_in (sequence INTEGER PRIMARY KEY, seat INTEGER)")
        saved = {name: json.loads(value) for name, value in match.log.execute("SELECT name, value FROM match_rules")}
        # The timer is true for the game's automatic length, or a fixed number of seconds.
        self.timer = saved.get("timer", settings.get("timer"))
        self.barred, self.recalled = set(saved.get("barred", [])), set(saved.get("recalled", []))
        self.silent = {}  # Since when everyone has waited for this connected game
        self.stuck = set()  # Their game kept failing, so it no longer loads the match by itself
        self.controlled = saved.get("controlled", 0)  # The administrator's last order that was carried out
        self.paused = saved.get("paused", False)
        self.expired_turn = saved.get("expired", -1)
        self.standing = saved.get("standing", [-1, []])  # A turn and the seats the server is finishing in it
        self.sides = saved.get("sides")
        self.over = saved.get("over")
        self.ballot = None  # The one running vote
        self.extended = saved.get("extended", {})
        # An absent player stops the match for this long. Nobody has to wait with /unpause.
        self.wait = settings.get("wait", 120) * 1000
        self.away, self.skipped, self.missing = {}, set(), set()
        self.names = settings.get("names", [])
        self.regents = None  # The game itself remembers who plays each seat.
        self.tools = settings.get("tools", False)  # The administrator can change augments
        self.changes = deque()
        self.refused = saved.get("refused", [])  # Changes ordered in the panel that the game did not make
        self.expelled = None
        self.ticked = ms()
        self.length = self.left = self.deadline = None
        self.expired_at = 0
        self.checked = -1
        self.left_at, self.loading = {}, {}
        self.run_mark = os.urandom(4).hex()  # Tells a report of this process from one before a restart
        self.done = asyncio.Event()
        self.open = False
        self.reported = None
        self.view = None
        if folder := os.getenv("CHM_MATCH_VIEW"):
            from live_view import LiveView
            self.view = LiveView(folder)

    def save(self, name, value):
        with self.match.log as log:
            log.execute("INSERT OR REPLACE INTO match_rules VALUES (?, ?)", (name, json.dumps(value)))

    def start(self):
        self.task = asyncio.get_running_loop().create_task(self.run())

    async def run(self):
        try:
            while not self.done.is_set():
                await self.tick()
                await asyncio.sleep(TICK)
        except Exception as error:
            # As with a lost game core, the supervisor restarts from the journal.
            print(f"Match rules stopped: {error!r}", flush=True)
            self.match.undo(error)
            os._exit(70)

    def listening(self):
        """Players can connect now. The match service waits for the first report."""
        self.open = True
        self.report()

    def report(self):
        """Tell the match service what the website may show."""
        m = self.match
        state = dict(turn=m.turn, seats=sorted(m.joined), paused=self.halted, sides=self.sides, over=self.over,
                     regents=self.regents, barred=sorted(self.barred), stuck=sorted(self.stuck),
                     controlled=self.controlled, tools=self.tools, refused=self.refused, run=self.run_mark)
        if self.open and state != self.reported:
            self.reported = json.loads(json.dumps(state))
            partial = m.storage / "status.partial"
            partial.write_text(json.dumps(state), encoding="utf-8")
            partial.replace(m.storage / "status.json")

    async def tick(self):
        m = self.match
        if self.regents is None and not self.over:
            self.regents = m.game.send("duel view regents")
        self.take_controls()
        self.report()
        if self.over:
            self.close()
            return
        self.find_sides()
        if m.result or len(m.living) < 2 or self.beaten():
            self.finish()
            return
        self.count_votes()
        self.find_silent()
        self.find_missing()
        self.run_clock()
        self.change_augments()
        if self.present():
            m.try_open()
            m.release_held()
            self.hand_over()
            if self.expired and not self.halted:
                await self.finish_turn()
            self.close_absent()
            while (self.view and m.window is None and m.held is None and not m.result
                   and self.view.refresh(m.game, ms())):
                await asyncio.sleep(.01)

    # Who is here

    def present(self):
        """Seats to wait for: connected, loading, or gone for only a moment."""
        now = ms()
        return (set(self.match.joined) |
                {i for i, at in self.loading.items() if now - at < LOADING} |
                {i for i, at in self.left_at.items() if now - at < RETURNING}) - self.shut

    @property
    def removed(self):
        return {i for i, kind in enumerate(self.regents or ()) if kind == REMOVED}

    @property
    def shut(self):
        """Seats their player can't enter."""
        # A vote counts at once. The turn may be waiting for exactly that player's game.
        return self.removed | self.barred | {self.expelled} - {None}

    @property
    def halted(self):
        """Nobody can act: a player paused the match or it is waiting for one."""
        return self.paused or bool(self.missing)

    def find_missing(self):
        """Stop the match for a player who has gone, but not for long."""
        m, now = self.match, ms()
        passed, self.ticked = now - self.ticked, now
        absent = m.living - m.joined - self.shut
        for seat in self.away.keys() - absent:
            del self.away[seat]
        self.skipped &= self.away.keys()
        # Time counts only while someone is there to wait, and not during a player's own pause.
        if m.joined and not self.paused:
            for seat in absent:
                if now - self.loading.get(seat, -LOADING) >= LOADING:
                    self.away[seat] = self.away.get(seat, 0) + passed
        # The first turn opens only once everyone has arrived, so it needs no pause until then.
        # A turn that a player has already ended goes on without them.
        waited = absent - m.completed - self.skipped - {i for i, kind in enumerate(self.regents or ()) if kind}
        missing = {i for i in waited if RETURNING <= self.away.get(i, 0) < RETURNING + self.wait
                   and (m.turn != self.first or m.open_at is not None)}
        before, self.missing = self.missing, missing
        for seat in sorted(missing - before):
            self.notice("hold", seat, int((RETURNING + self.wait - self.away[seat]) / 1000))
        for seat in sorted((before - missing) & m.joined):
            self.notice("back", seat)
        if bool(missing) != bool(before) and not self.paused:
            self.expired_at = 0
            self.run_clock()
            self.publish()

    def find_silent(self):
        """A turn opens and closes only once every connected game agrees. One that never answers must not stop the match."""
        m, now = self.match, ms()
        ready = m.verified if m.held is not None else m.completed | m.ready_at.keys() if m.open_at is None and m.ready_at else None
        waited = set() if ready is None else m.living & m.joined - self.shut - ready
        self.silent = {seat: self.silent.get(seat, now) for seat in waited}
        for seat, since in list(self.silent.items()):
            if now - since >= SILENT:
                del self.silent[seat]
                m.send(m.clients[seat], m.rescue(seat, m.sequence, "silent"))

    def settled(self):
        """Nothing is waiting for a decision, so the server may act for a seat."""
        m = self.match
        return m.window is None and m.held is None and not m.result and not self.halted and m.open_at is not None

    def hand_over(self):
        """A Deity AI plays for whoever is gone, until they return."""
        m = self.match
        if not self.settled():
            return
        for seat in sorted(self.recalled):
            if seat in self.removed & m.living:
                self.regent(seat, ABSENT)
            self.recalled.discard(seat)
            self.save("recalled", sorted(self.recalled))
        if self.expelled is not None:
            seat, self.expelled = self.expelled, None
            if seat in m.living - self.removed:
                self.find_sides(final=True)
                self.regent(seat, REMOVED, sum(1 << i for i in self.sides[0]))
                self.notice("kicked", seat)
                self.show_out(seat, "kicked")
        for seat in sorted(m.living - self.removed):
            barred = seat in self.barred
            if barred and seat in m.joined:
                self.show_out(seat, "replaced")
            gone = seat not in m.joined and (barred or seat in self.skipped or self.away.get(seat, 0) >= RETURNING + self.wait)
            if gone and not self.regents[seat]:
                self.regent(seat, ABSENT)
                if not barred:
                    self.notice("regent", seat)
            elif seat in m.joined and self.regents[seat]:
                self.regent(seat, BACK)
                self.notice("returned", seat)

    def show_out(self, seat, reason):
        """End the session of a player whose seat Civ V takes."""
        m = self.match
        if seat in m.clients:
            self.tell(dict(over=dict(reason=reason, turn=m.turn, sides=self.sides, winner=None)), [seat])
            m.joined.discard(seat)
            m.clients[seat].close()

    def regent(self, seat, kind, side=0):
        self.match.regent(seat, kind, side)
        self.regents[seat] = kind

    def change_augments(self):
        """Between two decisions. A pause does not stop the administrator."""
        m = self.match
        while self.changes and m.window is None and m.held is None and not m.result and m.open_at is not None:
            seat, kind, value, order = self.changes.popleft()
            if seat in m.living and m.augment(seat, kind, value):
                continue
            if order is None:
                self.notice("unchanged", seats=[HOST])
            else:
                self.refused.append(order)
                self.save("refused", self.refused)

    def close_absent(self):
        """End the turn of a seat Civ V has played, or one that only its absent player could go on with."""
        m, here, turn = self.match, self.present(), self.match.turn
        for seat in sorted(m.living - m.completed - here):
            if not self.regents[seat]:
                continue
            if m.turn != turn or not self.settled() or ms() < m.open_at:
                return
            waiting = (m.living & here) - m.completed
            if m.game.send(f"duel view delegated {seat}") or m.joined & m.living and not waiting:
                self.stand_in(seat)

    def joined(self, seat):
        self.stuck.discard(seat)
        self.left_at.pop(seat, None)
        self.loading.pop(seat, None)
        self.publish([seat])

    def rescued(self, seat, stuck):
        """This player's game loads the server's state again, or can't and is out until they return."""
        if stuck:
            self.stuck.add(seat)
        self.notice("stuck" if stuck else "rescue", seat)

    def loads(self, seat):
        # A new copy of the game already includes anything the server did for this player.
        self.loading[seat] = ms()
        turn, seats = self.standing
        if seat in seats:
            seats.remove(seat)
            self.save("standing", self.standing)

    def disconnected(self, seat, playing):
        self.loading.pop(seat, None)
        if playing:
            self.left_at[seat] = ms()

    def stands_in(self, seat):
        return self.standing[0] == self.match.turn and seat in self.standing[1]

    def replaced(self, seat, sequence):
        """Whether the server has acted for this player since their running game last heard from it."""
        return self.stands_in(seat) or self.match.log.execute(
            "SELECT 1 FROM stand_in WHERE seat=? AND sequence>?", (seat, sequence)).fetchone() is not None

    # The clock

    @property
    def expired(self):
        return self.expired_turn == self.match.turn

    def opened(self):
        # Every game has this turn's opening time. An announced clock never restarts.
        if self.length is not None or self.match.turn == self.first or not self.timer:
            return
        seconds = self.match.game.send("duel view clock") if self.timer is True else self.timer
        if not seconds:
            return
        self.length = seconds * 1000
        self.left = 0 if self.expired else self.length + max(0, self.match.open_at - ms())
        self.run_clock()

    def advanced(self):
        self.length = self.left = self.deadline = None

    def run_clock(self):
        if self.length is None:
            return
        stopped = self.halted or not self.match.joined
        if stopped and self.deadline is not None:
            self.left, self.deadline = max(0, self.deadline - ms()), None
        elif not stopped and self.deadline is None:
            self.deadline = ms() + self.left
            self.publish()
        if self.deadline is not None and not self.expired and ms() >= self.deadline:
            self.expired_turn = self.match.turn
            self.save("expired", self.expired_turn)
            self.expired_at = ms()
            print(f"Time is up on turn {self.match.turn}", flush=True)
            self.publish()

    def publish(self, seats=None):
        at = self.left if self.deadline is None else self.deadline
        flags = (PAUSED if self.halted else 0) | (EXPIRED if self.expired else 0)
        self.tell(dict(timer=[self.match.turn, int(at or 0), int(self.length or 0), flags]), seats)

    async def finish_turn(self):
        m = self.match
        turn = m.turn
        self.expired_at = self.expired_at or ms()
        waiting = m.living - m.completed
        if ms() - self.expired_at >= GRACE and m.held is None:
            # Connected, but not answering. The other players should not wait.
            for seat in sorted(waiting & m.joined):
                print(f"Seat {seat} did not close turn {turn}", flush=True)
                m.joined.discard(seat)
                m.clients[seat].transport.abort()
        absent = sorted(waiting - self.present())
        shuffle(absent)  # Their units can be on the way to the same tile.
        for seat in absent:
            while m.window is not None:
                await m.held_selection(ms())
            # Another order may have settled during that wait.
            if m.turn != turn or m.result or m.held is not None or not self.expired or self.halted:
                return
            if seat in m.living - m.completed - self.present():
                self.stand_in(seat)

    def stand_in(self, seat):
        """Close an absent player's turn as their own game would: finish routes, leave choices for later."""
        m = self.match
        if not self.stands_in(seat):
            seats = self.standing[1] if self.standing[0] == m.turn else []
            self.standing = [m.turn, sorted({*seats, seat})]
            self.save("standing", self.standing)
            if not self.regents[seat]:
                self.notice("away", seat)
        for route in m.game.send(f"duel view routes {seat}"):
            if m.resume_for(seat, " ".join(map(str, route))):
                return
        m.duel(seat, dict(turn=m.turn, action="complete"))

    # Chat

    def tell(self, message, seats=None):
        for i in list(self.match.watchers) if seats is None else seats:
            if i in self.match.clients:
                self.match.send(self.match.clients[i], message)
        if (seats is None or HOST in seats) and getattr(self.match, "watching", None):
            self.match.watching.tell(message)

    def notice(self, code, *values, seats=None):
        # Each game words its own notice, in its own language.
        self.tell(dict(sender=-2, chat="|".join(map(str, (code, *values)))), seats)

    def say(self, seat, text):
        """Handle a chat line that is a command."""
        word, name = command(text)
        if word is None:
            return False
        if self.over:
            return True
        if word in ("", "help"):
            self.notice(word or "unknown", seats=[seat])
        elif word in ("pause", "unpause"):
            self.pause(seat, word)
        elif word in ("yes", "no"):
            self.cast(seat, word == "yes")
        elif word == "who":
            self.who(seat)
        elif word == "time":
            self.extend(seat)
        elif word == "claim":
            self.claim(seat)
        elif word == "kick":
            self.kick(seat, name)
        elif word == "ff":
            if not self.sides:
                self.notice("early", seats=[seat])
            else:
                side = next(i for i, seats in enumerate(self.sides) if seat in seats)
                self.vote("ff", seat, [self.sides[side]], side)
        elif word == "draw":
            if not self.sides:
                self.notice("noside", seats=[seat])
            else:
                self.vote("draw", seat, self.sides)
        elif self.match.turn >= self.remake_before:
            self.notice("late", self.remake_before, seats=[seat])
        else:
            # In a 1v1 both players must agree, even while one is disconnected.
            self.vote("remake", seat, [range(self.match.seats)], least=2)
        return True

    def host_says(self, text):
        """A command from the administrator who is watching. The panel on the website has all the others."""
        word = command(text)[0]
        if self.over:
            return
        if word in ("pause", "unpause"):
            self.pause(HOST, word)
        elif word == "who":
            self.who(HOST)
        elif self.tools and (tool := TOOL.fullmatch(text)):
            print("Administrator:", text, flush=True)
            seat, card, power = map(int, (tool[1] or tool[4], tool[2] or tool[5], tool[3] or 0))
            self.changes.append((seat, GRANT if tool[3] else REVOKE, card * 10 + power, None))
        else:
            self.notice("hosthelp", seats=[HOST])

    def who(self, seat):
        self.notice("who", ",".join(f"{i}:{self.doing(i)}" for i in sorted(self.match.living)), seats=[seat])

    def pause(self, seat, word):
        if word == "unpause" and self.missing:
            self.skipped |= self.missing
            self.missing = set()
        elif self.paused == (word == "pause"):
            self.notice(word, seat)
            return
        self.paused = word == "pause"
        self.save("paused", self.paused)
        self.expired_at = 0  # A pause does not use up the closing grace.
        self.run_clock()
        self.publish()
        self.notice(word, seat)

    # The administrator's orders from the website's panel

    def take_controls(self):
        """Carry out each new order once. The match service keeps the whole list in this match's folder."""
        try:
            rows = json.loads((self.match.storage / "controls.json").read_text(encoding="utf-8"))
        except FileNotFoundError:
            return
        for row in rows:
            if row["id"] > self.controlled:
                # Note it first. A restart must not repeat an order.
                self.controlled = row["id"]
                self.save("controlled", self.controlled)
                if not self.over:
                    print("Administrator:", row["kind"], json.dumps(row["data"]), flush=True)
                    getattr(self, "admin_" + row["kind"])(**row["data"])

    def admin_pause(self):
        self.pause(HOST, "pause")

    def admin_update(self):
        """The server is about to be updated. It resumes the match itself."""
        self.notice("update")
        self.pause(HOST, "pause")

    def admin_unpause(self):
        self.pause(HOST, "unpause")

    def admin_timer(self, seconds):
        """Change every turn's length, "auto", a number of seconds or 0 for no timer."""
        self.timer = True if seconds == "auto" else seconds
        self.save("timer", self.timer)
        # Games already closing this turn finish it. Otherwise it starts again with its full new time.
        if self.length is not None and not self.expired:
            self.advanced()
            self.publish()
        if self.match.open_at is not None and not self.expired:
            self.opened()
            self.publish()
        self.notice("timer", {"auto": -1}.get(seconds, seconds))

    def admin_computer(self, seat):
        """Civ V plays this seat until the administrator gives it back."""
        if seat in self.match.living - self.shut:
            self.barred.add(seat)
            self.save("barred", sorted(self.barred))
            self.notice("replaced", seat)

    def admin_restore(self, seat):
        """Its player may return, also after a vote removed them. Civ V plays on until they do."""
        if seat in self.shut:
            self.barred.discard(seat)
            self.save("barred", sorted(self.barred))
            self.recalled.add(seat)
            self.save("recalled", sorted(self.recalled))
            self.notice("restored", seat)

    def admin_augment(self, seat, card, power):
        """Like the developer panel in a watching copy. A power of 0 removes the augment."""
        if self.tools:
            self.changes.append((seat, GRANT if power else REVOKE, card * 10 + power, self.controlled))

    def admin_remake(self):
        self.end("remake", host=True)

    def admin_end(self, winner):
        """End the match for the side of this seat, or without a result."""
        self.find_sides(final=True)
        if winner is None:
            self.end("stopped")
        else:
            self.end("decided", next(i for i, side in enumerate(self.sides) if winner in side))

    def kick(self, seat, name):
        m = self.match
        others = sorted(m.living - self.removed - {seat})
        if len(others) < 2:
            self.notice("duel", seats=[seat])
            return
        known = {i: self.names[i].casefold() if i < len(self.names) else "" for i in others}
        name = name.casefold()
        found = ([i for i in others if known[i] == name] or [i for i in others if name == str(i + 1)] or
                 [i for i in others if name and known[i].startswith(name)])
        if len(found) != 1:
            self.notice("whom", ",".join(map(str, others)), seats=[seat])
            return
        # Everyone else decides, and never one player alone.
        self.vote("kick", seat, [set(others) - set(found) | {seat}], found[0], least=2)

    def doing(self, seat):
        m = self.match
        return ("computer" if self.regents and self.regents[seat] else "away" if seat not in self.present() else "loading" if seat not in m.joined else
                "done" if seat in m.completed else "playing")

    def extend(self, seat):
        used = self.extended.get(str(seat), 0)
        if self.length is None or self.expired or self.halted:
            self.notice("notime", seats=[seat])
        elif used >= MORE_USES:
            self.notice("nomore", MORE_USES, seats=[seat])
        else:
            self.extended[str(seat)] = used + 1
            self.save("extended", self.extended)
            self.length += MORE
            self.left += MORE
            if self.deadline is not None:
                self.deadline += MORE
            self.publish()
            self.notice("time", seat, MORE // 1000, MORE_USES - used - 1)

    def claim(self, seat):
        """Win against a side whose players have all left."""
        m = self.match
        others = (m.living - {seat} if m.seats == 2 else
                  next((m.living & set(side) - self.removed for side in self.sides or () if seat not in side), None))
        if others is None:
            self.notice("noside", seats=[seat])
            return
        left = max((CLAIM - self.away.get(i, 0) for i in others), default=CLAIM)
        if any(i in m.joined for i in others):
            self.notice("here", seats=[seat])
        elif left > 0:
            self.notice("wait", int(left / 1000) + 1, seats=[seat])
        else:
            self.find_sides(final=True)
            self.end("absent", next(i for i, side in enumerate(self.sides) if seat in side))

    # Votes

    def vote(self, kind, seat, groups, side=-1, least=1):
        """Start a vote, or agree to the same one. More than half of each group must agree."""
        if self.ballot is None:
            self.ballot = SimpleNamespace(kind=kind, side=side, groups=[set(g) for g in groups], least=least, starter=seat,
                                          yes=set(), no=set(), ends=ms() + VOTE)
        elif (self.ballot.kind, self.ballot.side) != (kind, side):
            self.notice("busy", seats=[seat])
            return
        self.cast(seat, True)

    def cast(self, seat, agree):
        b = self.ballot
        if b is None or not any(seat in group for group in b.groups):
            self.notice("novote", seats=[seat])
            return
        (b.yes if agree else b.no).add(seat)
        (b.no if agree else b.yes).discard(seat)
        # Count only on a new vote. A teammate who drops out never passes one.
        here = [group & self.match.watchers for group in b.groups]
        need = [max(b.least, len(group) // 2 + 1) for group in here]
        have = [len(b.yes & group) for group in here]
        if all(n >= least for n, least in zip(have, need)):
            self.ballot = None
            if b.kind == "ff":
                self.end("concede", 1 - b.side)
            elif b.kind == "kick":
                self.expelled = b.side
            else:
                self.end(b.kind)
        elif not agree and any(len(group - b.no) < least for group, least in zip(here, need)):
            self.ballot = None
            self.notice("rejected", b.kind, b.side)
        else:
            left = max(1, round((b.ends - ms()) / 1000))
            # A draw is counted for West and for East.
            count = [f"{n}/{least}" for n, least in zip(have, need)] if len(need) > 1 else [have[0], need[0]]
            for i in sorted(self.match.watchers):
                asked = i in set().union(*b.groups) - b.yes - b.no
                self.notice("vote", b.kind, b.starter, *count, b.side, left, int(asked), seats=[i])

    def count_votes(self):
        if self.ballot and ms() >= self.ballot.ends:
            self.notice("expired", self.ballot.kind, self.ballot.side)
            self.ballot = None

    # The end

    def find_sides(self, final=False):
        m = self.match
        if self.sides or (self.checked == m.sequence and not final):
            return
        self.checked = m.sequence
        homes = m.game.send("duel view homes")
        if final or all(founded or seat not in m.living for seat, founded, _ in homes):
            # West against east, by each player's first city. Someone who
            # fell before founding one counts from where they started.
            order = [seat for seat, _, _ in sorted(homes, key=lambda home: (home[2], home[0]))]
            half = len(order) // 2
            self.sides = [sorted(order[:half]), sorted(order[half:])]
            self.save("sides", self.sides)
            self.notice("sides", *(",".join(map(str, side)) for side in self.sides))

    def beaten(self):
        # A removed player's AI does not keep a side in the match by itself.
        return bool(self.sides) and any(not (self.match.living - self.removed) & set(side) for side in self.sides)

    def finish(self):
        m = self.match
        self.find_sides(final=True)
        if m.result:
            # Without teams, the engine's team number is the seat.
            winner = next((i for i, side in enumerate(self.sides) if m.result["team"] in side), None)
            self.end("victory", winner, victory=m.result["victory"])
        else:
            self.end("eliminated", next(i for i, side in enumerate(self.sides) if (m.living - self.removed) & set(side)))

    def end(self, reason, winner=None, **more):
        m = self.match
        self.over = dict(reason=reason, turn=m.turn, sequence=m.sequence, sides=self.sides, winner=winner, **more)
        self.save("over", self.over)
        self.report()
        print("Match over", json.dumps(self.over), flush=True)
        if reason != "victory":
            # A native victory already has its own screen and final check.
            self.notice(reason, *([winner] if winner is not None else [HOST] if more.get("host") else []))
        # Let the last order and its state checks arrive before ending the sessions.
        self.closing = ms() + {"victory": 60000, "eliminated": 5000}.get(reason, 0)

    def close(self):
        # A match restarted after its end has nothing left to deliver.
        if not hasattr(self, "closing") or not self.match.watchers or ms() >= self.closing:
            self.tell(dict(over=self.over))
            self.done.set()
