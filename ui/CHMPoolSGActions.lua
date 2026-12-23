-- The core validates and applies each activation through the normal multiplayer command.
local tw=string.upper(Locale.GetCurrentLanguage().Type)=="ZH_HANT_HK"
local function L(en,zh) return tw and zh or en end
CHMPoolSGActions={}
local A=CHMPoolSGActions
local prompts={
 [559]={L("Move a mountain","移山"),L("Choose a Mountain and an adjacent flat tile in your territory. Both must be clear of features, resources, units, improvements, routes and cities.","選擇境內的山脈與相鄰平地。兩格都不能有地貌、資源、單位、改良設施、道路、鐵路或城市。")},
 [747]={L("Patronize","贊助偉人"),L("Choose a city, Great Person and currency. The price covers only the missing points. One purchase per era.","選擇城市、偉人與付款方式。只需補足尚缺的點數，每個時代限購 1 次。")},
 [748]={L("Choose a Great Person","選擇偉人"),L("Choose a Great Person for this Long Count date. The second choice must be a different type.","選擇本次長紀曆週期的偉人。第二次須選擇不同類型。")},
 [752]={L("Combine units","合併部隊"),L("Military Science unlocks Corps. Replaceable Parts unlocks Armies. Merge adjacent units of the same type on the veteran’s tile. Keep the higher XP and average their HP (round up). Each promotion and XP gain bonus counts once.","軍事科學解鎖軍團，可替換部件解鎖集團軍。將相鄰的同類單位合併至經驗值較高者所在的地塊。保留較高的經驗值，生命值取平均（向上取整）。合併雙方的晉升與經驗值獲取加成，相同者不疊加。")},
 [482]={L("Withdraw unit","撤回部隊"),L("Choose a land military unit at 30 HP or less to pay for its withdrawal to the nearest friendly city.","點選生命值不高於 30 的己方陸軍，支付金幣撤至最近的己方城市。")},
 [486]={L("Mark a tile","標記地格"),L("Choose up to three owned land tiles outside city centers. At a new era, your first new mark replaces the previous list.","最多可標記 3 格市民能工作的己方陸地，市中心除外。進入新時代後，新標記會取代上一輪的名單。")},
 [498]={L("Move the Palace","遷都"),L("Choose the city that will receive the Palace and its yields. Your original capital still counts for Domination Victory.","點選新的宮殿所在城市。征服勝利仍按原始首都判定。")},
 [532]={L("Levy a corvée","徵發徭役"),L("Optional: choose a city with at least 4 Population. It gives up 1 Population and gains Production for each Population it had.","可選：點選人口至少 4 的城市。該城減少 1 人口，並按原有人口獲得生產力。")},
 [506]={L("Buy a fourth-ring tile","購買第四環地格"),L("Choose an unowned tile four hexes from a city and adjoining that city’s territory. The usual Gold price applies.","點選距己方城市 4 格、與該城領土相鄰的無主地格，支付正常購地價。")},
 [510]={L("Choose a Great Person","指定偉人"),L("Choose the type of Great Person points the capital generates. You may switch in a new era.","選擇首都累積的偉人點數種類。進入新時代可改選。")},
 [515]={L("Swap construction progress","交換工程進度"),L("Choose the pair of cities whose ordinary buildings will exchange invested Production. Excess remains at its original city.","點選兩座皆在建造一般建築的城市組合。兩城交換已投入的生產力，超出的部分留在原城。")},
}
function A.Has(card) return prompts[card]~=nil end
function A.Label(card) return prompts[card] and prompts[card][1] end
function A.Hint(card) return prompts[card] and prompts[card][2] end
function A.MountainHint(source,available)
 if source then
  return L("Choose an outlined flat tile beside the selected Mountain to spend 1 use. Esc to choose another Mountain.","點選所選山脈旁有外框的平地，消耗 1 次機會。按 Esc 可重選山脈。")
 end
 if not available then return L("No Mountain in your territory has a valid destination.","境內沒有可移至相鄰平地的山脈。") end
 return L("Choose an outlined Mountain in your territory to see where it can move.","點選境內有外框的山脈，查看可移往的地塊。")
end
-- Preview the same two plot indices the core will receive on the second click.
function A.MountainDestinations(tile)
 local found,x,y,source={},tile:GetX(),tile:GetY(),tile:GetPlotIndex()
 for d=0,5 do
  local dest=Map.PlotDirection(x,y,d)
  local index=dest and dest:GetPlotIndex()
  if index and Game.ChmCanUse(559,source,index) then found[index]=true end
 end
 return found
end
function A.Draw(card,actor,addTarget,use,mapPick)
 local p=Players[actor]; local count=0
 local function row(t,o,label,detail)
  if Game.ChmCanUse(card,t,o) then
   count=count+1
   addTarget(A.Label(card),label,function() use(card,t,o,label) end,A.Hint(card),detail)
  end
 end
 if card==747 then
  for c in p:Cities() do
   for spec in GameInfo.Specialists() do
    if spec.GreatPeopleUnitClass then
     for payment=0,1 do
      local id,option=c:GetID(),2*spec.ID+payment
      local price=Game.ChmGetPreview(card,id,option)
      if price then
       local unit=GameInfo.Units[price.unit]
       local cost=price.faith and ("[ICON_PEACE] "..price.faith) or ("[ICON_GOLD] "..price.gold)
       local label=c:GetName().." · "..Locale.ConvertTextKey(unit.Description)
       local function buy() use(card,id,option,label.."  "..cost) end
       local ready=Game.ChmCanUse(card,id,option)
       count=count+1
       addTarget(A.Label(card),label,ready and buy or nil,A.Hint(card),
         {icon=unit,compare=cost,help=not ready and L("Insufficient funds","餘額不足") or nil})
      end
     end
    end
   end
  end
 elseif card==748 then
  for unit in GameInfo.Units{Special="SPECIALUNIT_PEOPLE"} do
   row(unit.ID,0,Locale.ConvertTextKey(unit.Description),{icon=unit})
  end
 elseif card==752 then
  local function describe(u)
   return Locale.ConvertTextKey(u:GetNameKey()).." ("..u:GetX()..", "..u:GetY()..") · "..u:GetExperience().." XP · "..u:GetCurrHitPoints().." HP"
  end
  for u in p:Units() do
   if u:IsCombatUnit() then
    for d=0,5 do
     local plot=Map.PlotDirection(u:GetX(),u:GetY(),d)
     if plot then
      for i=0,plot:GetNumUnits()-1 do
       local v=plot:GetUnit(i)
       if v:GetOwner()==actor and u:GetID()<v:GetID() and Game.ChmCanUse(card,u:GetID(),v:GetID()) then
        local keep,other=u,v
        if u:GetExperience()<v:GetExperience() then keep,other=v,u end
        local rank=GameInfoTypes.PROMOTION_CHM_CORPS
        local third=keep:IsHasPromotion(rank) or other:IsHasPromotion(rank)
        row(keep:GetID(),other:GetID(),describe(keep),{icon=GameInfo.Units[keep:GetUnitType()],unit=keep,
         compare=third and L("Army +60% base","集團軍 基礎 +60%") or L("Corps +35% base","軍團 基礎 +35%"),
         help=L("Absorb ","併入 ")..describe(other)})
       end
      end
     end
    end
   end
  end
 elseif card==482 then
  for u in p:Units() do
   local name=Locale.ConvertTextKey(u:GetNameKey()).." ("..tostring(u:GetCurrHitPoints()).." HP)"
   row(u:GetID(),0,name,{icon=GameInfo.Units[u:GetUnitType()],unit=u})
  end
 elseif card==486 or card==506 or card==559 then
  if (card==559 or p:GetNumCities()>0) and Game.ChmGetRemaining(actor,card)>0 then
   addTarget(A.Label(card),L("Select on map","在地圖上點選"),function() mapPick(card) end,A.Hint(card));count=count+1
  end
  if card==486 then row(-1,1,L("Clear the previous era’s marks","清除上一時代的標記")) end
  if card==506 then
   local offers={}
   for c in p:Cities() do
    local x,y=c:GetX(),c:GetY()
    for dx=-4,4 do for dy=-4,4 do
     local plot=Map.PlotXYWithRangeCheck(x,y,dx,dy,4)
     if plot and Map.PlotDistance(x,y,plot:GetX(),plot:GetY())==4 and c:CanBuyPlotAt(plot:GetX(),plot:GetY(),false) then
      local index=plot:GetPlotIndex()
      local price=c:GetBuyPlotCost(plot:GetX(),plot:GetY())
      local old=offers[index]
      if not old or price<old.price or (price==old.price and c:GetID()<old.city:GetID()) then
       offers[index]={price=price,city=c,x=plot:GetX(),y=plot:GetY()}
      end
     end
    end end
   end
   local keys={}
   for index in pairs(offers) do keys[#keys+1]=index end
   table.sort(keys)
   for _,index in ipairs(keys) do
    local item=offers[index]
    row(index,0,item.city:GetName().." ("..item.x..", "..item.y..")",{compare="[ICON_GOLD] "..item.price})
   end
  end
 elseif card==498 then
  for c in p:Cities() do row(c:GetID(),0,c:GetName()) end
 elseif card==532 then
  for c in p:Cities() do row(c:GetID(),0,c:GetName(),{compare="[ICON_CITIZEN] "..c:GetPopulation()}) end
 elseif card==510 then
  for i,label in ipairs({L("Great Scientist","大科學家"),L("Great Engineer","大工程師"),L("Great Merchant","大商業家")}) do row(-1,i,label) end
 elseif card==515 then
  local cities={}
  for c in p:Cities() do if c:GetProductionBuilding()>=0 then cities[#cities+1]=c end end
  for i=1,#cities-1 do for j=i+1,#cities do
   local a,b=cities[i],cities[j]
   row(a:GetID(),b:GetID(),a:GetName().." ↔ "..b:GetName(),{compare=tostring(a:GetProduction()).." ↔ "..tostring(b:GetProduction())})
  end end
 end
 return count>0
end
