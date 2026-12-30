-- Press the installed game's own map button as an observer and as a player.
-- CHM_UI_TEST_GAME is the Civ V folder, CHM_UI_TEST_EUI an optional UI_bc1.
local game=assert(os.getenv("CHM_UI_TEST_GAME"))
local eui=os.getenv("CHM_UI_TEST_EUI")
local function read(path)
    local file=assert(io.open(path,"rb"))
    local text=file:read("*a"):gsub("\r\n","\n")
    file:close()
    return text
end
-- Run one block of an installed script, from its first line to its last.
local function run(path,first,last)
    local text=read(path)
    local a=assert(text:find(first,1,true),"Unknown "..path)
    local _,b=text:find(last,a,true)
    assert(loadstring(text:sub(a,assert(b)),"="..path))()
end

local NONE,STANDARD,STRATEGIC=0,1,2
local view,observing,panel,lobby,screens,shutdown,mounts,events
Mouse={eLClick=1}
SlotStatus={SS_OBSERVER=5}
SS_OBSERVER=5
GameViewTypes={GAMEVIEW_NONE=NONE,GAMEVIEW_STANDARD=STANDARD,GAMEVIEW_STRATEGIC=STRATEGIC}
GAMEVIEW_NONE=NONE
PreGame={GetSlotStatus=function() return observing and 5 or 3 end}
Game={GetActivePlayer=function() return 0 end}
GetActivePlayer=Game.GetActivePlayer
Players={[0]={IsObserver=function() return observing end}}
-- The program draws the world for 1, the strategic map for 2 and clears the
-- screen to grey for 0. Its toggle knows only 1 and 2.
local function set(kind) view=kind;events.GameViewTypeChanged.fire(kind) end
function GetGameViewRenderType() return view end
function SetGameViewRenderType(kind) set(kind) end
function ToggleStrategicView() set(view==STRATEGIC and STANDARD or STRATEGIC) end

local function event()
    local all={}
    return {Add=function(f) all[#all+1]=f end,fire=function(...) for _,f in ipairs(all) do f(...) end end}
end
local function control()
    return {handlers={},hidden=true,SetHide=function(c,h) c.hidden=h end,
        -- A button holds one handler for each mouse event.
        RegisterCallback=function(c,kind,f) c.handlers[kind]=f end,
        ClearCallback=function(c,kind) c.handlers[kind]=nil end}
end

local function start(observer,fixed)
    view,observing,mounts,shutdown=STANDARD,observer,0,nil
    events={}
    for _,name in ipairs({"GameViewTypeChanged","SequenceGameInitComplete","GameplaySetActivePlayer","LoadScreenClose"}) do
        events[name]=event()
    end
    Events=events
    panel,lobby=control(),control()
    Controls={StrategicViewButton=panel,WorldViewControls=control(),StagingRoom=lobby}
    local installed=game.."/Assets/DLC/Expansion2/UI/InGame/"
    if eui then
        run(eui.."/YieldIconManager/MiniMapPanel.lua","Controls.StrategicViewButton:RegisterCallback(","\nend)")
        run(eui.."/InGame/InGame.lua","Events.GameViewTypeChanged.Add(","\nend)")
    else
        run(installed.."WorldView/MiniMapPanel.lua","function OnStrategicView()","RegisterCallback( Mouse.eLClick, OnStrategicView );")
        run(installed.."InGame.lua","function OnGameViewTypeChanged(","GameViewTypeChanged.Add(OnGameViewTypeChanged);")
    end
    local stock=panel.handlers[Mouse.eLClick]
    if fixed then
        local root={LoadNewContext=function() mounts=mounts+1;return {} end}
        local known={["/InGame"]=root,["/InGame/WorldView/MiniMapPanel/StrategicViewButton"]=panel}
        ContextPtr={LookUpControl=function(_,path) return known[path] end,SetShutdown=function(_,f) shutdown=f end}
        dofile("ui/CHMObserverMount.lua")
        for _,name in ipairs({"SequenceGameInitComplete","GameplaySetActivePlayer","LoadScreenClose"}) do events[name].fire(0,-1) end
    end
    return stock
end
local function press(count)
    local seen={}
    for i=1,count do
        panel.handlers[Mouse.eLClick]()
        seen[i]=view..(lobby.hidden and "" or " lobby")
    end
    return table.concat(seen,",")
end

-- Without the fix the way back from the strategic map leads through grey.
start(true,false)
assert(press(4)=="2,0 lobby,1,2")
-- With it an observer gets the two views of a player.
start(true,true)
assert(mounts==1 and press(5)=="2,1,2,1,2")
assert(lobby.hidden)
-- The handler must be gone before this screen's Lua thread is.
shutdown()
assert(panel.handlers[Mouse.eLClick]==nil)
-- A normal player keeps the game's own handler.
local stock=start(false,true)
assert(mounts==0 and panel.handlers[Mouse.eLClick]==stock and press(3)=="2,1,2")
shutdown()
assert(panel.handlers[Mouse.eLClick]==stock)
-- A player who starts observing later is covered as well, and back again.
observing=true
events.GameplaySetActivePlayer.fire(0,-1)
set(STANDARD)
assert(press(3)=="2,1,2")
observing=false
events.GameplaySetActivePlayer.fire(0,-1)
assert(press(2)=="1,2")
print("Observer map button: grey view and lobby without the fix, two views with it, shutdown and normal player passed",eui and "EUI" or "BNW")
