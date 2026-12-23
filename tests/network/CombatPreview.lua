-- Exercise the packaged BNW script with reused combat rows.
local game = assert(os.getenv("CHM_UI_TEST_GAME"))
local generated = assert(os.getenv("CHM_UI_TEST_TEXT"))
local eui = os.getenv("CHM_UI_TEST_EUI")
local lang = assert(os.getenv("CHM_UI_TEST_LANG"))
local zh = lang == "ZH_HANT_HK"
local manager = eui and "EUI" or "stock"

-- The release runner has EnemyUnitPanel.lua but no stock InstanceManager.lua.
-- Reuse the same rows without clearing their text so stale labels fail the test.
local function rowPool(_, key, root, parent)
    local rows, used = {}, 0
    return {
        ResetInstances=function()
            for i=1,used do rows[i][root]:SetHide(true) end
            used=0
        end,
        GetInstance=function()
            used=used+1
            if not rows[used] then
                rows[used]={}
                ContextPtr:BuildInstanceForControl(key, rows[used], parent)
            end
            rows[used][root]:SetHide(false)
            return rows[used]
        end
    }
end

function include(name)
    if name == "CHMCombatNames" then dofile(generated .. "/" .. name .. ".lua")
    elseif name == "CHMCombatPreview" then dofile("ui/CHMCombatPreview.lua")
    elseif name ~= "IconSupport" then
        local path=(eui and eui .. "/zEUI/" or game .. "/Assets/UI/") .. name .. ".lua"
        if name=="InstanceManager" and not eui then
            local file=io.open(path,"r")
            if not file then
                manager="pooled test rows"
                InstanceManager={new=rowPool}
                return
            end
            file:close()
        end
        dofile(path)
    end
end

local function noop() end
local function zero() return 0 end
local function no() return false end
local function label()
    local function text(self, value) self.text = value end
    return {text="", SetText=text, LocalizeAndSetText=text,
        SetHide=function(self, hide) self.hidden=hide end,
        ChangeParent=function(self, parent) self.parent=parent end}
end
local items = {}
ContextPtr = {
    GetID=function() return "EnemyUnitPanel" end, SetShowHideHandler=noop,
    BuildInstance=function(_, _, row) row.Text=label() end,
    BuildInstanceForControl=function(_, _, row, parent)
        row.Text, row.Value=label(), label()
        row.Text.parent=parent
        items[#items+1]=row
    end
}
local function find(parent, part)
    for _, row in ipairs(items) do
        if row.Text.parent == parent and not row.Text.hidden and row.Text.text:find(part,1,true) then
            return row.Value.text
        end
    end
end
local mine, theirs = {CalculateSize=noop}, {CalculateSize=noop}
local blank = setmetatable({GetSize=function() return {x=64} end}, {__index=function() return noop end})
Controls = setmetatable({MyCombatResultsStack=mine, TheirCombatResultsStack=theirs},
    {__index=function(_, key) if key~="Scrap" then return blank end end})
Locale = {GetCurrentLanguage=function() return {Type=lang} end,
    ConvertTextKey=tostring, ToUpper=string.upper, ToNumber=tostring}
Events = {WorldMouseOver={Add=noop}, SerialEventMouseOverHex={Add=noop}}
Mouse, Vector2 = {}, noop
GameDefines = {MAX_HIT_POINTS=100, BONUS_PER_ADJACENT_FRIEND=10}
DomainTypes = {DOMAIN_LAND=0, DOMAIN_SEA=1, DOMAIN_AIR=2}
CombatPredictionTypes = {}

-- Unrelated stock modifiers are zero. The two generic rows include G122 and P149.
local function object(t)
    return setmetatable(t, {__index=function(_, k)
        if k:sub(1,2)=="Is" then return no end
        return zero
    end})
end
Players = {[1]=object({GetCapitalCity=noop}), [2]=object({GetCapitalCity=noop})}
local plot=object({GetFeatureType=function() return -1 end})
local attacker, defender, city, support, ranged, bombard, noRetaliation
local function unit(owner)
    return object({
        GetOwner=function() return owner end,
        GetPlot=function() return plot end, Plot=function() return plot end,
        IsCombatUnit=function() return true end,
        GetMaxAttackStrength=function() return 2000 end,
        GetBaseRangedCombatStrength=function() return ranged and 20 or 0 end,
        GetMaxRangedCombatStrength=function() return 2000 end,
        GetStrengthValue=function(_, attacking) bombard=attacking return 3000 end,
        GetMaxHitPoints=function() return 200 end,
        GetGarrisonedUnit=noop, GetFireSupportUnit=function() return support end,
        GetNumEnemyUnitsAdjacent=function() return 1 end,
        CityAttackModifier=function() return 35 end,
        FlankAttackModifier=function() return 15 end,
        GetCombatDamage=function(self, _, _, damage, random, fromCity, toCity, target, other)
            assert(not random)
            if fromCity or self==defender then
                assert(target==attacker and (fromCity or other==true))
                return noRetaliation and 0 or 32
            end
            assert((toCity and not target and other==city) or (not toCity and target==defender))
            assert(damage==(support and 6 or 0))
            return 120
        end,
        GetRangeCombatDamage=function(self, target, targetCity, random)
            assert(not random)
            if self==support then assert(target==attacker) return 8 end
            assert((target==defender and not targetCity) or (targetCity==city and not target))
            return 120
        end,
        RangeCombatDamage=function(_, target) assert(target==defender) return 120 end
    })
end
attacker, defender, city = unit(1), unit(2), unit(2)
local rows, outgoing, incoming
Game = {GetCombatPrediction=zero,
    ChmPreviewDamage=function(target, targetCity, owner, amount)
        if target==attacker then assert(owner==(amount==8 and 3 or 2))
        elseif target==defender then assert(owner==1 or owner==city:GetOwner())
        else assert(targetCity==city and owner==1) end
        return math.floor(amount*0.75)
    end,
    ChmCombatPreview=function(a, d, ac, dc, fromRange)
        assert(fromRange==ranged)
        assert((a==attacker and not ac) or (ac==city and not a))
        assert((d==defender and not dc) or (dc==city and not d))
        return rows
    end
}
dofile(generated .. "/EnemyUnitPanel.lua")
function DoUpdateHealthBars(_, _, _, _, dealt, taken)
    outgoing, incoming = dealt, taken
end

local heading=zh and "來自海克斯的" or "From Augments"
ranged=true
rows={{side=1, card=477, kind="received", value=-25}}
UpdateCombatOddsCityVsUnit(city, defender)
assert(bombard and outgoing==90 and incoming==0 and not find(mine,heading))
assert(find(theirs,heading) and find(theirs,CHMCombatNames[477]):find("[COLOR_NEGATIVE_TEXT]-25%",1,true))

-- The reused defender heading must disappear in the fire-support spacer.
ranged=false
support=unit(3)
rows={{side=0, card=749, kind="flank", value=15}}
UpdateCombatOddsUnitVsUnit(attacker, defender)
assert(outgoing==90 and incoming==30 and not find(theirs,heading))
assert(find(mine,"TXT_KEY_EUPANEL_FLANKING_BONUS"):find("+10%",1,true))
assert(find(mine,CHMCombatNames[749]):find("+15%",1,true))

-- P116 stops retaliation, but does not erase the separate support shot.
noRetaliation=true
rows={{side=0, card=716, kind="retaliation", value=-100}}
UpdateCombatOddsUnitVsUnit(attacker, defender)
assert(incoming==6 and find(mine,CHMCombatNames[716]):find("[COLOR_POSITIVE_TEXT]-100%",1,true))
noRetaliation=false
support=nil
rows={{side=0, card=522, kind="strength", value=10}, {side=0,card=477,kind="received",value=-25},
      {side=0, card=673, kind="flatDamage", value=15}, {side=1, card=504, kind="flatStrength", value=3}}
UpdateCombatOddsUnitVsCity(attacker,city)
assert(not bombard and outgoing==90 and incoming==24 and find(mine,heading))
assert(find(mine,"TXT_KEY_EUPANEL_ATTACK_CITIES"):find("+25%",1,true))
assert(find(mine,zh and "物盡其用" or "Salvage Rights"):find("+10%",1,true))
assert(find(mine,CHMCombatNames[477]):find("[COLOR_POSITIVE_TEXT]-25%",1,true))
assert(find(mine,CHMCombatNames[673]):find("+15[ENDCOLOR]",1,true))
assert(find(theirs,CHMCombatNames[504]):find("+3[ENDCOLOR]",1,true))

ranged=true
rows={{side=0, card=489, kind="damage", value=20}, {side=1, card=490, kind="flatReceived", value=-10}}
UpdateCombatOddsUnitVsUnit(attacker, defender)
assert(outgoing==90 and incoming==0 and find(mine,heading) and find(theirs,heading))
assert(find(mine,CHMCombatNames[489]):find("+20%",1,true))
assert(find(theirs,CHMCombatNames[490]):find("[COLOR_NEGATIVE_TEXT]-10[ENDCOLOR]",1,true))
rows={{side=0, card=719, kind="remaining", value=5}}
UpdateCombatOddsUnitVsCity(attacker,city)
assert(find(mine,CHMCombatNames[719]):find("+5%",1,true))
rows={}
UpdateCombatOddsUnitVsCity(attacker,city)
assert(outgoing==90 and incoming==0 and not find(mine,heading) and not find(theirs,heading))

-- P24 troops can form a P152 Corps. Deduct both from the generic row on
-- their side, leaving stock promotions and unrelated conditional effects alone.
local extra="TXT_KEY_EUPANEL_EXTRA_PERCENT"
local promotion=zh and "晉升戰鬥力" or "Strength (promotion)"
attacker.GetExtraCombatPercent=function() return 90 end
defender.GetExtraCombatPercent=function() return 115 end
rows={{side=0, card=84, kind="strength", value=20}, {side=0, card=752, kind="strength", value=60},
      {side=0, card=731, kind="strength", value=5}, {side=1, card=752, kind="strength", value=100}}
UpdateCombatOddsUnitVsUnit(attacker,defender)
assert(find(mine,extra):find("+10%",1,true) and find(theirs,extra):find("+15%",1,true))
assert(find(mine,CHMCombatNames[84].." · "..promotion):find("+20%",1,true))
assert(find(mine,CHMCombatNames[752].." · "..promotion):find("+60%",1,true))
assert(find(mine,CHMCombatNames[731]):find("+5%",1,true))
assert(find(theirs,CHMCombatNames[752].." · "..promotion):find("+100%",1,true))
defender.GetExtraCombatPercent=function() return 20 end
rows={{side=1, card=84, kind="strength", value=20}}
UpdateCombatOddsCityVsUnit(city,defender)
assert(not find(theirs,extra) and find(theirs,CHMCombatNames[84]):find("+20%",1,true))
-- The bonus is only possible on an interception. It is a flat amount
-- and must not be deducted from the attacking aircraft's health up front.
ranged=true
attacker.GetDomainType=function() return DomainTypes.DOMAIN_AIR end
attacker.GetAirCombatDamage=function(_,unit,cityTarget,random)
    assert(not random and (unit==defender or cityTarget==city))
    return 80
end
defender.GetAirStrikeDefenseDamage=function() return 12 end
rows={{side=1,card=519,kind="intercept",value=20}}
UpdateCombatOddsUnitVsUnit(attacker,defender)
assert(outgoing==60 and incoming==9 and find(theirs,CHMCombatNames[519]):find("+20[ENDCOLOR]",1,true))
UpdateCombatOddsUnitVsCity(attacker,city)
assert(outgoing==60 and incoming==0)
print("BNW combat modifiers and damage previews passed (" .. manager .. ", " .. lang .. ")")
