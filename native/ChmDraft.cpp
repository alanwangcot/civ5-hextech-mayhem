#ifdef CHM_GAMECORE
#include "CvGameCoreDLLPCH.h"
#endif
#include "ChmDraft.h"
#include <algorithm>

namespace chm {
namespace {
const int turns[] = {0, 10, 25, 40, 60, 85, 110, 130};
const int oldTurns[] = {0, 10, 25, 50, 75, 110};
const int weights[][2] = {{36,32},{30,32},{22,32},{20,34},{17,35},{14,34},{11,31},{8,27}};
const int silverEvent[] = {0,0,2,0,0,0,0,0};
const int skyEvent[] = {2,2,2,2,2,2,2,2};
const int pandora = 56;
const int nuclearGandhi = 87;
const int VeniceRepublic = 663;

int take(std::vector<int>& cards, int player, Rules& rules) {
    // One roll from the seat stream. Civilization cards keep their triple
    // weight even on matching terrain. A matching site doubles a normal card.
    int total=0;
    int limits[LastCardID];
    for(size_t i=0;i<cards.size();++i) {
        const ChmPoolCatalog::Card* c=ChmPoolCatalog::find(cards[i]);
        total+=c && c->civ[0] ? 3 : rules.terrainMatch(player,cards[i]) ? 2 : 1;
        limits[i]=total;
    }
    const int roll=rules.randomBelow(player,total);
    size_t index=0;
    while(roll>=limits[index]) ++index;
    const int card = cards[index];
    cards.erase(cards.begin() + index);
    return card;
}
// A duplicate means the same three cards even if their slots differ.
// Keep the independently drawn hand unless another seat already got it.
void distinguishHand(int hand[3], const std::vector<int>& pool,
                     std::set<std::vector<int> >& dealt, int player, Rules& rules) {
    std::vector<int> sorted(hand,hand+3);
    std::sort(sorted.begin(),sorted.end());
    if (dealt.insert(sorted).second) return;

    // Redraw from the same weighted distribution. If all likely hands have
    // appeared, search for an unused trio without materializing the whole pool.
    for(int retry=0;retry<8;++retry) {
        std::vector<int> available(pool),trial(3);
        for(int i=0;i<3;++i) trial[i]=take(available,player,rules);
        std::vector<int> key(trial);
        std::sort(key.begin(),key.end());
        if(dealt.insert(key).second) { std::copy(trial.begin(),trial.end(),hand);return; }
    }
    std::vector<int> alternative(3);
    bool found=false;
    for(size_t i=0;i+2<pool.size() && !found;++i)
        for(size_t j=i+1;j+1<pool.size() && !found;++j)
            for(size_t k=j+1;k<pool.size() && !found;++k) {
                alternative[0]=pool[i];alternative[1]=pool[j];alternative[2]=pool[k];
                found=!dealt.count(alternative);
            }
    if(!found)return;
    dealt.insert(alternative);
    // The first draw already randomized the slot order independently of the
    // three identities. Give the replacement the same ordering of its ranks.
    for (int i=0;i<3;++i)
        hand[i]=alternative[std::find(sorted.begin(),sorted.end(),hand[i])-sorted.begin()];
}
bool validRequest(const Seat* seat, int round, int slot, int revision) {
    return seat && seat->round == round && slot >= 1 && slot <= 3 &&
           seat->revision == revision && !seat->locked && seat->slots[slot - 1].card;
}
int countRounds(int mask) {
    int count=0;
    for (;mask;mask &= mask-1) ++count;
    return count;
}
}

// An AI offer must work without a human targeting it. Assigning its BNW
// leader flavor also opts it into the computer's draft and bonus pools.
const char* aiFlavor(int card) {
    switch (card) {
    case 35: case 283: case 324: case 488: case 489: case 536: case 672: case 673:
    case 676: case 716: case 720: case 731:
    case 133: case 547: case 749: case 750: case 751:
        return "FLAVOR_OFFENSE";
    case 45: case 104: case 281: case 311: case 483: case 490: case 492: case 678:
    case 680: case 684: case 738:
        return "FLAVOR_DEFENSE";
    case 139: case 148: case 309: case 317: case 504: case 505: case 527: case 677:
        return "FLAVOR_CITY_DEFENSE";
    case 44: case 59: case 118: case 278: case 286: case 288: case 491: case 503:
    case 679: case 681: case 698: case 707: case 714: case 726:
        return "FLAVOR_MILITARY_TRAINING";
    case 57: case 76: case 284: case 306: case 520: case 521: case 675:
    case 546:
        return "FLAVOR_RANGED";
    case 146: case 325:
    case 548: case 754:
        return "FLAVOR_NAVAL";
    case 121: case 722:
        return "FLAVOR_RECON";
    case 51: case 271: case 274: case 295: case 299: case 304: case 320: case 497:
    case 683: case 693: case 701:
    case 744: case 745:
        return "FLAVOR_EXPANSION";
    case 14: case 33: case 55: case 92: case 93: case 123: case 144: case 270:
    case 277: case 292: case 300: case 534: case 562: case 700: case 704: case 705: case 710:
    case 733:
        return "FLAVOR_GROWTH";
    case 16: case 31: case 73: case 327: case 484: case 531: case 559: case 694: case 712:
        return "FLAVOR_TILE_IMPROVEMENT";
    case 319: case 494: case 695:
    case 545: case 558:
        return "FLAVOR_INFRASTRUCTURE";
    case 81: case 276: case 480: case 525: case 703: case 715: case 717: case 718:
    case 732: case 734:
    case 549:
        return "FLAVOR_PRODUCTION";
    case 13: case 21: case 41: case 42: case 86: case 272: case 273: case 289:
    case 291: case 305: case 307: case 479: case 496: case 535: case 682: case 687:
    case 692: case 711:
        return "FLAVOR_GOLD";
    case 12: case 60: case 137: case 143: case 149: case 290: case 316: case 485:
    case 512: case 513: case 528: case 533: case 689: case 691: case 696: case 727:
    case 557:
        return "FLAVOR_SCIENCE";
    case 6: case 37: case 48: case 72: case 101: case 102: case 294: case 303:
    case 308: case 310: case 313: case 517: case 665: case 685: case 690: case 708:
    case 729: case 737:
        return "FLAVOR_CULTURE";
    case 9: case 100: case 697: case 706:
    case 551:
        return "FLAVOR_HAPPINESS";
    case 83: case 500: case 723:
        return "FLAVOR_GREAT_PEOPLE";
    case 52: case 65: case 499: case 713: case 735:
        return "FLAVOR_WONDER";
    case 98: case 99: case 326:
    case 332: case 333:
        return "FLAVOR_RELIGION";
    case 323: case 537:
    case 334: case 554:
        return "FLAVOR_DIPLOMACY";
    case 530:
    case 550: case 552: case 553:
        return "FLAVOR_ESPIONAGE";
    case 296: case 724:
        return "FLAVOR_I_LAND_TRADE_ROUTE";
    case 156: case 730:
        return "FLAVOR_I_SEA_TRADE_ROUTE";
    default:
        return 0;
    }
}

int tierOf(int card) {
    // P155 (formerly G27) and the Gold cards below keep their permanent IDs.
    if(card==57) return 2;
    if(card==14 || card==16 || card==91 || card==165 || card==173 || card==176) return 1;
    if(card>179) { const ChmPoolCatalog::Card* c=ChmPoolCatalog::find(card);return c ? c->tier : -1; }
    if(card>=92 && card<=179) return card<=122 ? 0 : card<=150 ? 1 : 2;
    return card>=1 && card<=90 ? (card-1)/30 : -1;
}
int stageOfRound(int round) { return round >= 1 && round <= RoundCount ? round - 1 : -1; }
int atGameSpeed(int quick,int researchPercent) {
    const long long scaled=static_cast<long long>(quick)*researchPercent;
    return static_cast<int>((scaled+(scaled<0 ? -33 : 33))/67);
}
bool developerBuild() {
#if defined(CHM_DEV_PANEL) && !defined(CHM_M1_FIXTURE)
    return true;
#else
    return false;
#endif
}
int Rules::roundMask(int card) const {
    if (tierOf(card) < 0) return 0;
    static const int extraMasks[] = {255, 255, 255, 31, 30, 254, 255, 248, 252, 240, 248, 255, 255, 255, 255, 7, 30, 224, 255, 252, 254, 255, 255, 254, 31, 248, 254, 254, 252, 255, 224, 255, 252, 255, 254, 255, 255, 255, 254, 252, 192, 124, 224, 252, 252, 248, 240, 255, 240, 255, 252, 240, 254, 252, 254, 252, 255, 255, 248, 30, 124, 255, 252, 252, 248, 252, 252, 254, 248, 252, 248, 252, 252, 14, 252, 224, 224, 240, 192, 248, 252, 128, 96, 112, 192, 224, 248, 192};
    if(card>179) return ChmPoolCatalog::find(card)->mask;
    if(card>=92) return extraMasks[card-92];
    if (card == nuclearGandhi) return 64;
    switch(card) {
    case 5:case 11:case 15:case 23:case 28:case 40:case 43:case 58:case 68:case 79: return 0;
    case 1:case 2:case 3:case 31:case 32:case 33:case 61:case 62:case 70: return 3;
    case 7:case 19: return 7;
    case 18: return 14;
    case 38: return 15;
    case 8: return 31;
    case 51: return 12;
    case 29: return 62;
    case 21: return 63;
    case 41:case 34: return 254;
    case 26:case 30:case 81: return 248;
    case 66: return 240;
    case 67:case 69:case 83:case 84:case 85: return 252;
    default: return 255;
    }
}
void Draft::reset() {
    seats_.clear();
    deferred_.clear();
    devOwned_.clear();
    events_.clear();
    rounds_ = RoundCount;
    researchPercent_ = 0; // The BNW speed setting is available when the game starts.
    std::fill(schedule_, schedule_ + RoundCount, -1);
    opened_ = 0;
    fixture_ = false;
}
int Draft::turnOf(int round,int newGamePercent) const {
    const int base=rounds_==6 ? oldTurns[round-1] : turns[round-1];
    const int percent=researchPercent_ ? researchPercent_ : newGamePercent;
    return atGameSpeed(base,percent);
}
int Draft::powerRound(int round) const {
    // Old deals promised one of three amounts. R1/R5/R8 retain those anchors.
    return rounds_==6 ? (round<=2 ? 1 : round<=4 ? 5 : 8) : round;
}
bool Draft::due(int elapsed) const { return opened_<rounds_ && elapsed==turnOf(opened_+1); }
void Draft::setFixture(bool on) {
    if (!opened_) fixture_ = on;
}
const Seat* Draft::seat(int player) const {
    std::map<int, Seat>::const_iterator it = seats_.find(player);
    return it == seats_.end() ? 0 : &it->second;
}
bool Draft::devOwns(int player,int card) const {
    std::map<int,std::set<int> >::const_iterator it=devOwned_.find(player);
    return it!=devOwned_.end() && it->second.count(card)!=0;
}
bool Draft::owns(int player,int card) const {
    const Seat* current=seat(player);
    return (current && current->owned.count(card)) || devOwns(player,card);
}
std::vector<int> Draft::bonusPool(int player,int tier,int round,Rules& rules) const {
    const Seat* owner=seat(player);
    std::vector<int> options;
    for(int card=1;card<=LastCardID;++card) {
        if(card==267 || card==475 || card==666 || card==667) continue;
        if(tierOf(card)!=tier || !(rules.roundMask(card)&(1<<(round-1))) ||
           (owner && owner->seen.count(card)) || owns(player,card) || !rules.eligible(player,card)) continue;
        options.push_back(card);
    }
    return options;
}
int Draft::bonus(int player,int tier,int round,int elapsed,Rules& rules) {
    Seat& owner=seats_[player];
    std::vector<int> options=bonusPool(player,tier,round,rules);
    if(options.empty()) return 0;
    int card=take(options,player,rules);
    Event e={player,round,elapsed,tier,Bonus,0,card,0,prizeFor(card,player,rules),0};
    owner.owned.insert(card);owner.seen.insert(card);events_.push_back(e);
    return card;
}
bool Draft::removeCard(int player,int card,int round,int elapsed) {
    if(!owns(player,card)) return false;
    seats_[player].owned.erase(card);seats_[player].seen.insert(card);
    if(devOwns(player,card)) devOwned_[player].erase(card);
    Event e={player,round,elapsed,tierOf(card),Lost,0,card,0,0,0};
    events_.push_back(e);
    return true;
}
bool Draft::devGrant(int player,int card,int round,int elapsed,Rules& rules) {
    if (player<0 || tierOf(card)<0 || !rules.roundMask(card) || stageOfRound(round)<0 || owns(player,card))
        return false;
    Event grant={player,round,elapsed,tierOf(card),DevGrant,0,card,0,prizeFor(card,player,rules),0};
    devOwned_[player].insert(card);
    events_.push_back(grant);
    return true;
}
void Draft::rollSchedule(Rules& rules) {
    if (fixture_) {
        std::fill(schedule_, schedule_ + rounds_, 0);
        schedule_[2] = 2;
        return;
    }
    const int mode = rules.randomBelow(-1, 100);
    if (mode >= 88) {
        const int* special = mode < 96 ? skyEvent : silverEvent;
        std::copy(special, special + rounds_, schedule_);
        return;
    }
    do {
        for (int i = 0; i < rounds_; ++i) {
            const int roll = rules.randomBelow(-1, 100);
            schedule_[i] = roll < weights[i][0] ? 0 :
                (roll < weights[i][0] + weights[i][1] ? 1 : 2);
        }
        if (schedule_[0] != 2 && schedule_[1] != 2) schedule_[2] = 2;
    } while (std::equal(schedule_, schedule_ + rounds_, silverEvent) ||
             std::equal(schedule_, schedule_ + rounds_, skyEvent));
}
int Draft::prizeFor(int card, int player, Rules& rules) const {
    return card == pandora ? 1 + rules.randomBelow(player, 6) : 0;
}
std::vector<int> Draft::pool(int player, int round, Rules& rules, bool opening) const {
    const Seat* current = seat(player);
    std::vector<int> cards;
    const int tier=schedule_[round-1];
    int future=0;
    for (int r=round;r<rounds_;++r)
        if (schedule_[r]==tier) future |= 1<<r;
    int futureMasks[LastCardID+1]={}, flexible[3]={};
    bool present[LastCardID+1]={};
    for (int card=1;card<=LastCardID;++card) {
        if(tierOf(card)!=tier) continue;
        int mask=rules.roundMask(card);
        if(rounds_==6) {
            // Legacy campaigns keep their original six turn numbers, including P27 at T110.
            const int modernBits[]={0,1,2,3,5,6};
            int mapped=0;
            for(int i=0;i<6;++i) if(mask&(1<<modernBits[i])) mapped|=1<<i;
            mask=mapped;
        }
        if ((current && current->seen.count(card)) || devOwns(player,card)) continue;
        if (!(mask & (future | (1<<(round-1)))) || !rules.eligible(player,card)) continue;
        // World Congress can ban nuclear weapons before T110. P27 is an
        // additional choice at T110, never the only card saved for it.
        futureMasks[card]=card==nuclearGandhi ? 0 : mask & future;
        if (futureMasks[card]==future) ++flexible[ChmPoolCatalog::draftGroup[card]];
        if ((mask & (1<<(round-1))) &&
            !(fixture_ && round==1 && card!=4 && card!=6 && card!=9 && card!=21)) {
            present[card]=true;
            cards.push_back(card);
        }
    }
    // Protect one card of each group per later round of this tier. This
    // matters especially for the computer's smaller Silver pool. In a nearly
    // exhausted deck first preserve the ability to deal any card each round.
    const int needed=countRounds(future)+(opening ? 3 : 1);
    if (!future || (flexible[1]>=needed && flexible[2]>=needed)) return cards;
    const bool byGroup=flexible[1]+flexible[2]>=needed;
    bool reserved[LastCardID+1]={};
    for (int r=rounds_-1;r>=round;--r) {
        if (!(future & (1<<r))) continue;
        int best[3]={}, bestScore[3]={99,99,99};
        for (int card=1;card<=LastCardID;++card) {
            if (reserved[card] || !(futureMasks[card] & (1<<r))) continue;
            const int group=byGroup ? ChmPoolCatalog::draftGroup[card] : 0;
            if (flexible[group]>=needed) continue;
            // Prefer future-only cards with the fewest eligible rounds.
            const int score=(present[card] ? 10 : 0)+countRounds(futureMasks[card]);
            if (score<bestScore[group]) {best[group]=card;bestScore[group]=score;}
        }
        for(int group=0;group<3;++group)
            if(best[group]) reserved[best[group]]=true;
    }
    std::vector<int> available;
    for (size_t i=0;i<cards.size();++i)
        if (!reserved[cards[i]]) available.push_back(cards[i]);
    // An imported game may already have too few cards for all its rounds.
    // Give the oldest owed round its last legal choice before future rounds.
    if (available.empty() && opening && !cards.empty()) available.push_back(cards[0]);
    return available;
}
void Draft::openTurn(int elapsed, const std::vector<int>& activeMajorSeats, Rules& rules, int newGamePercent) {
    if (!due(elapsed)) return;
    if (!researchPercent_) researchPercent_=newGamePercent;
    if (!opened_) rollSchedule(rules);
    const int round = ++opened_;
    std::vector<int> players(activeMajorSeats);
    std::sort(players.begin(), players.end());
    players.erase(std::unique(players.begin(), players.end()), players.end());
    std::set<std::vector<int> > dealt;
    for (size_t i = 0; i < players.size(); ++i) {
        const int player = players[i];
        if (player < 0) continue;
        const Seat* current=seat(player);
        if (current && current->round>0 && !current->locked) deferred_[player] |= 1 << (round-1);
        else deal(player,round,elapsed,rules,dealt);
    }
}
bool Draft::deal(int player, int round, int elapsed, Rules& rules, std::set<std::vector<int> >& dealt) {
    const std::vector<int> eligible = pool(player, round, rules, true);
    if (eligible.empty()) return false;
    const int count=std::min(3, (int)eligible.size());
    int hand[] = {4,21,9};
    if (!(fixture_ && round==1 && eligible.size()==4)) {
        std::vector<int> available(eligible);
        for (int i=0;i<count;++i) hand[i]=take(available,player,rules);
        if (count==3 && !(fixture_ && round==1)) distinguishHand(hand,eligible,dealt,player,rules);
        // P63 is always offered to Venice in the first prismatic round. Its round mask keeps that round within T0-T25.
        bool firstPrismatic=schedule_[round-1]==2;
        for (int r=1;r<round;++r) if (schedule_[r-1]==2) firstPrismatic=false;
        if (firstPrismatic && std::find(eligible.begin(),eligible.end(),VeniceRepublic)!=eligible.end() &&
            std::find(hand,hand+count,VeniceRepublic)==hand+count)
            hand[rules.randomBelow(player,count)]=VeniceRepublic;
    }
    for (int slot=1;slot<=count;++slot) {
        const int card=hand[slot-1];
        Event event={player,round,elapsed,schedule_[round-1],Deal,slot,card,0,prizeFor(card,player,rules),slot};
        apply(event);
    }
    return true;
}
bool Draft::dealNext(int player,int elapsed,Rules& rules) {
    std::map<int,int>::iterator pending=deferred_.find(player);
    const Seat* current=seat(player);
    if (pending==deferred_.end() || !current || !current->locked) return false;
    for(int round=1;round<=opened_;++round) {
        const int bit=1<<(round-1);
        if (!(pending->second & bit)) continue;
        pending->second &= ~bit;
        std::set<std::vector<int> > dealt;
        for (size_t i=2;i<events_.size();++i) {
            const Event& e=events_[i];
            if(e.round==round && e.action==Deal && e.slot==3) {
                int hand[]={events_[i-2].card,events_[i-1].card,e.card};
                std::sort(hand,hand+3);
                dealt.insert(std::vector<int>(hand,hand+3));
            }
        }
        if (deal(player,round,elapsed,rules,dealt)) {
            if (!pending->second) deferred_.erase(pending);
            return true;
        }
    }
    deferred_.erase(pending);
    return false;
}
void Draft::apply(const Event& event) {
    Seat& state = seats_[event.player];
    if (state.round != event.round) {
        state.round = event.round;
        state.turn = turnOf(event.round);
        state.tier = event.tier;
        state.locked = 0;
        std::fill(state.slots, state.slots + 3, Slot());
    }
    state.revision = event.revision;
    Slot& slot = state.slots[event.slot-1];
    if(event.action==ReplacedOffer) {
        if(event.card) {
            slot.card=event.card;
            slot.prize=event.prize;
            state.seen.insert(event.card);
        } else {
            for(int i=event.slot-1;i<2;++i) state.slots[i]=state.slots[i+1];
            state.slots[2]=Slot();
            if(!state.slots[0].card) state.locked=-1;
        }
    } else if (event.action == Deal || event.action == Reroll) {
        slot.card = event.card;
        slot.prize = event.prize;
        slot.rerolled = event.action == Reroll;
        state.seen.insert(event.card);
    } else {
        state.locked = event.card;
        state.owned.insert(event.card);
    }
    events_.push_back(event);
}
// The first five offers are the three live slots and the two discarded
// cards. Reloads and invalidations can also change slots without spending a
// reroll. The computer makes its three free draws together after validation.
void Draft::balanceLastOffer(std::vector<int>& choices, int player, const Seat& hand, Action priorDraw) const {
    int groups=0;
    for(int i=0;i<3;++i) groups |= ChmPoolCatalog::draftGroup[hand.slots[i].card];
    int discarded=0;
    for(size_t i=events_.size();i>0 && discarded<2 && groups!=3;--i) {
        const Event& e=events_[i-1];
        if(e.player!=player || e.round!=hand.round || e.action!=priorDraw) continue;
        if(e.oldCard>0 && e.oldCard<=LastCardID) groups |= ChmPoolCatalog::draftGroup[e.oldCard];
        ++discarded;
    }
    if(groups==3) return;
    std::vector<int> missing;
    for(size_t i=0;i<choices.size();++i)
        if(!(groups & ChmPoolCatalog::draftGroup[choices[i]])) missing.push_back(choices[i]);
    // A depleted pool must still respect eligibility, no repeats and future rounds.
    if(!missing.empty()) choices.swap(missing);
}
bool Draft::replaceOffer(int player,int slot,int elapsed,Rules& rules,Replacement reason) {
    const Seat* state=seat(player);
    const bool required=reason==InvalidOffer;
    // Remove an illegal offer even if it cannot be replaced. Optional draws
    // keep the slot and protect the fixed opening and later rounds.
    if(!required && fixture_ && state->round==1) return false;
    std::vector<int> choices=pool(player,state->round,rules,required);
    if(!required && choices.empty()) return false;
    if(reason==FinalComputerOffer) balanceLastOffer(choices,player,*state,ReplacedOffer);
    const int card=choices.empty() ? 0 : take(choices,player,rules);
    Event e={player,state->round,elapsed,state->tier,ReplacedOffer,slot,card,state->slots[slot-1].card,
             prizeFor(card,player,rules),state->revision+1};
    apply(e);
    return true;
}
bool Draft::redrawLoadedHand(int player,int elapsed,Rules& rules) {
    const Seat* hand=seat(player);
    if (!hand || hand->locked || hand->turn!=elapsed) return false;
    bool changed=false;
    for(int slot=0;slot<3 && hand->slots[slot].card;++slot) {
        if(!replaceOffer(player,slot+1,elapsed,rules,FreeRedraw)) break;
        changed=true;
    }
    return changed;
}
bool Draft::canReroll(int player, Rules& rules) const {
    const Seat* state=seat(player);
    return state && !state->locked && !pool(player,state->round,rules,false).empty();
}
bool Draft::reroll(int player, int round, int slot, int revision, Rules& rules, int elapsed) {
    const Seat* state = seat(player);
    if (!validRequest(state, round, slot, revision) ||
        state->slots[slot-1].rerolled) return false;
    std::vector<int> choices = pool(player, round, rules, false);
    if (choices.empty()) return false;
    int used=0;
    for(int i=0;i<3;++i) if(state->slots[i].rerolled) ++used;
    if(used==2) balanceLastOffer(choices,player,*state,Reroll);
    const int card = take(choices, player, rules);
    Event event = {player,round,elapsed<0 ? state->turn : elapsed,state->tier,Reroll,slot,card,
                   state->slots[slot-1].card,prizeFor(card,player,rules),revision+1};
    apply(event);
    return true;
}
bool Draft::pick(int player, int round, int slot, int revision, bool automatic, AutoCause cause, int elapsed) {
    const Seat* state = seat(player);
    if (!validRequest(state, round, slot, revision)) return false;
    const Slot& choice = state->slots[slot-1];
    Event event = {player,round,elapsed<0 ? state->turn : elapsed,state->tier,automatic ? Auto : Pick,
                   slot,choice.card,automatic ? cause : 0,choice.prize,revision+1};
    apply(event);
    return true;
}
bool Draft::recordPublicEvent(Action action, int player, int card, int value, int elapsed) {
    if (value < 0 || action < PublicPrize || action > GiftDeclined) return false;
    const int required = action == PublicPrize ? pandora : action == DropWarning ? 88 : 53;
    if (card != required || (action == PublicPrize && (value < 1 || value > 6))) return false;
    for (size_t i=events_.size(); i>0; --i) {
        const Event& prior = events_[i-1];
        if (prior.player != player || prior.card != card) continue;
        if (action == PublicPrize && prior.action == PublicPrize) return false;
        if (prior.action != Pick && prior.action != Auto && prior.action != DevGrant && prior.action != Bonus) continue;
        if (elapsed < prior.turn || (action == PublicPrize && value == prior.prize)) return false;
        Event event = prior;
        event.action = action;
        event.turn = elapsed;
        event.prize = value;
        events_.push_back(event);
        return true;
    }
    return false;
}
void Draft::encode(std::vector<int>& out,int newGamePercent) const {
    out.clear();
    const int version=devOwned_.empty() ? 6 : 7;
    out.push_back(version);
    out.push_back(opened_);
    out.push_back(fixture_ ? 1 : 0);
    out.push_back(rounds_);
    out.insert(out.end(), schedule_, schedule_ + rounds_);
    out.push_back(researchPercent_ ? researchPercent_ : newGamePercent);
    out.push_back((int)deferred_.size());
    for(std::map<int,int>::const_iterator it=deferred_.begin();it!=deferred_.end();++it) {
        out.push_back(it->first);out.push_back(it->second);
    }
    for (size_t i = 0; i < events_.size(); ++i) {
        const Event& e = events_[i];
        const int values[] = {e.player,e.round,e.turn,e.tier,e.action,e.slot,e.card,e.oldCard,e.prize,e.revision};
        out.insert(out.end(),values,values+10);
    }
}
bool Draft::decode(const std::vector<int>& in) {
    if(in.size()<9 || in[0]<1 || in[0]>7) return false;
    const int format=in[0];
    const bool devFormat=format==3 || format==5 || format==7;
    Draft restored;
    restored.rounds_=format>=4 ? in[3] : 6;
    if(restored.rounds_!=6 && restored.rounds_!=RoundCount) return false;
    restored.opened_=in[1];
    if(restored.opened_<0 || restored.opened_>restored.rounds_) return false;
    restored.fixture_=in[2]!=0;
    size_t start=format>=4 ? 4 : 3;
    if(in.size()<start+restored.rounds_) return false;
    for(int i=0;i<restored.rounds_;++i) {
        const int tier=in[start++];
        if(restored.opened_ && (tier<0 || tier>2)) return false;
        restored.schedule_[i]=tier;
    }
    // Earlier packages always used raw Quick turn numbers, including on Marathon.
    // Retain that calendar for the remainder of those games.
    restored.researchPercent_=67;
    if(format>=6) {
        if(start>=in.size() || in[start]<=0) return false;
        restored.researchPercent_=in[start++];
    }
    if(in[0]>=2) {
        if(in.size()<=start) return false;
        const int count=in[start++];
        if(count<0 || (size_t)count>(in.size()-start)/2) return false;
        for(int i=0;i<count;++i) {
            const int player=in[start++],mask=in[start++];
            if(player<0 || mask<=0 || mask>=(1<<restored.opened_)) return false;
            restored.deferred_[player]=mask;
        }
    }
    if((in.size()-start)%10) return false;
    for (size_t i=start; i<in.size(); i+=10) {
        Event e = {in[i],in[i+1],in[i+2],in[i+3],in[i+4],in[i+5],in[i+6],in[i+7],in[i+8],in[i+9]};
        // A hand or public award recorded before a tier change retains its
        // original grade, including a later confirmation of that saved hand.
        const bool historicalTier=e.tier==tierOf(e.card) ||
            (e.tier==0 && (e.card==14 || e.card==16 || e.card==333)) ||
            (e.tier==1 && (e.card==57 || e.card==175 || e.card==486 || e.card==532)) ||
            (e.tier==2 && (e.card==165 || e.card==173 || e.card==176 || e.card==744 || e.card==753));
        if(e.action==DevGrant) {
            if(!devFormat || e.player<0 || stageOfRound(e.round)<0 || tierOf(e.card)<0 ||
               !historicalTier || restored.owns(e.player,e.card)) return false;
            if(format==3) e.round=restored.powerRound(e.round);
            restored.devOwned_[e.player].insert(e.card);
            restored.events_.push_back(e);
            continue;
        }
        if(e.action==Bonus || e.action==Lost) {
            if(e.player<0 || stageOfRound(e.round)<0 || tierOf(e.card)<0 || !historicalTier) return false;
            if(e.action==Lost) {
                if(!restored.removeCard(e.player,e.card,e.round,e.turn)) return false;
            } else {
                if(restored.owns(e.player,e.card)) return false;
                restored.seats_[e.player].owned.insert(e.card);restored.seats_[e.player].seen.insert(e.card);
                restored.events_.push_back(e);
            }
            continue;
        }
        if(e.action==ReplacedOffer) {
            const Seat* active=restored.seat(e.player);
            if(format<4 || !validRequest(active,e.round,e.slot,e.revision-1) ||
               active->slots[e.slot-1].card!=e.oldCard || (e.card && !historicalTier)) return false;
            restored.apply(e);
            continue;
        }
        if (e.action>=PublicPrize) {
            if (!restored.recordPublicEvent((Action)e.action,e.player,e.card,e.prize,e.turn)) return false;
            continue;
        }
        if (e.player<0 || e.round<1 || e.round>restored.opened_ || e.turn<restored.turnOf(e.round) ||
            e.tier!=restored.schedule_[e.round-1] || !historicalTier ||
            e.action<Deal || e.action>Auto || e.slot<1 || e.slot>3) return false;
        restored.apply(e);
    }
    *this = restored;
    return true;
}
}
