-- Action labels, immediate instructions and reasons to return later.
local traditional=string.upper(Locale.GetCurrentLanguage().Type)=="ZH_HANT_HK"
local function L(en,zh) return traditional and zh or en end
local actions={
 [322]={L("Establish camp","建立營地"),L("Choose explored, unowned land clear of units, resources and improvements.","點選已探索、沒有部隊、資源及改良設施的無主陸地。")},
 [165]={L("Pick a pantheon belief","選擇萬神殿信條"),L("Choose an available second pantheon belief.","點選仍可選擇的第二條萬神殿信條。"),L("Choose your first pantheon belief through the normal religion screen first.","請先在原版宗教介面選定第一條萬神殿信條。")},
 [4]={L("Equip boots","裝備戰靴"),L("Click a land military unit to give it +1 Movement and +1 Sight immediately.","點選一支陸上軍事單位，立刻獲得 +1 移動力與 +1 視野。"),L("Train a land military unit to wear the boots. Settlers and Workers cannot wear them.","訓練一支陸上軍事單位就能裝備戰靴。開拓者和工人無法穿戴。")},
 [268]={L("Hire army","徵召部隊"),L("Choose an allied city-state. The listed Gold price covers its entire army.","點選同盟城邦，支付所列金額徵召其軍隊。")},
 [477]={L("Challenge rival","指定決鬥對手"),L("Choose a major civilization you are at war with.","選擇目前與你交戰的文明。")},
 [664]={L("Mark unit","標記部隊"),L("Mark up to three units, then activate the Iron Curtain.","依序點選最多三支部隊，再點「啟動鐵幕」。")},
 [670]={L("Remove augment","移除符文"),L("Choose the civilization and the public augment to remove.","點選目標文明名下要移除的已公開符文。")},
 [5]={L("Claim tile","取得地塊"),L("Choose unowned land touching your border within 3 tiles of your capital. Click it on the map to claim it.","選擇與國境相鄰、距首都 3 格內的無主陸地，點一下即取得地塊。"),L("Look for unowned land beside your border and within 3 tiles of your capital.","尋找與國境相鄰且距首都 3 格內的無主陸地。")},
 [10]={L("Survey terrain","勘察地形"),L("Choose a land unit. Only this unit earns Gold for revealing new tiles.","選擇一支己方陸上單位。只有該單位揭開新地塊時才能獲得金幣。"),L("You need a land unit to survey from. A Settler or Worker can also do it.","需要一支陸上單位才能勘察。開拓者或工人也可以。")},
 [15]={L("Train unit","訓練部隊"),L("Click the unit that gets the full XP. Your nearest other military unit within 2 tiles gets half automatically.","點選要獲得全額經驗值的軍事單位。兩格內最近的另一支己方軍事單位會自動獲得一半。"),L("Train or acquire a military unit to receive the XP. A second unit is optional.","需要一支軍事單位領取經驗值。附近沒有第二支部隊也能訓練。")},
 [20]={L("Gain Influence","建立交情"),L("Choose a city-state you have met to gain 35 Influence.","點選已相遇的城邦，增加 35 影響力。"),L("Meet a city-state first.","先與一個城邦相遇。")},
 [26]={L("Heal city","整備城市"),L("Heal a city for 75 HP. It gains +1 Food, Culture and Production each turn.","點選一座城市，回復 75 點生命值，每回合 +1 糧食、文化與產能。"),L("A city at full health can still receive the yields.","滿血的城市也可獲得產出。")},
 [27]={L("Mobilize city","城市動員"),L("For 8 turns this city can produce only military units, with +30% Production toward them.","選定城市在 8 回合內只能生產軍事單位，生產它們時產能 +30%。"),L("Found a city to mobilize.","先建立一座可動員的城市。")},
 [28]={L("Teach third strike","傳授第三擊"),L("Click a land military unit to empower every third attack it makes against military units.","點選一支陸上軍事單位。它對軍事單位的每第三次攻擊會獲得戰力加成。"),L("Choose a land military unit that has not learned this ability.","需要一支尚未學過第三擊的陸上軍事單位。")},
 [29]={L("Place beacon","設立烽火臺"),L("Click an unowned tile with no improvement. Gain sight within 3 tiles until the beacon is pillaged or another civilization or city-state claims its tile.","點選沒有改良設施的無主地塊。獲得周圍 3 格視野，直到烽火臺被掠奪或其他文明或城邦取得該格。"),L("Find a tile outside all borders with no improvement.","尋找位於所有國境外、沒有改良設施的地塊。")},
 [34]={L("Designate city","指定建設城"),L("Choose a city for +3 Production per turn and +30% Production toward ordinary buildings. It gives up World Wonders.","指定城市每回合 +3 產能，建造普通建築時 +30% 產能。該城無法建造世界奇觀。"),L("Choose a city with no World Wonder in its queue.","選擇生產佇列中沒有世界奇觀的城市。")},
 [40]={L("Retrain archer","改訓弓兵"),L("Click an archery unit on land to convert it to the strongest eligible infantry you can train. It keeps its XP.","點選陸地上的弓兵系單位，改訓為目前可生產的最強免戰略資源步兵，保留經驗值。"),L("You need an archery unit on land and a city able to train resource-free infantry.","需要一支位於陸地的弓兵系單位，以及一座能生產免戰略資源步兵的城市。")},
 [43]={L("Assign crew","派駐工班"),L("Click the city that gets the Production. The first assignment starts immediately. Later moves take effect at the start of your next turn.","點選要獲得產能的城市。首次派駐立即生效，改派則於下個己方回合開始時生效。"),L("The crew is already assigned here. Another city can receive it next turn.","工班已派駐此城。擁有其他城市後即可安排改派。")},
 [47]={L("Mark technology","標記科技"),L("Mark a researchable technology. Then finish an ordinary building or military unit to gain research progress toward it.","標記目前可研究的科技，再完成一座普通建築或一支軍事單位，即可推進該科技。"),L("Choose an unmarked, researchable technology. A spent charge returns when you enter a new era.","選擇尚可標記且目前能研究的科技。次數用完後，進入新時代可再獲一次。")},
 [172]={L("Gain Influence","拉攏城邦"),L("Click a city-state you have met to gain 40 Influence with it.","點選已相遇的城邦，立即提高 40 點影響力。"),L("Meet a city-state to spend your Influence.","與一個城邦相遇後，即可提高影響力。")},
 [50]={L("Gain Influence","拉攏城邦"),L("Click a city-state you have met to grant the one-time Influence bonus.","點選已相遇的城邦，立即提高與該城邦的影響力。"),L("Meet a city-state to grant your one-time Influence bonus.","與一個城邦相遇後，即可提高影響力。")},
 [68]={L("Copy unit","複製部隊"),L("Click a non-nuclear land military unit to deploy a copy near your capital with 0 XP. Each class may be copied once.","點選非核陸上軍事單位，在首都附近部署一支零經驗的複製部隊。每種單位類別限一次。"),L("You need an unused unit class, its required strategic resources and space near your capital.","需要尚未複製過的單位類別、足夠的戰略資源，以及首都附近的部署空間。")},
 [71]={L("Rush wonder","趕造奇觀"),L("Pay the listed Gold to fill a World Wonder’s production bar. Keep building it to finish at the start of your next turn.","點選世界奇觀，支付所列金幣補滿生產力。若繼續建造，奇觀將在下回合開始時完工。"),L("Start a World Wonder in a city. You may rush one per era when you have enough Gold.","先在城市中開工建造世界奇觀。金幣足夠時，每個時代可趕造一次。")},
 [75]={L("Transfer unit","調動部隊"),L("Click the row showing the unit and its destination city.","點選列有部隊及目的城市的那一行，即可調動。"),L("You need two cities, a land military unit in one, and a legal unblocked destination in the other.","需要兩座城市；一座有陸上軍事單位駐紮，另一座可讓該單位進駐。")},
 [77]={L("Link cities","締結姊妹市"),L("Click the first city to reserve it, then click a different city to complete the link.","先點選第一座城市，再點選另一座城市，完成姊妹市連結。"),L("You need two different cities. You may reserve the first while waiting for the second.","需要兩座不同的城市。只有一城時也能先指定第一座。")},
 [78]={L("Learn technology","取得科技"),L("Choose a technology known by a civilization you have met. Learn it immediately and receive its full research cost in Gold.","選擇已相遇文明擁有的科技，立即學會，並獲得相當於完整研究成本的金幣。"),L("Meet a civilization that knows a technology you do not.","先遇見擁有你尚未掌握之科技的文明。")},
 [80]={L("Gain Influence","爭取城邦支持"),L("Click a known city-state that has not yet received this bonus.","點選已相遇且尚未領取此加成的城邦，提高影響力。"),L("Meet another city-state that has not already received this grant.","與另一個尚未獲得此援助的城邦相遇。")},
 [82]={L("Copy building","複製建築"),L("Choose an ordinary building in your capital. Your 3 longest-held other eligible cities each receive a maintenance-free copy immediately.","選擇首都擁有的普通建築。最早取得的至多 3 座其他符合條件的城市立即各獲得一座免維護費的副本。"),L("Another city must be able to build it and must not already have it.","其他城市須能建造該首都建築，且尚未擁有。")},
 [88]={L("Select units","選擇部隊"),L("Select up to five land units, civilians included, then mark explored land. Click a selected unit to remove it.","選擇最多 5 支陸上單位（含平民單位），再標記已探索的陸地。再按一次已選部隊即可取消。"),L("Choose an explored land tile.","選擇一格已探索的陸地。")},
}

local steps={
 activateShield={L("Activate Iron Curtain","啟動鐵幕"),L("Protect the marked units.","保護已標記部隊。")},
 firstCity={L("Mark first city","指定第一城"),L("Choose the first city of the pair. You can add the second city later.","選擇第一座姊妹市。第二座可稍後指定。")},
 secondCity={L("Link second city","連結第二城"),L("Choose another city to complete the pair and activate building copies.","點選另一座城市，完成連結並啟用建築複製。")},
 reassign={L("Reassign next turn","預約改派"),L("Choose the city that should receive this effect at the start of your next turn.","選擇下個己方回合開始時要接手此效果的城市。")}
}
steps.keep={L("Keep assignment","維持原派駐"),L("Cancel the queued move and keep the current city.","取消預約改派，由目前的城市繼續接手。")}

CHMActions={}
-- Actions on one of your own units. The unit can also be clicked on the map.
CHMActions.UnitPick={[4]=true,[10]=true,[15]=true,[28]=true,[40]=true,[68]=true,[75]=true,[482]=true,[664]=true}
local function entry(card,step) return steps[step] or actions[card] end
function CHMActions.Label(card,step)
    if CHMPoolSGActions and CHMPoolSGActions.Has(card) then return CHMPoolSGActions.Label(card) end
    local item=entry(card,step)
    return item and item[1] or ""
end
function CHMActions.Hint(card,step)
    if CHMPoolSGActions and CHMPoolSGActions.Has(card) then return CHMPoolSGActions.Hint(card) end
    local item=entry(card,step)
    return item and item[2] or ""
end
function CHMActions.Empty(card)
    if CHMPoolSGActions and CHMPoolSGActions.Has(card) then return CHMPoolSGActions.Hint(card) end
    return actions[card] and actions[card][3] or ""
end
function CHMActions.Completed(card,targetLabel,step)
    local text=card==71 and L("Wonder production filled","已補滿奇觀生產力") or L("Completed · ","已完成 · ")..CHMActions.Label(card,step)
    return text..(targetLabel and targetLabel~="" and " · "..targetLabel or "")
end
function CHMActions.InvalidTile() return L("That tile cannot be chosen.","此地塊無法選取。") end
function CHMActions.InvalidDrop()
    return L("Invalid location. Each selected unit needs a land tile it can enter within 2 tiles of the mark. Mountains, water, cities and unexplored tiles do not count. Choose another destination.",
        "無效地點。標記 2 格內須有足以容納每支所選單位、且其可進入的陸地，山脈、水域、城市及未探索地塊不計。請重新選擇目的地。")
end
function CHMActions.InvalidUnit() return L("No unit on that tile can be chosen.","該地塊沒有可選的部隊。") end
function CHMActions.UnitMapRow() return L("Select a unit on the map","在地圖上點選部隊") end
function CHMActions.CurrentStep(card,actor)
    if card==77 then return (Game.ChmGetDetail(actor,77,0)<0 or Game.ChmGetDetail(actor,77,1)>=0) and "firstCity" or "secondCity" end
    if card==43 and Game.ChmGetDetail(actor,card,0)>=0 then return "reassign" end
end
function CHMActions.MapHint(card)
    if card==75 then return L("Units that can transfer are outlined. Click one, then choose its destination city.","可調動的部隊已加上外框。點選部隊後，再選擇目的城市。") end
    if CHMActions.UnitPick[card] then return L("Units you can choose are outlined. ","可選的部隊已加上外框。")..CHMActions.Hint(card) end
    if CHMPoolSGActions and CHMPoolSGActions.Has(card) then return CHMPoolSGActions.Hint(card) end
    if card==322 then return CHMActions.Hint(card) end
    local text
    if card==5 then text=L("Click unowned land beside your border, within 3 tiles of your capital, to claim it.","點選與國境相鄰且距首都三格內的無主陸地，即可取得。")
    elseif card==29 then text=L("Click an unowned tile with no improvement to place the beacon.","點選沒有改良設施的無主地塊設立烽火臺。")
    else text=L("Click explored land with a land tile for each selected unit within 2 tiles, not counting mountains or cities. They land automatically after two turns.","點選已探索的陸地，其 2 格內須有足以容納每支所選單位的陸地，山脈與城市不計。預告兩回合後，單位會自動傳送抵達。") end
    return text
end
function CHMActions.Step(card,t,o)
    if card==664 and o==1 then return "activateShield" end
end
