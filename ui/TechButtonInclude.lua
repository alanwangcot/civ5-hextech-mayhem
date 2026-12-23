if CHMTechButtonsLoaded then return end
CHMTechButtonsLoaded = true

-- Give only the original button renderer a player-specific view of GameInfo.
-- EUI looks up one override at a time. BNW reads every override during Gather.
local eui = GameInfoCache ~= nil and UserInterfaceSettings ~= nil
local db = eui and GameInfoCache or GameInfo
local view = setmetatable({}, {__index = function(_, key) return db[key] end})
local choices, civ, hiddenBuilds, extras = {}, nil, {}, {}
local function overrides(source, classKey, itemKey, prefix)
    return function(query)
        if query then
            local item = choices[query[classKey]]
            if item == nil then return source(query) end
            return function() return {[itemKey] = item} end
        end
        local rows = {}
        for row in source() do rows[#rows+1] = row end
        for class, item in pairs(choices) do
            if type(class) == "string" and class:sub(1,#prefix) == prefix then
                rows[#rows+1] = {CivilizationType=civ, [classKey]=class, [itemKey]=item}
            end
        end
        local i = 0
        return function() i=i+1 return rows[i] end
    end
end
view.Civilization_UnitClassOverrides = overrides(db.Civilization_UnitClassOverrides,
    "UnitClassType", "UnitType", "UNITCLASS_")
view.Civilization_BuildingClassOverrides = overrides(db.Civilization_BuildingClassOverrides,
    "BuildingClassType", "BuildingType", "BUILDINGCLASS_")

-- Suppress the normal unlock when an augment moves a build to an earlier tech.
local function filtered(source, hide)
    return setmetatable({}, {
        __index = function(_, key) return source[key] end,
        __call = function(_, query)
            local fetch, state, row = source(query)
            return function()
                repeat row = fetch(state, row) until not row or not hide(row, query)
                return row
            end
        end
    })
end
view.Builds = filtered(db.Builds, function(row, query)
    return query.PrereqTech and hiddenBuilds[row.Type]
end)

local loadButtons, err = Game.ChmLoadTechButtons(eui)
assert(loadButtons, err)(view, eui and view or nil)
local gather, draw = GatherInfoAboutUniqueStuff, AddSmallButtonsToTechButton
local chinese = string.upper(Locale.GetCurrentLanguage().Type) == "ZH_HANT_HK"
local function extra(tech, row, help, pedia)
    local list = extras[tech] or {}
    list[#list+1] = {row=row, help=help, pedia=pedia}
    extras[tech] = list
end

local function currentChoices()
    local result = Game.ChmTechOverrides()
    for _, id in ipairs({73,127,158,464,467,469,494,548,661,678}) do
        result[id] = Game.ChmHasAugment(id)
    end
    return result
end

local function populate(nextChoices)
    choices, hiddenBuilds, extras = nextChoices, {}, {}
    hiddenBuilds.BUILD_ROAD = choices[494]
    hiddenBuilds.BUILD_FORT = choices[678]
    local function build(id, key, earlier)
        if not choices[id] then return end
        local action = db.Builds[key]
        local improvement = db.Improvements[action.ImprovementType]
        if earlier then hiddenBuilds[key] = true end
        if earlier or improvement.CivilizationType ~= civ then
            extra(earlier or action.PrereqTech, action, Locale.ConvertTextKey(action.Description), improvement)
        end
    end
    build(73, "BUILD_TERRACE_FARM")
    if choices[467] then hiddenBuilds.BUILD_POLDER = true else build(127, "BUILD_POLDER") end
    build(464, "BUILD_CHATEAU", "TECH_CIVIL_SERVICE")
    build(469, "BUILD_FEITORIA", "TECH_COMPASS")
    if choices[661] then build(661, "BUILD_KASBAH", "TECH_CIVIL_SERVICE")
    else build(158, "BUILD_KASBAH") end
    if choices[548] then
        local nau = db.Units.UNIT_PORTUGUESE_NAU
        extra(nau.PrereqTech, nau, Locale.ConvertTextKey(nau.Description), nau)
    end
    extra("TECH_MILITARY_SCIENCE", {IconAtlas="CHM_FORMATIONS_ATLAS", IconIndex=0},
        chinese and "需要 P152 · 軍團基礎戰鬥力 +35%" or "Requires P152 · Corps +35% base strength")
    extra("TECH_REPLACEABLE_PARTS", {IconAtlas="CHM_FORMATIONS_ATLAS", IconIndex=1},
        chinese and "需要 P152 · 集團軍基礎戰鬥力 +60%" or "Requires P152 · Army +60% base strength")
    gather(civ)
end

function GatherInfoAboutUniqueStuff(civType)
    civ = civType
    populate(currentChoices())
end

local function showExtra(button, entry, size)
    local row = entry.row
    if eui then
        button:SetToolTipCallback(function() end)
        button:SetToolTipType()
        button:SetText("")
    end
    IconHookup(row.IconIndex or row.PortraitIndex, size, row.IconAtlas, button)
    button:SetHide(false)
    button:SetToolTipString(entry.help)
    if entry.pedia then
        techPediaSearchStrings[tostring(button)] = Locale.ConvertTextKey(entry.pedia.Description)
        button:RegisterCallback(Mouse.eRClick, GetTechPedia)
    else
        button:ClearCallback(Mouse.eRClick)
    end
end

-- Theology and Compass have six unlocks in a 200px strip. The 45px
-- portraits include transparent margins around roughly 31px of artwork.
local function expandedButtons(instance, tech)
    if instance.chmButtons then return instance.chmButtons end
    local buttons = {}
    ContextPtr:LookUpControl("/InGame"):BuildInstanceForControl("CHMTechUnlock", buttons, instance.TechButton)
    for i=1,5 do
        local button = instance["B"..i]
        button:ChangeParent(instance.TechButton)
        buttons["B"..i] = button
    end
    buttons.B6:SetVoid1(tech.ID)
    -- BNW and EUI wire research clicks to B1..B5 after drawing. Mirror the
    -- last binding while the renderer keeps separate tooltips and pedia links.
    local last = {}
    for _, method in ipairs({"SetVoids", "SetVoid1", "RegisterCallback", "ClearCallback"}) do
        last[method] = function(_, ...)
            buttons.B5[method](buttons.B5, ...)
            buttons.B6[method](buttons.B6, ...)
        end
    end
    instance.B5, instance.chmButtons = last, buttons
    return buttons
end

-- Both trees keep their button instances across openings. A draft, a test
-- grant or a lost card may have changed the player's unlocks in the meantime.
local tree = Controls.TechTreeScrollPanel and {}
-- BNW builds the tree while /InGame is still loading, before it calculates
-- the scroll range. Wait until the popup opens to request the extra controls.
-- EUI already draws on open and the chooser draws on demand.
local pending = tree and not eui and {}
function AddSmallButtonsToTechButton(instance, tech, limit, size, start)
    if not tech then return draw(instance.chmButtons or instance, tech, limit, size, start) end
    if tree then tree[tech.ID] = {instance, tech, limit, size, start} end
    local buttons = instance.chmButtons
    if size == 45 and limit == 5 and instance.TechButton and
        (tech.Type == "TECH_THEOLOGY" or tech.Type == "TECH_COMPASS") then
        if pending then
            pending[tech.ID] = tree[tech.ID]
            return 1
        end
        buttons = expandedButtons(instance, tech)
    end
    if buttons then limit = 6 end
    local slot = draw(buttons or instance, tech, limit, size, start)
    for _, entry in ipairs(extras[tech.Type] or {}) do
        if slot > limit then break end -- The tech tooltip also lists overflow.
        showExtra((buttons or instance)["B"..slot], entry, size)
        slot = slot + 1
    end
    if buttons then
        local step = slot > 6 and 33 or 38
        for i=1,6 do buttons["B"..i]:SetOffsetVal(59 + (i-1)*step, 9) end
    end
    return slot
end

if not tree then
    -- The stock research panel and chooser gather only at initialization.
    -- Update their class lists before the next game-data redraw.
    GameEvents.ChmCommandResult.Add(function(_, command, _, _, _, _, accepted)
        if accepted and command == 1171 then populate(currentChoices()) end
    end)
    GameEvents.ChmTestChange.Add(function(_, seat)
        if seat == Game.GetActivePlayer() then populate(currentChoices()) end
    end)
    Events.ActivePlayerTurnStart.Add(function() populate(currentChoices()) end)
else
    Events.SerialEventGameMessagePopupShown.Add(function(info)
        if info.Type ~= ButtonPopupTypes.BUTTONPOPUP_TECH_TREE and
           info.Type ~= ButtonPopupTypes.BUTTONPOPUP_CHOOSETECH and
           info.Type ~= ButtonPopupTypes.BUTTONPOPUP_CHOOSE_TECH_TO_STEAL then return end
        local nextChoices = currentChoices()
        local changed = false
        for key, value in pairs(nextChoices) do if choices[key] ~= value then changed = true break end end
        for key in pairs(choices) do if nextChoices[key] == nil then changed = true break end end
        local redraw = pending
        pending = nil
        if changed then
            populate(nextChoices)
            redraw = tree
        end
        if redraw then
            for _, args in pairs(redraw) do AddSmallButtonsToTechButton(unpack(args)) end
        end
    end)
end
