# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""Scripted clicks on the staged stock/EUI World Congress confirmation."""
from pathlib import Path

from join_ui import league_input
from peer import Peer


class LeagueClient(Peer):
    def _launch(self, args, settings):
        league_input(Path(args[args.index("--game-dir") + 1]), self.run)
        ui = (self.run / "LeagueOverview.lua").read_text(encoding="utf-8-sig")

        def function(name):
            start = ui.index("function " + name + "(")
            return ui[start:ui.index("\nend", start) + 4]

        callbacks = "\n".join(map(function, ("CommitConfirm", "OnConfirmYes",
                                             "ProposalController:CommitProposals", "VoteController:CommitVotes")))
        with (self.run / "peer.lua").open("a", encoding="utf8") as script:
            script.write("""
do
local old = DuelRequest
local Network = {}
local kChoiceNone = -1
local ProposalController, VoteController = {}, {}
local g_ConfirmAction, CommitConfirm, OnConfirmYes, warning
local function OnClose() end
local Controls = {
    ConfirmText={LocalizeAndSetText=function(_, key) warning=key end},
    ChooseConfirm={SetHide=function() end}
}
""" + callbacks + """
function DuelRequest(text, state)
    local action, person = text:match("^duel view congress (%a+) ?(%d*)$")
    if not action then return old(text, state) end
    local seat, league = Game.GetActivePlayer(), Game.GetActiveLeague()
    if not league then return "[]" end
    if league:CanPropose(seat) then
        local item
        if action ~= "repeal" then
            for _, proposal in ipairs(league:GetInactiveResolutions()) do
                local row = GameInfo.Resolutions[proposal.Type]
                if action == "choose" or row.Type == "RESOLUTION_STANDING_ARMY_TAX" then
                    local decision = GameInfo.ResolutionDecisions[row.ProposerDecision].ID
                    local choices = league:GetChoicesForDecision(decision, seat)
                    if #choices == 0 then choices[1] = -1 end
                    for _, choice in ipairs(choices) do
                        if league:CanProposeEnact(row.ID, seat, choice) then
                            item = {Direction="Enact", Type=row.ID, ChoiceId=choice}
                            break
                        end
                    end
                    if item then break end
                end
            end
        end
        if not item then
            for _, row in ipairs(league:GetActiveResolutions()) do
                if league:CanProposeRepeal(row.ID, seat) then
                    item = {Direction="Repeal", Id=row.ID}
                    break
                end
            end
        end
        ProposalController.LeagueId, ProposalController.ActivePlayerId = league:GetID(), seat
        ProposalController.PendingProposals = {{SelectedProposal=assert(item)}}
        ProposalController:CommitProposals()
    elseif league:IsInSession() and league:CanVote(seat) then
        local votes = league:GetRemainingVotesForMember(seat)
        local entries = {}
        if action == "split" or action == "partial" or action == "duplicate" then
            local agenda = league:GetEnactProposals()
            assert(votes >= 2)
            entries[1] = {Direction="Enact", ResolutionId=agenda[1].ID, Votes=1, Choice=1}
            votes = votes - 1
            if action ~= "partial" then
                local other = action == "duplicate" and 1 or 2
                entries[2] = {Direction="Enact", ResolutionId=agenda[other].ID, Votes=-votes, Choice=0}
                votes = 0
            end
        elseif action == "elect" then
            entries[1] = {Direction="Enact", ResolutionId=league:GetEnactProposals()[1].ID, Votes=votes, Choice=tonumber(person)}
            votes = 0
        else
            assert(action == "choose" or action == "abstain")
        end
        VoteController.LeagueId, VoteController.ActivePlayerId = league:GetID(), seat
        VoteController.VoteEntries, VoteController.VotesAvailable = entries, votes
        VoteController:CommitVotes()
        assert((votes > 0) == (warning == "TXT_KEY_LEAGUE_OVERVIEW_CONFIRM_MISSING_VOTES"))
    else return "[]" end
    assert(g_ConfirmAction)
    OnConfirmYes()
    assert(not g_ConfirmAction)
    return "[" .. table.concat({Game.ChmProbeOrder(seat)}, ",") .. "]"
end
end
""")
        super()._launch(args, settings)
