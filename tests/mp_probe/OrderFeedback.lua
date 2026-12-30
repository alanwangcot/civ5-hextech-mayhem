-- Copyright (c) 2026 Alan Wang
-- Stock BNW and EUI both load this DiploCorner callback.
local chmNotices = {
    hold = { "Waiting for this game to match the server. Keep Civ V open while it retries.", "正在核對本機與伺服器的遊戲狀態。系統會自動重試，請保持遊戲開啟。" },
    unsupported = { "This action is unavailable in server games.", "伺服器對局暫不支援這項操作。" },
    pending = { "Wait for the previous order to finish, then try again.", "上一個指令仍在處理中，請稍後再試。" },
    paused = { "The match is paused. Type /unpause in chat to continue.", "對局已暫停。在聊天輸入 /unpause 即可繼續。" },
    closed = { "Orders are closed for this turn. Wait for the next turn.", "本回合已無法下達指令，請等下一回合。" },
    opening = { "The turn is not open yet. Try again in a moment.", "回合尚未開始，請稍候再試。" },
    productionPending = { "Your last production choice was not sent. Wait for the previous order, then select it again.", "剛才的生產選擇未送出。請等上一個指令完成，再選一次。" },
    endPending = { "Your turn is still open. Wait for the previous order, then press End Turn again.", "回合尚未結束。請等上一個指令完成，再按一次「結束回合」。" },
    nextUnit = { "This unit already has orders. Click Unit Needs Orders at the lower right to select the next unit.", "所選單位已有指令。請點選右下角的按鈕，切換至下一個待命單位。" },
    automated = { "This unit is automated. Stop its automation before giving it an order.", "這個單位正在自動執行任務。請先停止自動化，再下達指令。" },
    wakeUnit = { "This unit already has orders. Wake it to change them.", "所選單位已有指令。如要更改，請先喚醒該單位。" },
    unavailable = { "Order declined. Choose another action.", "指令未獲接受，請改選其他操作。" },
    name = { "This name cannot be used. Choose another.", "無法使用這個名稱，請另取一個。" },
    shift = { "Shift can only add moves or roads. A military unit must use up its movement first. Release Shift and try again.", "按住 Shift 只能追加移動或修路。軍事單位須先用盡移動力。請放開 Shift 再試一次。" },
    move = { "Cannot move there. Choose another destination.", "無法移動至此。請改選其他目的地。" },
    contested = { "Another player acted first. Choose another order.", "另一位玩家已先行動，請改選其他指令。" },
    turn = { "Your turn is still open. Check for pending actions.", "回合尚未結束。請檢查待處理的操作。" },
    deal = { "This server cannot carry out that deal. Give each resource and treaty once, and sign peace, friendship, research and defensive pacts together.", "伺服器無法處理這份協議。每項資源和條約只能列一次；和平、友好宣言、研究協定與防禦協定須由雙方一同簽署。" },
    computer = { "The computer is playing for this player and makes no deals. You can still declare war.", "這位玩家目前由電腦代打，無法交易，但你仍可宣戰。" },
    save = { "Matches cannot be saved. The server keeps the match, so you can leave and rejoin.", "對局無法存檔。伺服器會保留對局，你可以離開後再重新加入。" },
    openOffer = { "You already have an open offer. Withdraw it before you make another.", "你還有一份提議等待回覆，請先撤回再提出新的。" },
}

-- One click may invoke several native handlers. Repeat only after a pause,
-- without hiding a different outcome such as the server declining a move.
local chmLastNotice = {}
GameEvents.ChmProbeOrderNotice.Add(function(reason, now)
    local last = chmLastNotice[reason]
    if last and now >= last and now - last < 2000 then return end
    chmLastNotice[reason] = now
    local zh = Locale.GetCurrentLanguage().Type:upper() == "ZH_HANT_HK"
    Events.GameplayAlertMessage(chmNotices[reason][zh and 2 or 1])
end)
