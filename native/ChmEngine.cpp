#include "CvGameCoreDLLPCH.h"
#include "ChmEngine.h"
#include "engineering/CHMEngineering.h"
#include "heritage/CHMHeritage.h"
#include "relations/CHMRelations.h"
#include "voyage/CHMVoyage.h"
#include "poolciv/ChmPoolCiv.h"
#include "poolsg/ChmPoolSG.h"
#include "pool/ChmConcept.h"
#include "units/CHMUnits.h"
#include "units/OwnerPromotions.h"
#include "effects/CHMCities.h"
#include "specials/CHMSpecials.h"
#include "terrain/CHMTerrain.h"
#include "prismatic/CHMPrismatic.h"
#include "expansion/ChmSilverGold.h"
#include "atlantis/Atlantis.h"
#include "CvTreasury.h"
#ifdef CHM_MATCH_VIEW
#include "spectator/ChmObserverView.h"
#endif
#include "CvReligionClasses.h"
#include "CvGameCoreUtils.h"
#include "ai/ChmDraftAI.h"
#include "CvInfos.h"
#include "CvVotingClasses.h"
#include "Lua/CvLuaArgsHandle.h"
#include "Lua/CvLuaSupport.h"
#include <sstream>
#include <stdexcept>

#ifndef CHM_BUILD_ID
#define CHM_BUILD_ID "dev"
#endif

namespace
{
    // The sixth integer is a Great Works slot index in BNW. These reserved
    // out-of-range values select our handlers. Other values go to Firaxis.
    enum Command { PickCard = 1171, RerollSlot, UseCard, GrantCard, RevokeCard };
    // Rules 17 suspend cached coastal building effects when a port closes.
    const int rulesVersion = 18;

    bool isMajor(int player) { return player >= 0 && player < MAX_MAJOR_CIVS; }

    bool isHighlands()
    {
        // Each peer resolves its own map path. Only the script filename is shared.
        const std::string& path = CvPreGame::mapScriptName();
        const size_t slash = path.find_last_of("/\\");
        const char* name = path.c_str() + (slash == std::string::npos ? 0 : slash + 1);
        return !_stricmp(name, "Highlands.lua") || !_stricmp(name, "Highlands_zhanluepingheng.lua");
    }

    // Marks each event whose card that seat lost later. A card can be removed and granted again in
    // developer packages, so the lists show only the acquisition that the seat still holds.
    std::vector<bool> lostLater(const std::vector<chm::Event>& events)
    {
        std::vector<bool> lost(events.size(), false);
        std::set<std::pair<int,int> > gone;
        for (size_t i = events.size(); i > 0; --i)
        {
            const chm::Event& e = events[i-1];
            const std::pair<int,int> key(e.player, e.card);
            if (e.action == chm::Lost) gone.insert(key);
            else lost[i-1] = gone.count(key) != 0;
        }
        return lost;
    }

    void dirtyUI()
    {
        GC.GetEngineUserInterface()->setDirty(GameData_DIRTY_BIT, true);
    }

    void announceActivation(int player, int card, int plot = -1)
    {
        if(ICvEngineScriptSystem1* scripts=gDLL->GetScriptSystem()) {
            CvLuaArgsHandle args;
            args->Push(player);
            args->Push(card);
            args->Push(plot);
            bool handled=false;
            LuaSupport::CallHook(scripts,"ChmAugmentActivated",args.get(),handled);
        }
    }

    void logEvent(const std::string& message)
    {
        gDLL->netMessageDebugLog("CHM " + message);
    }

    ChmEngine& engine() { return GC.getGame().GetChmEngine(); }

    bool turnAllowsCommand(int seat)
    {
        if (!isMajor(seat)) return false;
        const CvPlayer& player=GET_PLAYER((PlayerTypes)seat);
        return player.isAlive() && !ChmConcept::Window(seat,266) && player.isTurnActive() && !player.isEndTurn();
    }

    bool localCanAct()
    {
        CvGame& game=GC.getGame();
        return game.isFinalInitialized() && turnAllowsCommand(game.getActivePlayer()) &&
            (!game.isNetworkMultiPlayer() || !gDLL->HasSentTurnComplete());
    }

    bool sendCommand(int command, int a, int b, int c, int d)
    {
        CvGame& game = GC.getGame();
        const PlayerTypes player = game.getActivePlayer();
        if (!localCanAct())
            return false;
        gDLL->sendMoveGreatWorks(player, a, b, c, d, 0, command);
        return true;
    }

    // Every player is told of each test grant and removal.
    void announceTest(int tester, int seat, int card, int round, bool removed)
    {
        if(ICvEngineScriptSystem1* scripts=gDLL->GetScriptSystem()) {
            CvLuaArgsHandle args;
            args->Push(tester);
            args->Push(seat);
            args->Push(card);
            args->Push(round);
            args->Push(removed);
            bool handled=false;
            LuaSupport::CallHook(scripts,"ChmTestChange",args.get(),handled);
        }
    }

    // Developer packages send test changes to any major seat's augments once the game has started,
    // including during other turns and after the sender ends a turn. Every package applies them,
    // so developer and regular players can share a game.
    bool sendTestCommand(int command, int card, int round, int seat)
    {
        CvGame& game = GC.getGame();
        const PlayerTypes player = game.getActivePlayer();
        if (!chm::developerBuild() || !game.isFinalInitialized() || !isMajor(player) || !isMajor(seat) ||
            !GET_PLAYER((PlayerTypes)seat).isAlive())
            return false;
        gDLL->sendMoveGreatWorks(player, card, round, seat, 0, 0, command);
        return true;
    }

    void field(lua_State* L, const char* key, int value)
    {
        lua_pushinteger(L, value);
        lua_setfield(L, -2, key);
    }
}

void ChmEffects::ReportReward(const CvPlayer& player, int card, RewardKind kind, int amount, int unit)
{
    if (amount <= 0 || player.GetID() != GC.getGame().getActivePlayer()) return;
    ICvEngineScriptSystem1* scripts = gDLL->GetScriptSystem();
    if (!scripts) return;
    CvLuaArgsHandle args;
    args->Push(player.GetID());
    args->Push(card);
    args->Push(kind);
    args->Push(amount);
    args->Push(unit);
    bool handled = false;
    LuaSupport::CallHook(scripts, "ChmRewardReceived", args.get(), handled);
}

void ChmEngine::reset()
{
    draft_.reset();
    saveBuild_=CHM_BUILD_ID;
#ifdef CHM_M1_FIXTURE
    draft_.setFixture(true);
#endif
    poolPWorld_=ChmPoolP::World();
    effects_.Reset();
    units_.Reset();
    cards_.clear();
    humanSeats_=0;
    pendingTerrainRefresh_=false;
    pendingReviewRefresh_=false;
    pendingEightRoundRefresh_=false;
    pendingAuditRefresh_=false;
    pendingPorts_=false;
    pendingLoadRedraw_=false;
    used_.clear();
    historyUnits_.clear();
    // Every machine shares the pregame seed. Loading a rules-14 save replaces these streams.
    streams_.assign(MAX_MAJOR_CIVS, CvRandom(false));
    seedStreams(CvPreGame::syncRandomSeed());
}

void ChmEngine::seedStreams(unsigned long base)
{
    CvRandom source;
    source.init(base);
    for (size_t seat = 0; seat < streams_.size(); ++seat)
    {
        const unsigned long high = source.get(MAX_UNSIGNED_SHORT);
        streams_[seat].init((high << 16) | source.get(MAX_UNSIGNED_SHORT));
    }
}

bool ChmEngine::loadDefinitions()
{
    if (!cards_.empty())
        return true;
    Database::Results rows;
    if (!GC.GetGameDatabase()->Execute(rows,
        "SELECT a.CardID, a.RoundMask, COALESCE(c.ID,-1), a.NeedsBarbarians, "
        "a.NeedsCityStates, a.NeedsNukes FROM CHM_Augments AS a "
        "LEFT JOIN Civilizations AS c ON c.Type = a.NativeCiv ORDER BY a.CardID"))
    {
        logEvent("Missing gameplay data: CHM_Augments");
        return false;
    }
    std::vector<Definition> definitions(chm::LastCardID+1);
    int count = 0;
    while (rows.Step())
    {
        const int id = rows.GetInt(0);
        if (chm::tierOf(id)<0)
            return false;
        Definition& definition = definitions[id];
        definition.mask = rows.GetInt(1);
        definition.native = rows.GetInt(2);
        definition.barbarians = rows.GetInt(3) != 0;
        definition.cityStates = rows.GetInt(4) != 0;
        definition.nukes = rows.GetInt(5) != 0;
        ++count;
    }
    if (count != 179+ChmPoolCatalog::Count)
    {
        std::ostringstream message;
        message << "Incomplete gameplay data: expected " << (179+ChmPoolCatalog::Count) << " card definitions";
        logEvent(message.str());
        return false;
    }
    cards_.swap(definitions);
    return true;
}

bool ChmEngine::isComputerSeat(int seat) const
{
    return isMajor(seat) && !(humanSeats_ & (1 << seat)) && !GET_PLAYER((PlayerTypes)seat).isHuman();
}

bool ChmEngine::delegatesCardActions(int seat) const
{
    // Only an explicit regency may spend a human seat's active rewards.
    return ChmConcept::Window(seat,266) && !isComputerSeat(seat);
}

// G60 and P37 check geography around actual cities, including territory outside the borders.
static bool hasPolarSite(CvPlayer& p,int card)
{
    const int radius=10;
    const int snow=GC.getInfoTypeForString("TERRAIN_SNOW"), tundra=GC.getInfoTypeForString("TERRAIN_TUNDRA");
    const int ice=GC.getInfoTypeForString("FEATURE_ICE");
    int it;
    for(CvCity* c=p.firstCity(&it);c;c=p.nextCity(&it)) {
        const CvPlot& center=*c->plot();
        for(int dx=-radius;dx<=radius;++dx) for(int dy=-radius;dy<=radius;++dy) {
            CvPlot* t=plotXYWithRangeCheck(center.getX(),center.getY(),dx,dy,radius);
            if(!t) continue;
            if(card==ChmPrismatic::Ice ? t->getFeatureType()==ice :
               t->getTerrainType()==snow || t->getTerrainType()==tundra) return true;
        }
    }
    return false;
}

// Search each workable radius separately. The opening Settler stands in for
// a city until its owner settles. Do not reveal hidden resources via the draft.
static bool nearbyOffer(CvPlayer& p,int card,const CvPlot& center,bool luxuryOnly)
{
    const int radius=3;
    int desert=0;
    for(int dx=-radius;dx<=radius;++dx) for(int dy=-radius;dy<=radius;++dy) {
        CvPlot* t=plotXYWithRangeCheck(center.getX(),center.getY(),dx,dy,radius);
        if(!t || (t->isOwned() && t->getOwner()!=p.GetID())) continue;
        if(t->isImpassable() || t->isMountain()) continue;
        if(card==64) {
            if(t->getTerrainType()==GC.getInfoTypeForString("TERRAIN_DESERT") &&
               t->getFeatureType()!=GC.getInfoTypeForString("FEATURE_FLOOD_PLAINS") && ++desert>=3) return true;
        } else if(card==123) {
            if(t->getTerrainType()==GC.getInfoTypeForString("TERRAIN_TUNDRA") && t->getFeatureType()!=GC.getInfoTypeForString("FEATURE_FOREST")) return true;
        } else if(t!=&center && !t->isCity()) {
            if((card==92 || card==467) && t->getFeatureType()==GC.getInfoTypeForString("FEATURE_MARSH")) return true;
            if(card==467 && t->getFeatureType()==GC.getInfoTypeForString("FEATURE_FLOOD_PLAINS")) return true;
            if(card==93 && t->isLake()) return true;
            if(card==13 || card==48) {
                if(t->isRevealed(p.getTeam(),false) && t->getFeatureType()==GC.getInfoTypeForString("FEATURE_JUNGLE") &&
                   (card==48 || t->getRevealedImprovementType(p.getTeam())==NO_IMPROVEMENT)) return true;
                continue;
            }
            const ResourceTypes resource=t->getResourceType(p.getTeam());
            if(resource==NO_RESOURCE) continue;
            if(card==94 && t->isRevealed(p.getTeam(),false) && (resource==GC.getInfoTypeForString("RESOURCE_STONE") || resource==GC.getInfoTypeForString("RESOURCE_MARBLE"))) return true;
            if(card==ChmPrismatic::Caravan && t->isRevealed(p.getTeam(),false) &&
               t->getTerrainType()==GC.getInfoTypeForString("TERRAIN_DESERT") &&
               resource!=GC.getARTIFACT_RESOURCE() && resource!=GC.getHIDDEN_ARTIFACT_RESOURCE()) return true;
            if(card==16 || card==ChmSilverGold::Spice || card==ChmSilverGold::Plantations) {
                if(luxuryOnly && (!t->isRevealed(p.getTeam(),false) ||
                   GC.getResourceInfo(resource)->getResourceUsage()!=RESOURCEUSAGE_LUXURY)) continue;
                const char* improvement=card==16 ? "IMPROVEMENT_CAMP" : "IMPROVEMENT_PLANTATION";
                if(GC.getImprovementInfo((ImprovementTypes)GC.getInfoTypeForString(improvement))->IsImprovementResourceTrade(resource)) return true;
            }
        }
    }
    return false;
}
static bool hasOfferSite(CvPlayer& p,int card,bool luxuryOnly=false)
{
    int it;
    for(CvCity* c=p.firstCity(&it);c;c=p.nextCity(&it)) if(nearbyOffer(p,card,*c->plot(),luxuryOnly)) return true;
    if(!p.getNumCities()) for(CvUnit* u=p.firstUnit(&it);u;u=p.nextUnit(&it))
        if(u->isFound() && u->plot() && nearbyOffer(p,card,*u->plot(),luxuryOnly)) return true;
    return false;
}

bool ChmEngine::terrainMatch(int seat,int card) const
{
    // Called only on eligible cards. Reuse the site gates above and in the
    // expansion rules, including the placement sites for Bananas and Oases.
    switch(card) {
    case 64: case ChmSilverGold::Reed: case ChmSilverGold::Lake: case ChmSilverGold::Banana:
    case ChmSilverGold::Tundra: case ChmSilverGold::Oasis: case ChmSilverGold::Jungle:
    case ChmSilverGold::Polar: case ChmPrismatic::Ice:
        return true;
    case 13: case 48: case ChmPrismatic::Caravan:
        return hasOfferSite(GET_PLAYER((PlayerTypes)seat),card);
    case 16: case ChmSilverGold::Spice: case ChmSilverGold::Plantations:
        return hasOfferSite(GET_PLAYER((PlayerTypes)seat),card,true);
    default: return false;
    }
}

static bool faithOutlet(CvPlayer& p)
{
    if(p.GetReligions()->HasCreatedReligion()) return true;
    int it;
    for(CvCity* c=p.firstCity(&it);c;c=p.nextCity(&it)) {
        if(c->GetCityReligions()->GetReligiousMajority()>RELIGION_PANTHEON) return true;
        for(int i=0;i<GC.getNumUnitInfos();++i)
            if(GC.getUnitInfo((UnitTypes)i) && c->IsCanPurchase(false,true,(UnitTypes)i,NO_BUILDING,NO_PROJECT,YIELD_FAITH)) return true;
        for(int i=0;i<GC.getNumBuildingInfos();++i)
            if(GC.getBuildingInfo((BuildingTypes)i) && c->IsCanPurchase(false,true,NO_UNIT,(BuildingTypes)i,NO_PROJECT,YIELD_FAITH)) return true;
    }
    return false;
}

bool ChmEngine::eligible(int seat, int card) const
{
    if (card < 1 || card >= int(cards_.size()) || !isMajor(seat))
        return false;
    if (isComputerSeat(seat) && !chm::allowedForAI(card))
        return false;
    // P04 deserts, P13 Terrace Farms, G33 mountain crossing, G40 Floating Gardens
    if ((card == 64 || card == 73 || card == 124 || card == 130) && isHighlands())
        return false;
    if (card != 11 && !ChmEffects::Implemented(card))
        return false;
    CvGame& game = GC.getGame();
    const PlayerTypes player = (PlayerTypes)seat;
    const Definition& def = cards_[card];
    CvPlayer& owner=GET_PLAYER(player);
    const ChmPoolCatalog::Card* added=ChmPoolCatalog::find(card);
    if(added && added->civ[0] && owner.getCivilizationType()!=GC.getInfoTypeForString(added->civ)) return false;
    if(card==526 && game.isGameMultiPlayer()) return false;
    if(card==30 && (game.isOption(GAMEOPTION_NO_RELIGION) ||
       (game.getElapsedGameTurns()>=draft_.turnOf(5,game.getGameSpeedInfo().getResearchPercent()) && !faithOutlet(owner)))) return false;
    if((card==ChmSilverGold::Polar || card==ChmPrismatic::Ice) && !hasPolarSite(owner,card)) return false;
    if((card==ChmSilverGold::Spice || card==ChmSilverGold::Plantations) && !hasOfferSite(owner,ChmSilverGold::Spice)) return false;
    if((card==64 || card==92 || card==93 || card==94 || card==123 || card==467) &&
       !hasOfferSite(owner,card)) return false;
    if(ChmEngineering::Implemented(card) && !ChmEngineering::Eligible(owner,card)) return false;
    if(ChmHeritage::Implemented(card) && !ChmHeritage::Eligible(owner,card)) return false;
    if(ChmRelations::Implemented(card) && !ChmRelations::Eligible(owner,card)) return false;
    if(ChmVoyage::Implemented(card) && !ChmVoyage::Eligible(owner,card)) return false;
    if(ChmPoolCiv::Implemented(card) && !ChmPoolCiv::Eligible(owner,card)) return false;
    if(ChmPoolSG::Implemented(card) && !ChmPoolSG::Eligible(owner,card)) return false;
    if(ChmConcept::Implemented(card) && !ChmConcept::Eligible(owner,card)) return false;
    if(card==64 && owner.getBuildingClassCount((BuildingClassTypes)GC.getInfoTypeForString("BUILDINGCLASS_PETRA"))>0) return false;
    if(card>=92 && card<=150 && !ChmSilverGold::Eligible(owner,card)) return false;
    if(card>=151 && card<=179 && !ChmPrismatic::Eligible(owner,card)) return false;
    return def.native != GET_PLAYER(player).getCivilizationType()
        && !(def.barbarians && game.isOption(GAMEOPTION_NO_BARBARIANS))
        && !(def.cityStates && game.GetNumMinorCivsEver() == 0)
        && !(def.nukes && (game.isNoNukes() || game.GetGameLeagues()->IsNoTrainingNuclearWeapons(player)));
}

int ChmEngine::roundMask(int card) const
{
    return card > 0 && card < int(cards_.size()) ? cards_[card].mask : 0;
}

int ChmEngine::randomBelow(int player, int exclusive)
{
    return random(player, exclusive, "CHM draft");
}

int ChmEngine::random(int player, int exclusive, const char* label)
{
    if (!isMajor(player)) return GC.getGame().getJonRandNum(exclusive, label);
    return streams_[player].get((unsigned short)exclusive, label);
}

int ChmEffects::Random(int player, int exclusive, const char* label)
{
    return engine().random(player, exclusive, label);
}

void ChmEngine::openTurn(CvGame& game)
{
    const int turn = game.getElapsedGameTurns();
    if (turn == 0)
        logEvent(std::string("Build ") + CHM_BUILD_ID);
    std::vector<int> players;
    for (int seat = 0; seat < MAX_MAJOR_CIVS; ++seat)
    {
        const CvPlayer& owner=GET_PLAYER((PlayerTypes)seat);
        if (!owner.isAlive()) continue;
        if (owner.isHuman()) humanSeats_ |= 1 << seat;
        players.push_back(seat);
    }
    if (!draft_.due(turn)) return;
    if (!loadDefinitions()) return;
    const size_t before=draft_.history().size();
    draft_.openTurn(turn, players, *this, game.getGameSpeedInfo().getResearchPercent());
    recordOfferUnits(before);
    for(size_t i=0;i<players.size();++i) pickLeft(players[i]);
    dirtyUI();
}

void ChmEngine::pickLeft(int player)
{
    if(!draft_.owns(player,667)) return;
    const chm::Seat* hand=draft_.seat(player);
    while(hand && !hand->locked && hand->slots[0].card) {
        int revision=hand->revision;
        if(pick(player,hand->round,1,revision,true) || hand->revision==revision) break;
    }
}

void ChmEngine::closeTurn(CvGame& game)
{
    // A disconnected human may temporarily appear as an AI player.
    for (int player = 0; player < MAX_MAJOR_CIVS; ++player)
    {
        CvPlayer& owner=GET_PLAYER((PlayerTypes)player);
        if (!owner.isAlive()) continue;
        if (owner.isHuman()) humanSeats_ |= 1 << player;
        const chm::Seat* seat=draft_.seat(player);
        if (!isComputerSeat(player) || !seat || seat->locked) continue;
        if (!loadDefinitions()) return; // The save may have opened mid-draft.
        if (draft_.owns(player,667)) {
            pickLeft(player);
            continue;
        }
        const int turn=game.getElapsedGameTurns();
        const size_t before=draft_.history().size();
        // Old saves and changing map conditions can invalidate several offers.
        for(int i=0;i<3 && seat->slots[i].card;) {
            if(eligible(player,seat->slots[i].card)) ++i;
            else draft_.replaceOffer(player,i+1,turn,*this,chm::InvalidOffer);
        }
        if(seat->locked && !draft_.dealNext(player,turn,*this)) continue;

        // Vary close calls without consuming shared rolls or changing the six
        // offers. A new single-player seed also applies after the human picked.
        unsigned long seed=streams_[player].getSeed() >> 16;
        if(!game.isGameMultiPlayer() && game.isOption(GAMEOPTION_NEW_RANDOM_SEED))
            seed+=game.getJonRand().getSeed();
        CvRandom variation(false);
        variation.init(seed);
        const ChmDraftAI strategy(owner,draft_,seat->round);

        // Keep the best option in its slot and compare each new card against
        // it. A tie keeps the earlier draw. All six count as seen, and none
        // spends a manual reroll (G96).
        int best=0;
        int score=0;
        for(int i=0;i<6;++i) {
            int slot=i;
            if(i>=3) {
                slot=best==0 ? 1 : 0;
                const chm::Replacement reason=i==5 ? chm::FinalComputerOffer : chm::FreeRedraw;
                if(!seat->slots[slot].card || !draft_.replaceOffer(player,slot+1,turn,*this,reason)) break;
            } else if(!seat->slots[slot].card) continue;
            const int value=strategy.score(seat->slots[slot].card)+variation.get(7,"CHM AI preference")-3;
            if(i==0 || value>score) {best=slot;score=value;}
        }
        recordOfferUnits(before);
        pick(player,seat->round,best+1,seat->revision,true);
    }
}

bool ChmEngine::pick(int player, int round, int slot, int revision, bool automatic)
{
    CvPlayer& owner = GET_PLAYER((PlayerTypes)player);
    const int elapsed=GC.getGame().getElapsedGameTurns();
    const chm::Seat* current=draft_.seat(player);
    if(current && current->round==round && !current->locked && current->revision==revision && slot>=1 && slot<=3) {
        const int offered=current->slots[slot-1].card;
        if(offered && (isComputerSeat(player) || offered==64 || offered==152 || offered==162 || ChmHeritage::Implemented(offered) || ChmPoolCatalog::find(offered)) && !eligible(player,offered)) {
            const size_t before=draft_.history().size();
            draft_.replaceOffer(player,slot,elapsed,*this,chm::InvalidOffer);
            if(draft_.seat(player)->locked==-1) draft_.dealNext(player,elapsed,*this);
            recordOfferUnits(before);
            dirtyUI(); return false;
        }
    }
    if(current && !current->locked && draft_.owns(player,667) && slot!=1) return false;
    if (!draft_.pick(player, round, slot, revision, automatic, chm::AIControlled, elapsed))
        return false;
    if (!automatic) humanSeats_ |= 1 << player;
    const int card = draft_.seat(player)->locked;
    recordOfferUnits(draft_.history().size()-1);
    // A test grant may cover a card that was already in an open hand.
    // Preserve the promised three choices; ownership pays at most once.
    if(!draft_.devOwns(player,card))
        grantEffect(owner,card,draft_.powerRound(round),draft_.seat(player)->slots[slot-1].prize);
    int untouched=0;
    for(int i=0;i<3;++i) if(current->slots[i].card && !current->slots[i].rerolled) ++untouched;
    ChmPoolSG::DraftLocked(player,round,untouched);
    const size_t before=draft_.history().size();
    if (draft_.dealNext(player,elapsed,*this)) {
        recordOfferUnits(before);
        pickLeft(player);
    }
    dirtyUI();
    return true;
}

void ChmEngine::grantEffect(CvPlayer& owner,int card,int round,int prize)
{
    const int stage = chm::stageOfRound(round);
    if (card == 11)
        owner.GetTreasury()->ChangeGold(ChmEffects::Value(11, "Gold", stage));
    else
        ChmEffects::OnPicked(owner, card, stage, prize);
}

bool ChmEngine::bonus(CvPlayer& owner,int tier,int round,int replace)
{
    int result=draft_.bonus(owner.GetID(),tier,round,GC.getGame().getElapsedGameTurns(),*this);
    if(!result) return false;
    const size_t i=draft_.history().size()-1;
    const int prize=draft_.history()[i].prize;
    recordOfferUnits(i);
    if(replace) removeCard(owner,replace,round);
    grantEffect(owner,result,round,prize);
    return true;
}
void ChmEngine::randomBonus(CvPlayer& owner,int minTier,int round)
{
    std::vector<int> tiers;
    for(int tier=minTier;tier<=2;++tier)
        if(!draft_.bonusPool(owner.GetID(),tier,round,*this).empty()) tiers.push_back(tier);
    if(!tiers.empty()) bonus(owner,tiers[randomBelow(owner.GetID(),(int)tiers.size())],round);
}

bool ChmEngine::canRemoveCard(int seat,int card) const
{
    // S66 stays until its AI turns end. Without it this turn would go back to a player who can no longer play it.
    return draft_.owns(seat,card) && !(card==266 && delegatesCardActions(seat));
}

bool ChmEngine::removeCard(CvPlayer& owner,int card,int round)
{
    if(!draft_.removeCard(owner.GetID(),card,round,GC.getGame().getElapsedGameTurns())) return false;
    ChmConcept::Revoke(owner,card);
    ChmEffects::Owned* item=effects_.Find(owner.GetID(),card);
    if(item && ChmPoolSG::Implemented(card)) ChmPoolSG::Revoke(owner,*item);
    if(item && ChmPoolP::Implemented(card)) ChmPoolP::Revoke(owner,*item);
    for(size_t n=effects_.grants.size();n>0;--n)
        if(effects_.grants[n-1].player==owner.GetID() && effects_.grants[n-1].sourceCard==card)
            effects_.grants.erase(effects_.grants.begin()+n-1);
    effects_.Remove(owner.GetID(),card);
    ChmUnits::OwnerCardChanged(owner,card);
    ChmTerrain::AfterRevoke(owner,card);
    ChmEngineering::AfterRevoke(owner,card);
    ChmPoolCiv::AfterRevoke(owner,card);
    ChmPoolP::AfterRevoke(owner,card);
    ChmHeritage::AfterRevoke(owner,card);
    ChmRelations::AfterRevoke(owner,card);
    if(card==474 && owner.getCapitalCity())owner.getCapitalCity()->plot()->updateFog();
    if(card==ChmAtlantis::Card) ChmAtlantis::Refresh(owner);
    owner.updateYield();owner.DoUpdateHappiness();owner.DoUpdateNextPolicyCost();
    return true;
}

int ChmEngine::historyUnit(int event) const
{
    std::map<int,int>::const_iterator found=historyUnits_.find(event);
    return found==historyUnits_.end() ? NO_UNIT : found->second;
}

static int offerUnit(CvPlayer& player,int card,int stage)
{
    if(card==84 && stage>=0) return ChmUnits::ArmyTroop(player,stage);
    if(card==75 && stage>=0) return ChmUnits::GateTroop(player,stage);
    if(card==63) return ChmUnits::WorldInfantry(player);
    return ChmUnits::Infantry(player);
}

void ChmEngine::recordOfferUnits(size_t first)
{
    const std::vector<chm::Event>& events=draft_.history();
    for(size_t i=first; i<events.size(); ++i) {
        const chm::Event& e=events[i];
        if(e.card!=40 && e.card!=49 && e.card!=63 && e.card!=75 && e.card!=79 && e.card!=84) continue;
        CvPlayer& player=GET_PLAYER((PlayerTypes)e.player);
        const int stage=chm::stageOfRound((e.action==chm::DevGrant || e.action==chm::Bonus) ? e.round : draft_.powerRound(e.round));
        const int type=offerUnit(player,e.card,stage);
        if(type!=NO_UNIT) historyUnits_[(int)i]=type;
    }
}

bool ChmEngine::isCommand(int command)
{
    return command == PickCard || command == RerollSlot || command == UseCard || command == GrantCard ||
        command == RevokeCard;
}

bool ChmEngine::hasPendingLocalPick() const
{
    CvGame& game=GC.getGame();
    const PlayerTypes player=game.getActivePlayer();
    const chm::Seat* slot=draft_.seat(player);
    return localCanAct() && GET_PLAYER(player).isHuman() && slot && !slot->locked && slot->slots[0].card;
}

bool ChmEngine::canReroll(int player)
{
    return !draft_.owns(player,667) && loadDefinitions() && draft_.canReroll(player,*this);
}

bool ChmEngine::blockLocalEndTurn() const
{
    CvGame& game=GC.getGame();
    if (!hasPendingLocalPick() || game.hasTurnTimerExpired(game.getActivePlayer())) return false;
    ICvEngineScriptSystem1* scripts=gDLL->GetScriptSystem();
    if(scripts) {
        CvLuaArgsHandle args;
        args->Push(GC.getGame().getActivePlayer());
        bool handled=false;
        LuaSupport::CallHook(scripts,"ChmPickRequired",args.get(),handled);
    }
    return true;
}

int ChmEngine::useRevision(int player) const
{
    std::map<int,int>::const_iterator it = used_.find(player);
    return it == used_.end() ? 0 : it->second;
}

int ChmEngine::ownedRound(int player,int card) const
{
    // A test grant sets the stage even if the seat picks the same card afterwards.
    const bool tested=draft_.devOwns(player,card);
    const std::vector<chm::Event>& events=draft_.history();
    for(size_t i=events.size();i>0;--i) {
        const chm::Event& e=events[i-1];
        if(e.player!=player || e.card!=card) continue;
        if(e.action==chm::DevGrant || (!tested && e.action==chm::Bonus)) return e.round;
        if(!tested && (e.action==chm::Pick || e.action==chm::Auto)) return draft_.powerRound(e.round);
    }
    return 0;
}

bool ChmEngine::applyCommand(int player, int command, int a, int b, int c, int d)
{
    if(command==GrantCard || command==RevokeCard)
    {
        // A tester changes card a on seat c at any time; a grant uses power round b.
        if(!GC.getGame().isFinalInitialized() || !isMajor(player) || !isMajor(c) ||
           !GET_PLAYER((PlayerTypes)c).isAlive() || d || !loadDefinitions()) return false;
        CvPlayer& seat=GET_PLAYER((PlayerTypes)c);
        int round=b;
        if(command==RevokeCard) {
            round=b ? 0 : ownedRound(c,a);
            if(!round || !canRemoveCard(c,a) || !removeCard(seat,a,round)) return false;
        } else {
            if((a==64 || a==152 || a==162 || a==ChmHeritage::Bolts || a==ChmHeritage::Impi) && !eligible(c,a)) return false;
            if(!draft_.devGrant(c,a,b,GC.getGame().getElapsedGameTurns(),*this)) return false;
            const size_t index=draft_.history().size()-1;
            recordOfferUnits(index);
            grantEffect(seat,a,b,draft_.history()[index].prize);
        }
        saveBuild_=CHM_BUILD_ID; // A normal save becomes a developer save on its first test change.
        announceTest(player,c,a,round,command==RevokeCard);
        return true;
    }
    if (!GC.getGame().isFinalInitialized() || !turnAllowsCommand(player) || !loadDefinitions())
        return false;
    bool accepted = false;
    if (command == UseCard)
    {
        if (draft_.owns(player,a) && d == useRevision(player))
        {
            accepted = ChmEffects::Use(GET_PLAYER((PlayerTypes)player), a, b, c);
            if (accepted) {
                ++used_[player];
                ChmEffects::ReportChosenUnit(GET_PLAYER((PlayerTypes)player), a, b, c);
                const int turn=GC.getGame().getElapsedGameTurns();
                if(a==88 && c==-1) {
                    if(draft_.recordPublicEvent(chm::DropWarning,player,a,b,turn)) announceActivation(player,a,b);
                } else if(a==ChmSpecials::BarbarianCamp) {
                    announceActivation(player,a,b);
                } else if((a==664 && c==1) || a==477 || a==670 || a==268) {
                    // Iron Curtain's unit selections precede the actual activation.
                    announceActivation(player,a);
                }
            }
        }
    }
    else
    {
        const chm::Seat* seat = draft_.seat(player);
        if (!seat) return false;
        if (command == PickCard)
            accepted = pick(player, a, b, c, false);
        else if (command == RerollSlot) {
            const size_t before=draft_.history().size();
            accepted = !draft_.owns(player,667) && draft_.reroll(player, a, b, c, *this, GC.getGame().getElapsedGameTurns());
            if (accepted) recordOfferUnits(before);
        }
    }
    return accepted;
}

bool ChmEngine::receive(int player, int command, int a, int b, int c, int d)
{
    const chm::Seat* before = command==PickCard ? draft_.seat(player) : NULL;
    const int chosen = before && b>=1 && b<=3 ? before->slots[b-1].card : 0;
    const bool accepted=applyCommand(player,command,a,b,c,d);
    if (player==GC.getGame().getActivePlayer()) {
        // Record the core's result before the local Lua listener opens its UI.
        std::ostringstream log;
        log << "seat=" << player << " op=" << command << " args=" << a << "," << b << "," << c << "," << d
            << " accepted=" << accepted;
        if (accepted && command==PickCard) log << " card=" << chosen;
        logEvent(log.str());
        ICvEngineScriptSystem1* scripts=gDLL->GetScriptSystem();
        if(scripts) {
            CvLuaArgsHandle args;
            args->Push(player);args->Push(command);
            args->Push(a);args->Push(b);args->Push(c);args->Push(d);
            args->Push(accepted);
            bool handled=false;
            LuaSupport::CallHook(scripts,"ChmCommandResult",args.get(),handled);
        }
    }
    dirtyUI();
    return accepted;
}

void ChmEngine::write(FDataStream& stream) const
{
    // Keep the original layout when resaving before the legacy port migration.
    const int rules=pendingPorts_ ? 16 : rulesVersion;
    stream << saveBuild_ << rules;
    std::vector<int> words;
    draft_.encode(words,GC.getGame().getGameSpeedInfo().getResearchPercent());
    stream << (int)words.size();
    for (size_t i = 0; i < words.size(); ++i) stream << words[i];
    for (int player=0; player<MAX_MAJOR_CIVS; ++player) stream << useRevision(player);
    stream << (int)historyUnits_.size();
    for (std::map<int,int>::const_iterator it=historyUnits_.begin();it!=historyUnits_.end();++it) {
        stream << it->first; stream << it->second;
    }
    effects_.Write(stream);
    units_.Write(stream);
    stream << humanSeats_ << (int)pendingTerrainRefresh_ << (int)pendingReviewRefresh_ << (int)pendingEightRoundRefresh_;
    poolPWorld_.Write(stream,rules);
    ChmPoolCiv::WriteSnapshots(effects_,stream);
    for(size_t i=0;i<effects_.grants.size();++i) stream<<effects_.grants[i].sourceCard;
    for(size_t i=0;i<streams_.size();++i) streams_[i].write(stream);
    stream << (int)pendingAuditRefresh_;
}

void ChmEngine::read(FDataStream& stream, unsigned gameVersion)
{
    // Existing alpha saves use CvGame v2, whose CHM block starts with the
    // draft length. Newer blocks identify the originating rules and package.
    int rules=0;
    if (gameVersion>=3) {
        stream >> saveBuild_ >> rules;
        if (gameVersion>4 || rules<4 || rules>rulesVersion) {
            std::ostringstream msg;
            msg << "Hextech Mayhem save requires rules " << rules << " from package " << saveBuild_
                << " (save format " << gameVersion << ").";
            std::runtime_error error(msg.str());
            stream.RaiseException(error);
            return;
        }
        // The saved offers, charges and completed choices retain their layout.
        // Subsequent rounds follow the running package's rules.
        if (rules!=rulesVersion) saveBuild_=CHM_BUILD_ID;
    }
    int count = 0;
    stream >> count;
    if (count < 0 || (unsigned int)count > stream.GetSizeLeft() / sizeof(int))
    {
        std::runtime_error error("Invalid Hextech Mayhem draft length.");
        stream.RaiseException(error);
        return;
    }
    std::vector<int> words(count);
    for (int i = 0; i < count; ++i) stream >> words[i];
    if (!draft_.decode(words))
    {
        std::runtime_error error("Incompatible Hextech Mayhem draft save.");
        stream.RaiseException(error);
        return;
    }
    for (int player=0; player<MAX_MAJOR_CIVS; ++player)
    {
        int revision = 0;
        stream >> revision;
        if (revision) used_[player] = revision;
    }
    int recorded=0;
    stream >> recorded;
    for (int i=0;i<recorded;++i) {
        int event,type;stream >> event;stream >> type;historyUnits_[event]=type;
    }
    effects_.Read(stream,gameVersion>=4);
    units_.Read(stream,gameVersion>=4);
    pendingTerrainRefresh_=false;
    pendingEightRoundRefresh_=gameVersion<4 && !effects_.owned.empty();
    pendingAuditRefresh_=rules<15 && !effects_.owned.empty();
    pendingReviewRefresh_=rules<10 && !effects_.owned.empty();
    if(rules<9) {
        for(size_t i=0;i<effects_.owned.size();++i) {
            if(ChmTerrain::Implemented(effects_.owned[i].card)) {pendingTerrainRefresh_=true;break;}
        }
    }
    humanSeats_=0;
    if(gameVersion>=4) {
        int terrain,review,eight;
        stream >> humanSeats_ >> terrain >> review >> eight;
        pendingTerrainRefresh_=terrain!=0;
        pendingReviewRefresh_=review!=0;
        pendingEightRoundRefresh_=eight!=0;
    }
    else if (rules>=7) stream >> humanSeats_;
    else {
        const std::vector<chm::Event>& events=draft_.history();
        for (size_t i=0;i<events.size();++i) {
            const chm::Event& e=events[i];
            if (e.action==chm::Pick || e.action==chm::Reroll || (e.action==chm::Auto && e.oldCard==chm::ForcedEnd))
                humanSeats_ |= 1 << e.player;
        }
        for(int p=0;p<MAX_MAJOR_CIVS;++p)
            if (draft_.seat(p) && GET_PLAYER((PlayerTypes)p).isHuman()) humanSeats_ |= 1 << p;
    }
    if(rules>=13) {
        poolPWorld_.Read(stream,rules);ChmPoolCiv::ReadSnapshots(effects_,stream);
        for(size_t i=0;i<effects_.grants.size();++i) stream>>effects_.grants[i].sourceCard;
    }
    if(rules>=14) for(size_t i=0;i<streams_.size();++i) streams_[i].read(stream);
    if(rules>=15) {int audit;stream >> audit;pendingAuditRefresh_=audit!=0;}
    pendingPorts_=rules<17;
    pendingLoadRedraw_=true;
}

void ChmEngine::finishLoadedMigration()
{
    if(!GC.getGame().isFinalInitialized()) return;
    if(pendingTerrainRefresh_) {
        pendingTerrainRefresh_=false;
        ChmTerrain::RefreshMigratedPlayers();
    }
    if(pendingReviewRefresh_) {
        pendingReviewRefresh_=false;
        ChmCities::MigrateSilverReviews();
        ChmCities::MigrateGoldReviews();
        ChmCities::MigratePrismaticReviews();
    }
    if(pendingEightRoundRefresh_) {
        pendingEightRoundRefresh_=false;
        ChmEffects::MigrateEightRoundBonuses();
    }
    if(pendingAuditRefresh_) {
        pendingAuditRefresh_=false;
        ChmEffects::MigrateAuditRetunes();
    }
    if(pendingPorts_) {
        pendingPorts_=false;
        ChmEngineering::RefreshLegacyPorts();
    }
    if(pendingLoadRedraw_) {
        pendingLoadRedraw_=false;
        ChmPrismatic::MigrateSiamFood();
        ChmUnits::RestorePromotions();
        ChmHeritage::RestoreReplacements(effects_.grants);
        // Older saves stored Masterwork's bonus in city yields rather than plot yields, and still hold
        // former plot yields: Mad Scientist's +3 Science on Academies, Country Campus (693) on resource
        // tiles, Mixed-Use Zoning's (694) +2 and The Outer Ring's (695) +1 Science.
        for(int p=0;p<MAX_MAJOR_CIVS;++p) {
            // A previous Land Ahoy save may have a ship ashore beyond friendly borders.
            if(effects_.Find(p,ChmEngineering::LandShips))
                ChmEngineering::RecheckLandShips(GET_PLAYER((PlayerTypes)p));
            if(effects_.Find(p,ChmPrismatic::Masterwork) || effects_.Find(p,66) || effects_.Find(p,693) ||
               effects_.Find(p,694) || effects_.Find(p,695) || effects_.Find(p,ChmPrismatic::Ice) ||
               // These bonuses moved from city output into the saved center plot's yields.
               effects_.Find(p,ChmSilverGold::Scouts) || effects_.Find(p,ChmSilverGold::Polar) ||
               effects_.Find(p,291) || effects_.Find(p,299) || effects_.Find(p,319) ||
               effects_.Find(p,ChmVoyage::DruidicLore) || effects_.Find(p,ChmPoolP::BarracksTown))
                GET_PLAYER((PlayerTypes)p).updateYield();
        }
        ChmCities::RestoreBeaconArt();
        CvGame& game=GC.getGame();
        const PlayerTypes player=game.getActivePlayer();
        if(!game.isGameMultiPlayer() && game.isOption(GAMEOPTION_NEW_RANDOM_SEED) &&
           isMajor(player) && GET_PLAYER(player).isHuman() && loadDefinitions()) {
            // The option gives each load new offers. Firaxis reseeded its RNG while loading.
            const std::vector<CvRandom> saved=streams_;
            seedStreams(game.getJonRand().getSeed());
            const size_t first=draft_.history().size();
            if(draft_.redrawLoadedHand(player,game.getElapsedGameTurns(),*this)) {
                recordOfferUnits(first);
                dirtyUI();
            }
            else streams_=saved;
        }
    }
}

namespace ChmLua
{
int getBuildID(lua_State* L)
{
    lua_pushstring(L, CHM_BUILD_ID);
    return 1;
}

int getRoundTurns(lua_State* L)
{
    CvGame& game=GC.getGame();
    const chm::Draft& draft=game.GetChmEngine().draft();
    const int percent=game.getGameSpeedInfo().getResearchPercent();
    lua_createtable(L,draft.roundCount(),0);
    lua_createtable(L,draft.roundCount(),0);
    for(int round=1;round<=draft.roundCount();++round) {
        lua_pushinteger(L,draft.turnOf(round,percent));lua_rawseti(L,-3,round);
        lua_pushinteger(L,draft.powerRound(round));lua_rawseti(L,-2,round);
    }
    return 2;
}

int isDeveloper(lua_State* L)
{
    lua_pushboolean(L,chm::developerBuild());
    return 1;
}

int devGrant(lua_State* L)
{
    const int card=luaL_checkint(L,1), round=luaL_checkint(L,2);
    const int seat=luaL_optint(L,3,GC.getGame().getActivePlayer());
    lua_pushboolean(L,chm::tierOf(card)>=0 && chm::stageOfRound(round)>=0 &&
        sendTestCommand(GrantCard,card,round,seat));
    return 1;
}

int devRevoke(lua_State* L)
{
    const int card=luaL_checkint(L,1);
    const int seat=luaL_optint(L,2,GC.getGame().getActivePlayer());
    lua_pushboolean(L,chm::tierOf(card)>=0 && engine().draft().owns(seat,card) &&
        sendTestCommand(RevokeCard,card,0,seat));
    return 1;
}

int getDevGrants(lua_State* L)
{
    const int player=luaL_optint(L,1,GC.getGame().getActivePlayer());
    lua_newtable(L);
    if(!isMajor(player)) return 1;
    const std::vector<chm::Event>& events=engine().draft().history();
    const std::vector<bool> lost=lostLater(events);
    int row=0;
    for(size_t i=0;i<events.size();++i) {
        const chm::Event& e=events[i];
        if(e.action!=chm::DevGrant || e.player!=player || lost[i]) continue;
        lua_createtable(L,0,7);
        field(L,"player",player); field(L,"card",e.card); field(L,"round",e.round);
        field(L,"turn",e.turn); field(L,"tier",e.tier); field(L,"prize",e.prize);
        const int unit=engine().historyUnit((int)i);
        if(unit!=NO_UNIT) {lua_pushstring(L,GC.getUnitInfo((UnitTypes)unit)->GetType());lua_setfield(L,-2,"unit");}
        lua_rawseti(L,-2,++row);
    }
    return 1;
}

int getPlayerLabel(lua_State* L)
{
    const int player = luaL_checkint(L,1);
    if (!isMajor(player)) return 0;
    CvPlayer& owner = GET_PLAYER((PlayerTypes)player);
    const char* nick = owner.getNickName();
    lua_pushstring(L, nick && nick[0] ? nick : owner.getName());
    return 1;
}

int getDraft(lua_State* L)
{
    const int player=luaL_checkint(L,1);
    if (player!=GC.getGame().getActivePlayer()) return 0;
    const chm::Seat* seat = engine().draft().seat(player);
    if (!seat) return 0;
    lua_createtable(L,0,6);
    field(L,"powerRound",engine().draft().powerRound(seat->round)); field(L,"turn",seat->turn); field(L,"round",seat->round); field(L,"tier",seat->tier);
    field(L,"locked",seat->locked); field(L,"revision",seat->revision);
    // Only the offer cards need this, and it scans the card pool. Other refreshes pass no second argument.
    if (lua_toboolean(L,2)) {lua_pushboolean(L,engine().canReroll(player)); lua_setfield(L,-2,"canReroll");}
    lua_createtable(L,3,0);
    for (int i=0; i<3 && seat->slots[i].card; ++i)
    {
        lua_createtable(L,0,3);
        field(L,"card",seat->slots[i].card); field(L,"prize",seat->slots[i].prize);
        lua_pushboolean(L,seat->slots[i].rerolled); lua_setfield(L,-2,"rerolled");
        lua_rawseti(L,-2,i+1);
    }
    lua_setfield(L,-2,"slots");
    return 1;
}

int getHistory(lua_State* L)
{
    static const char* actions[] = {"deal","reroll","pick","auto","prize","drop","gift","accept","decline","dev","replace","bonus","lost"};
    const std::vector<chm::Event>& events = engine().draft().history();
    const std::vector<bool> lost=lostLater(events);
    const int viewer=GC.getGame().getActivePlayer();
    lua_newtable(L);
    int visible=0;
    for (size_t i=0; i<events.size(); ++i)
    {
        const chm::Event& e = events[i];
        if(e.action==chm::DevGrant || e.action==chm::ReplacedOffer || e.action==chm::Lost) continue;
        if((e.action==chm::Pick || e.action==chm::Auto || e.action==chm::Bonus) && lost[i]) continue;
        const bool own=e.player==viewer;
        if (!own && (e.action==chm::Deal || e.action==chm::Reroll)) continue;
        lua_createtable(L,0,10);
        field(L,"powerRound",e.action==chm::Bonus ? e.round : engine().draft().powerRound(e.round)); field(L,"player",e.player); field(L,"round",e.round); field(L,"turn",e.turn);
        field(L,"tier",e.tier); field(L,"card",e.card); field(L,"prize",e.prize);
        if (own) {
            field(L,"slot",e.slot); field(L,"oldCard",e.oldCard); field(L,"revision",e.revision);
        }
        if (e.action==chm::Auto && e.oldCard!=chm::Unspecified) {
            lua_pushstring(L,e.oldCard==chm::AIControlled ? "ai" : "forced");
            lua_setfield(L,-2,"reason");
        }
        const int unit=engine().historyUnit((int)i);
        if(unit!=NO_UNIT) {lua_pushstring(L,GC.getUnitInfo((UnitTypes)unit)->GetType());lua_setfield(L,-2,"unit");}
        lua_pushstring(L,actions[e.action]); lua_setfield(L,-2,"action");
        lua_rawseti(L,-2,++visible);
    }
    return 1;
}

int getUseRevision(lua_State* L)
{
    lua_pushinteger(L,engine().useRevision(luaL_checkint(L,1)));
    return 1;
}

int getInfantry(lua_State* L)
{
    const int seat=luaL_checkint(L,1);
    if (!isMajor(seat)) return 0;
    CvPlayer& p=GET_PLAYER((PlayerTypes)seat);
    const int card=luaL_optint(L,2,0), stage=chm::stageOfRound(luaL_optint(L,3,1));
    const int type=offerUnit(p,card,stage);
    if (type==NO_UNIT) return 0;
    lua_pushstring(L,GC.getUnitInfo((UnitTypes)type)->GetType());
    return 1;
}

int getWonderRaces(lua_State* L)
{
    int p=GC.getGame().getActivePlayer();
    lua_newtable(L);
    if(!isMajor(p)) return 1;
    std::map<int,int> races=ChmConcept::WonderRaces(GET_PLAYER((PlayerTypes)p));
    int row=0;
    for(std::map<int,int>::const_iterator i=races.begin();i!=races.end();++i) {
        lua_createtable(L,0,3);field(L,"building",i->first/MAX_MAJOR_CIVS);
        field(L,"player",i->first%MAX_MAJOR_CIVS);field(L,"turns",i->second==INT_MAX ? -1:i->second);
        lua_rawseti(L,-2,++row);
    }
    return 1;
}

int getDetail(lua_State* L)
{
    const int player=luaL_checkint(L,1), card=luaL_checkint(L,2), fieldID=luaL_checkint(L,3);
    if(!isMajor(player)) return 0;
    if(card==71) {
        const PlayerTypes viewer=GC.getGame().getActivePlayer();
#ifdef CHM_MATCH_VIEW
        const bool observes=ChmObserverView::Active();
#else
        const bool observes=viewer!=NO_PLAYER && GET_PLAYER(viewer).isObserver();
#endif
        if(viewer==NO_PLAYER || (viewer!=player && !observes)) return 0;
        const ChmEffects::Owned* rush=engine().effects().Find(player,card);
        if(!rush) return 0;
        std::map<int,int>::const_iterator city=rush->cityCredits.find(fieldID);
        if(city==rush->cityCredits.end()) return 0;
        lua_pushinteger(L,city->second);
        return 1;
    }
    if(player!=GC.getGame().getActivePlayer()) {
        const bool publicValue=(card==56 && fieldID==0) ||
            (card==88 && (fieldID==0 || fieldID==1));
        if(!publicValue) return 0;
    }
    lua_pushinteger(L,card==ChmVoyage::LongCount ? ChmVoyage::Date(player,fieldID) :
                      card==ChmPoolP::Honours ? ChmPoolP::honouredType(player,fieldID) :
                      ChmPoolSG::Implemented(card) ? ChmPoolSG::Detail(player,card,fieldID) :
                      ChmConcept::Implemented(card) ? ChmConcept::Detail(player,card,fieldID) : ChmSpecials::Detail(player,card,fieldID));
    return 1;
}

// Everyone sees which units Iron Curtain protects. Units marked before activation stay with their owner.
int getIronCurtain(lua_State* L)
{
    const int player=luaL_checkint(L,1);
    lua_createtable(L,0,2);
    std::vector<int> marked,shielded;
    if(isMajor(player)) ChmConcept::IronCurtain(player,marked,shielded);
    if(player!=GC.getGame().getActivePlayer()) marked.clear();
    const std::vector<int>* lists[]={&marked,&shielded};
    const char* names[]={"marked","shielded"};
    for(int k=0;k<2;++k) {
        lua_createtable(L,(int)lists[k]->size(),0);
        for(size_t i=0;i<lists[k]->size();++i) {lua_pushinteger(L,(*lists[k])[i]);lua_rawseti(L,-2,(int)i+1);}
        lua_setfield(L,-2,names[k]);
    }
    return 1;
}

int getPendingGrants(lua_State* L)
{
    const PlayerTypes player=GC.getGame().getActivePlayer();
    lua_newtable(L);
    if(!isMajor(player)) return 1;
    const std::map<int,int> counts=engine().effects().PendingGrants(player,GC.getGame().getElapsedGameTurns(),engine().units());
    int row=0;
    for(std::map<int,int>::const_iterator it=counts.begin();it!=counts.end();++it)
    {
        lua_createtable(L,0,2);
        field(L,"type",it->first);
        field(L,"count",it->second);
        lua_rawseti(L,-2,++row);
    }
    return 1;
}

int getRemaining(lua_State* L)
{
    const int player = luaL_checkint(L,1);
    const int card = luaL_checkint(L,2);
    lua_pushinteger(L,isMajor(player) ? ChmEffects::Remaining(GET_PLAYER((PlayerTypes)player),card) : 0);
    return 1;
}

int getPreview(lua_State* L)
{
    const PlayerTypes player=GC.getGame().getActivePlayer();
    ChmEffects::Preview preview={0};
    if(!isMajor(player) || !ChmEffects::PreviewUse(GET_PLAYER(player),luaL_checkint(L,1),
        luaL_checkint(L,2),luaL_checkint(L,3),preview)) return 0;
    lua_createtable(L,0,3);
    if(preview.gold>=0) field(L,"gold",preview.gold);
    if(preview.faith>0) field(L,"faith",preview.faith);
    if(preview.unit!=NO_UNIT) field(L,"unit",preview.unit);
    field(L,"food",preview.food);
    field(L,"production",preview.production);
    return 1;
}

int canAct(lua_State* L)
{
    lua_pushboolean(L,localCanAct());
    return 1;
}

int canUse(lua_State* L)
{
    const PlayerTypes player = GC.getGame().getActivePlayer();
    const int card = luaL_checkint(L,1), target = luaL_checkint(L,2), option = luaL_checkint(L,3);
    lua_pushboolean(L,localCanAct() && engine().draft().owns(player,card) &&
        ChmEffects::CanUse(GET_PLAYER(player),card,target,option));
    return 1;
}

int submitPick(lua_State* L)
{
    lua_pushboolean(L,sendCommand(PickCard,luaL_checkint(L,1),luaL_checkint(L,2),luaL_checkint(L,3),0));
    return 1;
}
int submitReroll(lua_State* L)
{
    lua_pushboolean(L,sendCommand(RerollSlot,luaL_checkint(L,1),luaL_checkint(L,2),luaL_checkint(L,3),0));
    return 1;
}
int submitUse(lua_State* L)
{
    lua_pushboolean(L,sendCommand(UseCard,luaL_checkint(L,1),luaL_checkint(L,2),luaL_checkint(L,3),luaL_checkint(L,4)));
    return 1;
}
}
