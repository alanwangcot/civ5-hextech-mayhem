-- Copyright (c) 2026 Alan Wang
-- Run tests/mp_probe/RoomScreen.lua against recorded controls and user data.
local path = arg[0]:gsub("[^/\\]+$", "") .. "mp_probe/RoomScreen.lua"
local file = assert(io.open(path, "rb"))
local source = file:read("*a")
file:close()
file = assert(io.open((path:gsub("lua$", "xml")), "rb"))
local xml = file:read("*a"):gsub("<!%-%-.-%-%->", "")
file:close()

-- The names in each part of the layout, and whether each starts hidden. A running game has no room panel.
local function names(text)
    local out = {}
    for tag in text:gmatch("<%w+%s[^>]*>") do
        local id = tag:match('%sID="(%w+)"')
        if id then out[id] = { hidden = tag:find('Hidden="1"') ~= nil } end
    end
    return out
end
local instances = {}
local screen = xml:gsub('<Instance Name="(%w+)">(.-)</Instance>', function(name, body)
    instances[name] = names(body)
    return ""
end)
local ids = { menu = names(screen), game = names((screen:gsub('(<Box ID="Panel"[^>]*>).-\n\t</Box>', "%1"))) }
assert(ids.menu.ChatEntry and not ids.game.ChatEntry and ids.game.Panel and ids.game.Vote)

local function open(inGame, store, native)
    local update
    -- A label is 20 high for every 40 letters. A stack adds up what it shows.
    local function widget()
        return { width = 0, height = 0, children = {},
                 SetHide = function(self, v) self.hidden = v end, SetText = function(self, v) self.text = v end,
                 SetOffsetVal = function(self, x, y) self.y = y end, SetSizeY = function(self, v) self.height = v end,
                 GetSizeY = function(self) return self.text and 20 * math.max(1, math.ceil(#self.text / 40)) or self.height end,
                 CalculateSize = function(self)
                     self.height = 0
                     for _, row in ipairs(self.children) do
                         if not row.Root.hidden then self.height = self.height + (row.Root.height or 0) end
                     end
                 end,
                 CalculateInternalSize = function(self) self.sized = (self.sized or 0) + 1 end, ReprocessAnchoring = function() end,
                 GetScrollValue = function(self) return self.scroll or 0 end, SetScrollValue = function(self, v) self.scroll = v end,
                 ClearString = function(self) self.cleared = (self.cleared or 0) + 1 end,
                 RegisterCallback = function(self, event, f) if f then self.click = f else self.enter = event end end }
    end
    local function named(known, where)
        return setmetatable({}, { __index = function(t, k)
            assert(known[k], k .. " is not in " .. where)
            t[k] = widget()
            t[k].hidden = known[k].hidden
            return t[k]
        end })
    end
    local controls = named(inGame and ids.game or ids.menu, "RoomScreen.xml")
    local seen = { loaded = {}, icons = {}, sounds = 0 }
    local player = { Units = function()
        local done
        return function(owner) if not done then done = true return { GetX = function() return 7 end, GetY = function() return 9 end } end end
    end, GetCivilizationType = function() return 1 end }
    local rome = { Type = "CIVILIZATION_ROME", PortraitIndex = 3, IconAtlas = "CIVS", ShortDescription = "罗马" }
    local env = setmetatable({
        LuaEvents = { CHMRemake = { Add = function(f) seen.remake = f end }, CHMVote = { Add = function(f) seen.vote = f end } },
        include = function() end, Controls = controls, Mouse = { eLClick = 1 }, KeyEvents = { KeyDown = 256 }, Keys = { VK_ESCAPE = 27, VK_RETURN = 13 },
        ContextPtr = { SetUpdate = function(_, f) update = f end, SetInputHandler = function(_, f) seen.key = f end,
                       BuildInstanceForControl = function(_, name, row, stack)
                           assert(not inGame, "A running game has no rows")
                           local parts = named(assert(instances[name], name), name)
                           setmetatable(row, { __index = function(_, k) return k ~= "line" and parts[k] or nil end })
                           stack.children[#stack.children + 1] = row
                       end },
        Modding = { OpenUserData = function(name, version)
                        assert(name == "CHM Room" and version == 1)
                        return { GetValue = function(k) return store[k] end,
                                 -- Civ V's table turns a number written as text into a number.
                                 SetValue = function(k, v) store[k] = tonumber(v) or v end }
                    end, CanLoadSavedGame = function(p) return seen.blocked and 1 or 0 end },
        PreGame = { GetFileHeader = function(p) return p == "good" and { GameType = 5 } or nil end,
                    SetInternetGame = function() assert(not inGame) end, SetGameType = function() assert(not inGame) end },
        GameTypes = { GAME_SINGLE_PLAYER = 5 },
        GameInfo = { Civilizations = { [1] = rome, CIVILIZATION_ROME = rome },
                     Civilization_Leaders = function(where)
                         assert(where == "CivilizationType = 'CIVILIZATION_ROME'", where)
                         return function() return { LeaderheadType = "LEADER_AUGUSTUS" } end
                     end,
                     Leaders = { LEADER_AUGUSTUS = { PortraitIndex = 12, IconAtlas = "LEADERS", Description = "奥古斯都" } } },
        Players = { [0] = player },
        Game = { GetActivePlayer = function() return 0 end, GetGameTurn = function() return 0 end,
                 ChmProbeServerStatus = function() if not native then return 1 end end,
                 ChmProbeSendChat = function(text, to) assert(to == -1) seen.said = text return true end },
        Locale = { ConvertTextKey = function(s, a, b) return s == "TXT_KEY_RANDOM_LEADER_CIV" and a .. " - " .. b or s end,
                   GetCurrentLanguage = function() return { Type = "en_US" } end },
        IconHookup = function(index, size, atlas, image) assert(size == 64) seen.icons[image] = atlas .. index end,
        UIManager = { SetUICursor = function() end, GetScreenSizeVal = function() return 1920, seen.screen or 1200 end },
        SystemUpdateUIType = { ScreenResize = 9 },
        Events = { ExitToMainMenu = function() seen.left = (seen.left or 0) + 1 end, PlayerChoseToLoadGame = function(p) seen.loaded[#seen.loaded + 1] = p end,
                   UserRequestClose = function() seen.exit = true end, AudioPlay2DSound = function() seen.sounds = seen.sounds + 1 end,
                   SystemUpdateUI = { Add = function(f) seen.resize = f end } },
    }, { __index = _G })
    local run = assert(loadstring("local inGame = " .. tostring(inGame) .. "\n" .. source))
    setfenv(run, env)()
    seen.controls = controls
    seen.tick = function(n) for _ = 1, n or 1 do update(.5) end end
    seen.rows = function(stack)
        local out = {}
        for _, row in ipairs(controls[stack].children) do if not row.Root.hidden then out[#out + 1] = row end end
        return out
    end
    return seen
end

local function state(beat, phase, id, file, extra, ask)
    return table.concat({ beat, phase, ask or "", id or "", file or "", "标题", "消息", "准备", extra }, "\n")
end
local rows = "Bea\t\t未连接\t\nAlan [COLOR_RED]\tCIVILIZATION_ROME\t已连接\ty"

-- A value left behind by an earlier session never changes, so it does nothing.
local store = { state = state(1, "load", "old", "good") }
local menu = open(false, store)
menu.tick(20)
assert(menu.controls.Panel.hidden and #menu.loaded == 0)
assert(menu.key(256, 27) == false, "Escape belongs to the menu while no room is open")

-- The room opens on the first change. Your own slot is on top. Civ's markup in a name stays plain.
store.state = state(2, "room", "", "", rows, "t1")
menu.tick()
assert(not menu.controls.Panel.hidden and menu.controls.Title.text == "标题")
assert(store.seen == "t1|menu", store.seen)
local you, others = menu.rows("You"), menu.rows("Others")
assert(#you == 1 and #others == 1)
assert(you[1].Name.text == "Alan ［COLOR_RED］" and you[1].Civ.text == "奥古斯都 - 罗马" and you[1].ReadyHighlight.hidden)
assert(menu.icons[you[1].Portrait] == "LEADERS12" and menu.icons[you[1].Icon] == "CIVS3")
assert(others[1].Name.text == "Bea" and others[1].Leader.hidden and others[1].Symbol.hidden)
assert(menu.key(256, 27) == true and menu.key(256, 13) == false)
menu.controls.Exit.click()
assert(menu.exit)
menu.controls.Ready.click()
assert(store.ready == "2|1", store.ready)
menu.controls.Ready.click()
assert(store.ready == "2|2", store.ready)

-- Eight players: you and seven others. Ready ones are green. Smaller rooms hide the spare rows.
local eight = {}
for i = 1, 8 do eight[i] = "Player" .. i .. "\tCIVILIZATION_ROME\t" .. (i < 5 and "Ready" or "Not open") .. "\t" .. (i == 6 and "y" or "") .. (i < 5 and "r" or "") end
store.state = state(2.5, "room", "", "", table.concat(eight, "\n"))
menu.tick()
others = menu.rows("Others")
assert(#others == 7 and menu.rows("You")[1].Name.text == "Player6")
for i, row in ipairs(others) do
    local number = i < 6 and i or i + 1
    assert(row.Name.text == "Player" .. number and row.ReadyHighlight.hidden == (number > 4), i)
end
-- An older launcher sends no fourth part. A "Ready" there names nobody.
store.state = state(2.6, "room", "", "", "Ann\tCIVILIZATION_ROME\tNot open\nBob\tCIVILIZATION_ROME\tReady")
menu.tick()
assert(menu.rows("You")[1].Name.text == "Ann" and #menu.rows("Others") == 1)
store.state = state(2.7, "room", "", "", rows)
menu.tick()
assert(#menu.rows("Others") == 1 and menu.rows("You")[1].Name.text == "Alan ［COLOR_RED］")

-- The first five settings have a frame each. A long list below them gets the height it needs.
store.settings = "地图：高地\n地图大小：决斗\n速度：快速\n难度：天神\n起始时代：远古\n城邦：0\n规则：" .. ("很长的规则、"):rep(9)
store.state = state(2.71, "room", "", "", rows)
menu.tick()
local lines = menu.rows("Settings")
assert(#lines == 7 and lines[1].Text.text == "地图：高地" and lines[6].Root.height == 22 and lines[7].Root.height > 60)
store.settings = "地图：高地"
store.state = state(2.72, "room", "", "", rows)
menu.tick()
assert(#menu.rows("Settings") == 1)

-- The chat follows new lines, unless its reader has scrolled up. Markup in it stays plain.
assert(menu.controls.ChatBox.hidden)
local function talk(count, last, mine)
    local out = { "chat" }
    for i = 1, count do out[#out + 1] = "Bea\t第" .. i .. "行\t" end
    if last then out[#out + 1] = "Alan\t" .. last .. "\t" .. (mine and "y" or "") end
    store.chat = table.concat(out, "\n")
    store.state = state(tonumber(store.state:match("^[%d.]+")) + .001, "room", "", "", rows)
    menu.tick()
end
talk(0)
assert(not menu.controls.ChatBox.hidden and #menu.rows("Chat") == 0 and menu.sounds == 0)
menu.controls.ChatScroll.height = 118
talk(20, "[ICON_GOLD][NEWLINE]hi")
assert(menu.sounds == 1 and menu.controls.ChatScroll.scroll == 1)
lines = menu.rows("Chat")
assert(#lines == 21 and lines[21].Text.text == "Alan: ［ICON_GOLD］［NEWLINE］hi" and lines[1].Root.height == 23)
menu.controls.ChatScroll.scroll = .5
talk(40, "mine", true)
assert(menu.sounds == 1, "Your own line makes no sound")
-- The same lines stay in view: half of (21 * 23 - 118) above a list of 41.
assert(math.abs(menu.controls.ChatScroll.scroll * (41 * 23 - 118) - .5 * (21 * 23 - 118)) < .001)
local texts = menu.controls.ChatEntry.cleared
menu.tick()
assert(menu.controls.ChatEntry.cleared == texts, "A refresh leaves the typed text alone")

-- Enter sends the line and nothing else. Every line gets a new name, and a number stays a text.
local ready = store.ready
menu.controls.ChatEntry.enter("007")
menu.controls.ChatEntry.enter("   ")
menu.controls.ChatEntry.enter("你好 [COLOR_RED]")
assert(store.say1 == ">007" and store.say2 == ">你好 [COLOR_RED]" and not store.say3 and store.ready == ready)
assert(menu.controls.ChatEntry.cleared == 3 and #menu.loaded == 0)
store.say1, store.say2 = nil, nil
open(false, store).controls.ChatEntry.enter("after a match")
assert(store.say3 == ">after a match" and not store.say1, "A new menu goes on counting")

-- The room takes the staging room's place on every screen, down to Civ V's smallest.
local function number(pattern) return tonumber((assert(xml:match(pattern), pattern))) end
local row, list = number('<Container ID="Root" Size="575,(%d+)"'), number('ID="OthersScroll" Anchor="L,T" Offset="18,(%d+)"')
local settings, chat = number('ID="SettingsScroll" Anchor="L,T" Offset="629,(%d+)"'), number('ID="ChatBox" Anchor="C,B" Size="925,160" Offset="0,(%d+)"') + 160
for height, fits in pairs({ [768] = 3, [1080] = 7, [1200] = 7 }) do
    menu.screen = height
    menu.resize(9)
    local all, top = menu.controls.MainGrid.height, menu.controls.VerticalTrim
    assert(all - 39 <= height, height)
    assert(list + menu.controls.OthersScroll.height <= all - chat and settings + menu.controls.SettingsScroll.height <= all - chat, height)
    assert(menu.controls.OthersScroll.height >= fits * row, height .. " shows too few players")
end

-- The panel goes away when the launcher stops answering, and comes back.
menu.tick(13)
assert(menu.controls.Panel.hidden)
store.state = state(3, "room", "", "", rows)
menu.tick()
assert(not menu.controls.Panel.hidden)

-- One request loads once, and the next game does not repeat it.
store.state = state(4, "load", "s-1", "good")
menu.tick()
store.seen = nil
store.state = state(5, "load", "s-1", "good", nil, "t2")
menu.tick()
assert(#menu.loaded == 1 and store.loading == "s-1" and not store.seen)
local game = open(true, store)
game.tick()
store.state = state(6, "load", "s-1", "good", nil, "t2")
game.tick()
assert(#game.loaded == 0 and store.seen == "t2|game|0|1|CIVILIZATION_ROME|7,9", store.seen)

-- A remake shows its notice, then loads the new map from the running game.
store.state = state(7, "room", "", "", rows)
game.tick()
assert(not game.controls.Notice.hidden and game.controls.NoticeText.text == "消息" and game.controls.Panel.hidden)
store.state = state(8, "load", "s-2", "good")
game.tick()
assert(#game.loaded == 1 and game.controls.Notice.hidden)

-- A vote asks once, counts down and never outlives the server's own limit.
assert(game.controls.Vote.hidden)
game.vote("Remake the map?  1/2", 30, true)
assert(not game.controls.Vote.hidden and not game.controls.VoteYes.hidden and game.controls.VoteLeft.text == "30s")
game.tick(4)
assert(game.controls.VoteLeft.text == "28s", game.controls.VoteLeft.text)
game.controls.VoteYes.click()
assert(game.said == "/yes" and game.controls.VoteYes.hidden and game.controls.VoteNo.hidden and not game.controls.Vote.hidden)
game.vote("Remake the map?  2/3", 10, true)
game.controls.VoteNo.click()
assert(game.said == "/no")
game.vote()
assert(game.controls.Vote.hidden)
game.vote("Remake the map?  1/2", 2, false)
assert(game.controls.VoteYes.hidden and game.controls.VoteNo.hidden)
game.tick(11)
assert(game.controls.Vote.hidden)
menu.vote("Remake the map?  1/2", 30, true)
assert(menu.controls.Vote.hidden, "Only a running game shows votes")

-- After a passed vote the finished map is covered until the new one opens.
local earlier = store
store = { state = state(1, "room") }
local voted = open(true, store)
voted.tick()
store.state = state(2, "room", "", "", rows)
voted.tick()
assert(voted.controls.Veil.hidden and not voted.controls.Notice.hidden)
voted.remake()
store.state = state(3, "room", "", "", rows)
voted.tick()
assert(not voted.controls.Veil.hidden and voted.controls.Notice.y == 540 and voted.controls.Panel.hidden)
store.state = state(4, "load", "s-9", "good")
voted.tick()
assert(#voted.loaded == 1 and not voted.controls.Veil.hidden and not voted.controls.Notice.hidden)
-- It never outlives the launcher.
voted.tick(13)
assert(voted.controls.Veil.hidden and voted.controls.Notice.hidden)
store = earlier

-- After a match the game goes to the main menu once. The menu shows the room and answers.
local over = { state = state(1, "room") }
local ended = open(true, over)
ended.tick()
over.state = state(2, "room", "", "", rows, "o1")
ended.tick()
assert(not ended.controls.Notice.hidden and not ended.left)
for beat = 3, 4 do
    over.state = state(beat, "menu", "", "", rows, "o2")
    ended.tick()
end
assert(ended.left == 1 and over.seen:find("^o2|game"), over.seen)
local after = open(false, over)
after.tick()
over.state = state(5, "menu", "", "", rows, "o3")
after.tick()
assert(over.seen == "o3|menu" and not after.controls.Panel.hidden and not after.left)

-- A missing save, or one needing other content, is reported instead of loaded.
store.state = state(9, "load", "s-3", "bad")
game.tick()
assert(#game.loaded == 1 and store.failed == "s-3" and store.loading == "s-2")
game.blocked = true
store.state = state(10, "load", "s-4", "good")
game.tick()
assert(#game.loaded == 1 and store.failed == "s-4")
-- Previous room activity must never replace a player's locally hosted multiplayer save.
local standalone = { state = state(1, "room") }
local personal = open(true, standalone, true)
personal.tick()
standalone.state = state(2, "menu", "", "", rows, "old")
personal.tick()
standalone.state = state(3, "load", "stale", "good")
personal.tick()
assert(not personal.left and not standalone.seen and #personal.loaded == 0)
print("Room screen passed")
