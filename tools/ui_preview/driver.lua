-- Drive ui/CHMDraft.lua into one screen and dump every control's state as JSON for render.py.
-- tools/ui_preview/run.py sets the environment and runs this with Lua 5.1 from the repo root:
--   CHM_UI_TEST_TEXT     folder with the generated CHM_English.lua / CHM_TraditionalChinese.lua
--   CHM_UI_TEST_LANG     EN_US or ZH_HANT_HK
--   CHM_PREVIEW          draft-0 | draft-1 | draft-2 | reading-2 | owned | ledger | targets | map | wonder-PYRAMID
--   CHM_PREVIEW_WONDER   installed wonder data for the selected screen and language
--   CHM_PREVIEW_OUT      JSON output path
--   CHM_PREVIEW_METRICS  metrics.lua with the game's Tw Cen MT glyph advances
local scenario=os.getenv("CHM_PREVIEW") or "draft-2"
local metrics=dofile(assert(os.getenv("CHM_PREVIEW_METRICS")))
local mode=os.getenv("CHM_UI_TEST_LANG") or "EN_US"
local chinese=mode=="ZH_HANT_HK"

---------------------------------------------------------------- layout tree
local function parseXml(text)
    text=text:gsub("<!%-%-.-%-%->",""):gsub("<%?.-%?>","")
    local root={tag="root",attrs={},children={}}
    local stack={root}
    for close,tag,attrs,selfclose in text:gmatch("<(/?)([%w_]+)(.-)(/?)>") do
        if close=="/" then table.remove(stack) else
            local node={tag=tag,attrs={},children={}}
            for k,v in attrs:gmatch('([%w_]+)="([^"]*)"') do node.attrs[k]=v end
            local parent=stack[#stack]
            node.parent=parent
            table.insert(parent.children,node)
            if selfclose~="/" then table.insert(stack,node) end
        end
    end
    return root
end
local file=assert(io.open("ui/CHMDraft.xml","rb"))
local tree=parseXml(file:read("*a"))
file:close()
local context=tree.children[1]
local templates,staticNodes={},{}
local function index(node,into)
    if node.attrs.ID then into[node.attrs.ID]=node end
    for _,child in ipairs(node.children) do index(child,into) end
end
for _,child in ipairs(context.children) do
    if child.tag=="Instance" then
        local nodes={}
        local root=child.children[1]
        index(root,nodes)
        templates[child.attrs.Name]={root=root,nodes=nodes}
    else index(child,staticNodes) end
end

---------------------------------------------------------------- text measurement (game font metrics)
local function codepoints(s)
    local list,i={},1
    while i<=#s do
        local c=s:byte(i)
        local n=c<0x80 and 1 or c<0xE0 and 2 or c<0xF0 and 3 or 4
        local cp=c
        if n==2 then cp=(c%32)*64+(s:byte(i+1)%64)
        elseif n==3 then cp=(c%16)*4096+(s:byte(i+1)%64)*64+(s:byte(i+2)%64)
        elseif n==4 then cp=(c%8)*262144+(s:byte(i+1)%64)*4096+(s:byte(i+2)%64)*64+(s:byte(i+3)%64) end
        list[#list+1]=cp
        i=i+n
    end
    return list
end
local function advance(cp,size)
    if cp==1 then return size end -- inline icon
    local m=metrics[size]
    return m.adv[cp] or (cp>=0x2E80 and size or math.floor(size*0.5))
end
local function wide(cp) return cp==1 or cp>=0x2E80 end
function MeasureText(text,size,wrap)
    if not text or text=="" then return 0,0 end
    local m=metrics[size]
    local width,lines=0,0
    for para in (text.."[NEWLINE]"):gmatch("(.-)%[NEWLINE%]") do
        para=para:gsub("%[COLOR_[%w_]+%]",""):gsub("%[ENDCOLOR%]",""):gsub("%[ICON_[%w_]+%]","\1")
        local cps=codepoints(para)
        local x,count,i=0,1,1
        while i<=#cps do
            local token,w={},0
            if wide(cps[i]) or cps[i]==32 then token={cps[i]};w=advance(cps[i],size);i=i+1
            else
                while i<=#cps and not wide(cps[i]) and cps[i]~=32 do w=w+advance(cps[i],size);i=i+1 end
            end
            if wrap and x>0 and x+w>wrap and not (#token==1 and token[1]==32) then
                count=count+1;x=0
            end
            if not (x==0 and #token==1 and token[1]==32 and count>1) then x=x+w end
            if x>width then width=x end
        end
        lines=lines+count
    end
    return width,lines*m.line
end

---------------------------------------------------------------- controls
local Control={}
Control.__index=Control
local serial=0
local function newControl(node,id,scope)
    serial=serial+1
    return setmetatable({id=id,node=node,scope=scope,serial=serial,state={},dyn={}},Control)
end
local function nodeSize(node)
    local w,h=(node and node.attrs.Size or ""):match("^([^,]+),([^,]+)$")
    return tonumber(w),tonumber(h)
end
local function fontSize(c)
    local f=c.state.font or (c.node and c.node.attrs.Font) or "TwCenMT18"
    return tonumber(f:match("%d+"))
end
function Control:ChangeParent(parent) self.parent=parent end
function Control:SetHide(value) self.state.hidden=value and true or false end
function Control:IsHidden()
    if self.state.hidden~=nil then return self.state.hidden end
    return self.node and self.node.attrs.Hidden=="1" or false
end
function Control:SetText(value) assert(type(value)=="string");self.state.text=value end
function Control:GetText() return self.state.text or "" end
function Control:SetToolTipString(value) self.state.tip=value end
function Control:SetDisabled(value) self.state.disabled=value and true or false end
function Control:IsDisabled() return self.state.disabled or false end
function Control:RegisterCallback(first,cb)
    if first==Mouse.eLClick or type(first)=="function" then self.click=cb or first end
end
function Control:ClearCallback(button) if button==Mouse.eLClick then self.click=nil end end
function Control:SetTexture(value) self.state.texture=value end
function Control:SetTextureAndResize(value) self.state.texture=value;self.state.fullTexture=true end
function Control:UnloadTexture() self.state.texture=nil end
function Control:SetTextureOffsetVal(x,y) self.state.texX,self.state.texY=x,y end
function Control:SetSizeY(v) self.state.sizeY=v end
function Control:SetSizeX(v) self.state.sizeX=v end
function Control:SetSizeVal(x,y) self.state.sizeX,self.state.sizeY=x,y end
function Control:GetSizeVal() return self:GetSizeX(),self:GetSizeY() end
function Control:SetOffsetY(v) self.state.offsetY=v end
function Control:SetOffsetX(v) self.state.offsetX=v end
function Control:SetOffsetVal(x,y) self.state.offsetX,self.state.offsetY=x,y end
function Control:SetFontByName(name) self.state.font=name end
function Control:SetAlpha(a) self.state.alpha=a end
function Control:SetColorByName(name) self.state.colorName=name end
function Control:SetColor(c) self.state.color=c end
function Control:SetScrollValue(v) self.state.scroll=v end
function Control:SetToBeginning() self.state.anim="begin" end
function Control:Play() self.state.anim="play" end
function Control:SetInputHandler(cb) self.input=cb end
function Control:CalculateSize() end
function Control:ReprocessAnchoring() end
function Control:CalculateInternalSize() end
function Control:DestroyAllChildren() self.dyn={} end
local function childControls(self)
    local list={}
    if self.node then
        for _,child in ipairs(self.node.children) do
            if child.tag~="ShowOnMouseOver" then
                local id=child.attrs.ID
                list[#list+1]=id and self.scope and self.scope[id] or {node=child,static=true}
            end
        end
    end
    for _,entry in ipairs(self.dyn) do list[#list+1]=entry.scope[entry.rootId] end
    return list
end
local function hiddenOf(c)
    if c.static then return c.node.attrs.Hidden=="1" end
    return c:IsHidden()
end
local function sizeOf(c,axis)
    if c.static then local w,h=nodeSize(c.node);return (axis=="x" and w or h) or 0 end
    return axis=="x" and c:GetSizeX() or c:GetSizeY()
end
function Control:GetSizeY()
    if self.state.sizeY then return self.state.sizeY end
    local tag=self.node and self.node.tag
    if tag=="Label" then local _,h=MeasureText(self.state.text or self.node.attrs.String,fontSize(self),tonumber(self.node.attrs.WrapWidth));return h end
    if tag=="Stack" then
        local growth=self.node.attrs.StackGrowth or "Bottom"
        local pad=tonumber(self.node.attrs.Padding or 0)
        local total,count,best=0,0,0
        for _,child in ipairs(childControls(self)) do
            if not hiddenOf(child) then
                local h=sizeOf(child,"y")
                total=total+h;count=count+1;if h>best then best=h end
            end
        end
        if growth=="Bottom" or growth=="Top" then return total+math.max(0,count-1)*pad end
        return best
    end
    local _,h=nodeSize(self.node)
    return h or 0
end
function Control:GetSizeX()
    if self.state.sizeX then return self.state.sizeX end
    local tag=self.node and self.node.tag
    if tag=="Label" then local w=MeasureText(self.state.text or self.node.attrs.String,fontSize(self),tonumber(self.node.attrs.WrapWidth));return w end
    if tag=="Stack" then
        local growth=self.node.attrs.StackGrowth or "Bottom"
        local pad=tonumber(self.node.attrs.Padding or 0)
        local total,count,best=0,0,0
        for _,child in ipairs(childControls(self)) do
            if not hiddenOf(child) then
                local w=sizeOf(child,"x")
                total=total+w;count=count+1;if w>best then best=w end
            end
        end
        if growth=="Right" or growth=="Left" then return total+math.max(0,count-1)*pad end
        return best
    end
    local w=nodeSize(self.node)
    return w or 0
end
local function scopeFor(nodes)
    local scope={}
    return setmetatable(scope,{__index=function(t,key)
        if key=="Scrap" then return nil end
        local c=newControl(nodes[key],key,t);rawset(t,key,c);return c
    end})
end
Controls=scopeFor(staticNodes)
ContextPtr=newControl(nil,"ContextPtr",nil)
function ContextPtr:GetID() return "CHMDraft" end
function ContextPtr:SetUpdate(cb) self.update=cb end
function ContextPtr:SetShutdown(cb) self.shutdown=cb end
function ContextPtr:ClearUpdate() self.update=nil end
local function buildInstance(name)
    local template=assert(templates[name],name)
    local scope=scopeFor(template.nodes)
    for id in pairs(template.nodes) do local _=scope[id] end
    return scope,template.root.attrs.ID
end
function ContextPtr:BuildInstanceForControl(name,instance,parent)
    local scope,rootId=buildInstance(name)
    for id,c in pairs(scope) do instance[id]=c end
    table.insert(parent.dyn,{template=name,scope=scope,rootId=rootId})
end
InstanceManager={}
function InstanceManager:new(name,rootId,parent)
    local manager={items={}}
    function manager:GetInstance()
        local scope=buildInstance(name)
        local entry={template=name,scope=scope,rootId=rootId,manager=self}
        table.insert(parent.dyn,entry)
        table.insert(self.items,scope)
        return scope
    end
    function manager:ResetInstances()
        for i=#parent.dyn,1,-1 do if parent.dyn[i].manager==self then table.remove(parent.dyn,i) end end
        self.items={}
    end
    return manager
end

---------------------------------------------------------------- game stubs
local function event()
    local v={}
    function v.Add(cb) v.callback=cb end
    return setmetatable(v,{__call=function(_,...) if v.callback then return v.callback(...) end end})
end
local function events() return setmetatable({},{__index=function(t,k) local v=event();t[k]=v;return v end}) end
Events=events();GameEvents=events();LuaEvents=events()
ButtonPopupTypes={BUTTONPOPUP_WONDER_COMPLETED_ACTIVE_PLAYER=37}
Events.SerialEventGameMessagePopupProcessed.CallImmediate=function() end
local sounds={}
Events.AudioPlay2DSound.Add(function(sound) sounds[#sounds+1]=sound end)
Mouse={eLClick=1};Keys={VK_ESCAPE=27,H=72};KeyEvents={KeyDown=1,KeyUp=3};MouseEvents={LButtonDown=1,LButtonUp=2}
UIManager={GetControl=function() return false end,GetShift=function() return false end}
function IconHookup() return true end
function CivIconHookup(id,_,crest) crest.state.crest=id end
function include(name)
    if name=="CHMActions" or name=="CHMPoolSGActions" or name=="CHMWonderCompletion" or name=="CHMTierPanel" then dofile("ui/"..name..".lua") end
    if name:sub(1,4)=="CHM_" then dofile(assert(os.getenv("CHM_UI_TEST_TEXT")).."/"..name..".lua") end
end
function Vector2(x,y) return {x=x,y=y} end
function Vector4(r,g,b,a) return {r,g,b,a} end
function ToHexFromGrid(v) return v end
GameDefines={MAX_MAJOR_CIVS=4,MAX_CIV_PLAYERS=6,MOVE_DENOMINATOR=60}
GameInfoTypes={UNITCLASS_WORKER=4,PROMOTION_CHM_TRAILBLAZER=12}
local words={
    TXT_KEY_CIV_A={"China","中國"},TXT_KEY_CIV_B={"Maya","馬雅"},TXT_KEY_CIV_C={"Shoshone","肖松尼"},TXT_KEY_CIV_D={"Rome","羅馬"},
    TXT_KEY_WARRIOR={"Warrior","勇士"},TXT_KEY_ARCHER={"Archer","弓箭手"},TXT_KEY_SCOUT={"Scout","斥候"},
    TXT_KEY_LIBRARY={"Library","圖書館"},TXT_KEY_WRITING={"Writing","書寫"},
}
Locale={GetCurrentSpokenLanguage=function() return {Type="en_US"} end,
    GetCurrentLanguage=function() return {Type=mode} end,
    ConvertTextKey=function(key) local w=words[key];return w and w[chinese and 2 or 1] or key end,
    LookupLanguage=function(_,key) local w=words[key];return w and w[chinese and 2 or 1] or key end}
local unitTypes={{Description="TXT_KEY_WARRIOR",ID=0,PortraitIndex=0,IconAtlas="UNIT_ATLAS_1"},
                 {Description="TXT_KEY_ARCHER",ID=1,PortraitIndex=1,IconAtlas="UNIT_ATLAS_1"},
                 {Description="TXT_KEY_SCOUT",ID=2,PortraitIndex=2,IconAtlas="UNIT_ATLAS_1"}}
local civs={{ShortDescription="TXT_KEY_CIV_A"},{ShortDescription="TXT_KEY_CIV_B"},{ShortDescription="TXT_KEY_CIV_C"},{ShortDescription="TXT_KEY_CIV_D"}}
local function table0(list) local t={} for i,v in ipairs(list) do t[i-1]=v end return t end
local function rows(list) return setmetatable(table0(list),{__call=function() local i=-1;return function() i=i+1;return list[i+1] end end}) end
GameInfo={GameSpeeds={[2]={ResearchPercent=67,TrainPercent=67}},Units=rows(unitTypes),Civilizations=rows(civs),
    Buildings=rows({{Description="TXT_KEY_LIBRARY",ID=0}}),Technologies=rows({{Description="TXT_KEY_WRITING",ID=0}}),
    Beliefs=rows({}),GoodyHuts=rows({}),Builds=rows({}),Terrains=rows({})}
local tile={GetX=function() return 10 end,GetY=function() return 11 end,GetPlotIndex=function() return 13 end}
local city={GetID=function() return 47 end,GetName=function() return chinese and "北京" or "Beijing" end,
    GetProductionBuilding=function() return -1 end,GetX=function() return 6 end,GetY=function() return 11 end}
local units={}
for i,u in ipairs({{0,10,11},{1,12,9},{2,15,14}}) do
    local id=20+i
    units[i]={GetID=function() return id end,GetUnitType=function() return u[1] end,GetOwner=function() return 0 end,
        GetPlot=function() return {GetX=function() return u[2] end,GetY=function() return u[3] end,GetPlotIndex=function() return id end} end,
        MaxMoves=function() return 120 end,VisibilityRange=function() return 2 end,IsHasPromotion=function() return false end}
end
local function iterate(list) local i=0;return function() i=i+1;return list[i] end end
local function makePlayer(id)
    local p={}
    function p:GetCivilizationType() return id end
    function p:IsAlive() return true end
    function p:IsHuman() return true end
    function p:GetTeam() return id end
    function p:GetNumCities() return 1 end
    function p:GetCapitalCity() return city end
    function p:GetCityByID(_,cid) return cid==47 and city or nil end
    function p:GetUnitByID(uid) for _,u in ipairs(units) do if u:GetID()==uid then return u end end end
    function p:Units() return iterate(units) end
    function p:Cities() return iterate({city}) end
    function p:AddNotification() end
    function p:GetName() return "P"..id end
    return p
end
Players={}
for id=0,5 do Players[id]=makePlayer(id) end
Teams=setmetatable({},{__index=function() return {IsHasMet=function() return true end} end})
Map={GetPlotByIndex=function() return tile end,GetPlot=function() return tile end,PlotXYWithRangeCheck=function() return tile end,
    PlotDistance=function(x1,y1,x2,y2) return math.max(math.abs(x2-x1),math.abs(y2-y1)) end}
-- The archer is selected on the map, so the target list shows it first and marked.
UI={LookAt=function() end,GetMouseOverHex=function() return 10,11 end,GetHeadSelectedUnit=function() return units[2] end}

---------------------------------------------------------------- scenario data
local rounds={0,10,25,40,60,85,110,130}
Game={GetGameSpeedType=function() return 2 end,ChmGetRoundTurns=function() return rounds,{1,2,3,4,5,6,7,8} end}
include(chinese and "CHM_TraditionalChinese" or "CHM_English")
local function help(card) return CHMStrings["TXT_KEY_CHM_"..CHMCardCatalog[card].code.."_HELP_R1"] or "" end
-- One long, one marked for playtesting and one short card of each tier, so the layout sees its extremes.
local function hand(tier)
    local list={}
    for _,card in ipairs(CHMAvailableCards) do if CHMCardCatalog[card].tier==tier then list[#list+1]=card end end
    table.sort(list,function(a,b) local x,y=#help(a),#help(b);if x~=y then return x>y end;return a<b end)
    local long,short=list[1],list[math.floor(#list*0.8)]
    local beta
    for i=math.floor(#list*0.4),#list do if CHMCardCatalog[list[i]].playtest and list[i]~=short then beta=list[i];break end end
    return {long,beta or list[2],short}
end
local tier=tonumber(scenario:match("%-(%d)$") or 2)
local round=({1,4,6})[tier+1]
local slots=hand(tier)
local current={round=round,tier=tier,turn=rounds[round],locked=0,revision=1,canReroll=true,
    slots={{card=slots[1],prize=0},{card=slots[2],prize=0,rerolled=scenario:find("reroll")~=nil},{card=slots[3],prize=0}}}
local labels={"Alan","Bea","Chen","Dara"}
local history={}
local function pick(player,r,card) history[#history+1]={player=player,round=r,tier=CHMCardCatalog[card].tier,turn=rounds[r],card=card,action="pick",prize=0} end
local owned={4,21,3,26,88}
for i,card in ipairs(owned) do pick(0,i,card) end
for i,card in ipairs({11,36,90,7,53,81}) do pick(1,i,card) end
for i,card in ipairs({12,40,60}) do pick(2,i,card) end
if scenario:find("odds") then
    history={}
    pick(0,1,1)
    pick(0,2,31)
    current.turn=rounds[2]+1
end
local open=scenario:find("draft") or scenario:find("reading")
Game={IsGameMultiPlayer=function() return false end,GetGameSpeedType=function() return 2 end,GetActivePlayer=function() return 0 end,
    GetGameTurn=function() return current.turn end,GetElapsedGameTurns=function() return current.turn end,
    ChmGetDraft=function() return open and current or nil end,
    ChmGetHistory=function() return history end,
    ChmGetIronCurtain=function() return {marked={},shielded={}} end,
    ChmGetPlayerLabel=function(i) return labels[i+1] or ("P"..i) end,
    ChmGetDetail=function(_,card,field)
        if card==3 and field==2 then return 1250 end
        if card==88 and field==2 then return 1 end
        if card==88 and field==4 then return units[2]:GetID() end
        return -1
    end,
    ChmGetRoundTurns=function() return rounds,{1,2,3,4,5,6,7,8} end,
    ChmGetBuildID=function() return "preview" end,
    ChmGetInfantry=function() return nil end,
    ChmGetWonderRaces=function() return {} end,
    ChmGetPendingGrants=function() return scenario=="owned" and {{type=1,count=2}} or {} end,
    ChmGetPreview=function() return nil end,
    ChmCanAct=function() return true end,
    ChmCanUse=function() return true end,
    ChmGetRemaining=function(_,card) return (card==4 or card==88) and 1 or 0 end,
    ChmGetUseRevision=function() return 0 end,
    ChmSubmitUse=function() return true end,ChmSubmitReroll=function() return true end,ChmSubmitPick=function() return true end,
    ChmIsDeveloper=function() return scenario=="developer" or scenario=="categories" end,ChmGetDevGrants=function() return {} end,ChmDevGrant=function() return true end}

---------------------------------------------------------------- run the scenario
dofile("ui/CHMDraft.lua")
Events.LoadScreenClose()
if scenario:find("^wonder%-") then
    local title,quote,help,splash,index,atlas,columns,close,w,h=dofile(assert(os.getenv("CHM_PREVIEW_WONDER")))
    words.TXT_KEY_CLOSE={close,close}
    GameInfo.Buildings[1]={Type="BUILDING_"..scenario:sub(8),Description=title,Quote=quote,Help=help,
                           WonderSplashImage=splash,PortraitIndex=index,IconAtlas=atlas}
    Controls.WonderArt:SetSizeVal(w,h)
    function IconHookup(i,size,name,control)
        control:SetTexture(name)
        control:SetTextureOffsetVal(i%columns*size,math.floor(i/columns)*size)
    end
    Events.SerialEventGameMessagePopup({Type=ButtonPopupTypes.BUTTONPOPUP_WONDER_COMPLETED_ACTIVE_PLAYER,Data1=1})
    ContextPtr.update(0)
    assert(not Controls.WonderCurtain:IsHidden() and Controls.WonderArt.state.texture==splash)
    assert(Controls.WonderSkipLabel:GetText()==close)
    assert(Controls.WonderQuote:GetSizeY()<=96,"Wonder quote overflow: "..scenario)
end
if scenario:find("draft") and ContextPtr.update then ContextPtr.update(0);ContextPtr.update(3) end
if scenario:find("reading") and ContextPtr.update then ContextPtr.update(0);ContextPtr.update(0.6) end
if Game.ChmIsDeveloper() then
    Controls.DevTab.click()
    if scenario=="categories" then Controls.DevCategory.click() end
end
if scenario:find("odds") then Controls.OddsTab.click() end
if scenario=="odds-overall" then Controls.OddsOverall.click() end
if scenario=="owned" then Controls.OwnedTab.click() end
if scenario=="ledger" then Controls.LedgerTab.click() end
if scenario=="targets" then Controls.OwnedTab.click();for _,entry in ipairs(Controls.Rows.dyn) do
    if entry.scope.Body and entry.scope.Body:GetText():find(CHMStrings.TXT_KEY_CHM_S04_NAME,1,true) then entry.scope.Row.click();break end end end
if scenario=="map" then Controls.OwnedTab.click();for _,entry in ipairs(Controls.Rows.dyn) do
    if entry.scope.Body and entry.scope.Body:GetText():find(CHMStrings.TXT_KEY_CHM_P28_NAME,1,true) then entry.scope.Row.click();break end end
    for _,entry in ipairs(Controls.Rows.dyn) do
        if entry.scope.TargetRow then entry.scope.TargetRow.click();break end
    end
    assert(not Controls.MapMode:IsHidden())
end

---------------------------------------------------------------- dump
local function encode(v,out)
    local t=type(v)
    if t=="string" then out[#out+1]='"'..v:gsub('[%c"\\]',function(c) return string.format("\\u%04x",c:byte()) end)..'"'
    elseif t=="number" then out[#out+1]=tostring(v)
    elseif t=="boolean" then out[#out+1]=tostring(v)
    elseif t=="table" then
        if #v>0 or next(v)==nil then
            out[#out+1]="["
            for i,x in ipairs(v) do if i>1 then out[#out+1]="," end;encode(x,out) end
            out[#out+1]="]"
        else
            out[#out+1]="{";local first=true
            for k,x in pairs(v) do
                if not first then out[#out+1]="," end;first=false
                encode(tostring(k),out);out[#out+1]=":";encode(x,out)
            end
            out[#out+1]="}"
        end
    else out[#out+1]="null" end
end
local dumpScope
local function dumpControl(c)
    local s={}
    for k,v in pairs(c.state) do s[k]=v end
    if #c.dyn>0 then
        s.children={}
        for _,entry in ipairs(c.dyn) do s.children[#s.children+1]={template=entry.template,controls=dumpScope(entry.scope)} end
    end
    return s
end
function dumpScope(scope)
    local out={}
    for id,c in pairs(scope) do if type(c)=="table" and c.state then out[id]=dumpControl(c) end end
    return out
end
local parts={}
encode({scenario=scenario,language=mode,sounds=sounds,controls=dumpScope(Controls)},parts)
local f=assert(io.open(assert(os.getenv("CHM_PREVIEW_OUT")),"wb"))
f:write(table.concat(parts))
f:close()
