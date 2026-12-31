#include "../native/ChmDraft.h"
#include <cassert>
#include <cmath>
#include <iostream>

namespace {
class TestRules : public chm::Rules {
public:
    unsigned state;
    int rolls;
    bool noMinors, noBarbarians;
    TestRules(unsigned seed) : state(seed), rolls(0), noMinors(false), noBarbarians(false) {}
    int randomBelow(int,int exclusive) {
        assert(exclusive > 0);
        state = 1664525u * state + 1013904223u;
        ++rolls;
        return (state >> 8) % exclusive;
    }
    bool eligible(int player, int card) const {
        if (noMinors && (card == 20 || card == 50 || card == 80)) return false;
        if (noBarbarians && (card == 19 || card == 49 || card == 79)) return false;
        return !(player == 3 && card == 73);
    }
};
// Feed the real scheduler selected percentiles, then read the eight saved tiers
// before dealing any seats. A rejected mixed roll gets a distinct legal retry.
class ScheduleRolls : public chm::Rules {
public:
    ScheduleRolls(int mode,const std::vector<int>& rolls) : calls(0) {
        tape.push_back(mode);
        tape.insert(tape.end(),rolls.begin(),rolls.end());
        const int retry[]={99,99,0,0,0,99,0,99};
        tape.insert(tape.end(),retry,retry+8);
    }
    int randomBelow(int,int exclusive) {
        assert(exclusive==100 && calls<tape.size());
        return tape[calls++];
    }
    bool eligible(int,int) const {return true;}
    std::vector<int> run() {
        chm::Draft d;
        d.openTurn(0,std::vector<int>(),*this);
        std::vector<int> save;d.encode(save);
        return std::vector<int>(save.begin()+4,save.begin()+12);
    }
    size_t calls;
private:
    std::vector<int> tape;
};
void appendedGold() {
    class GoldPool: public TestRules {
    public:
        GoldPool(bool high):TestRules(0),highRoll(high),index(0){}
        bool highRoll;int index;
        bool eligible(int,int card)const{return card==35 || card==36 || card==37 || card==91;}
        int randomBelow(int,int limit) {
            if(limit==100) {const int rolls[]={0,50,99,0,0,0,99,0,99};return rolls[index++];}
            return highRoll ? limit-1 : 0;
        }
    };
    for(int high=0;high<2;++high) {
        GoldPool rules(high!=0);
        chm::Draft d;d.openTurn(0,std::vector<int>(1,0),rules);
        const chm::Seat* hand=d.seat(0);
        assert(hand && hand->tier==1 && chm::tierOf(91)==1 && chm::tierOf(90)==2);
        if(!high) assert(d.reroll(0,1,1,hand->revision,rules));
        assert(hand->slots[0].card==91 && d.pick(0,1,1,hand->revision));
        std::vector<int> save;d.encode(save);chm::Draft loaded;
        assert(loaded.decode(save) && loaded.owns(0,91));
    }
}
void promotedCard() {
    class Single: public TestRules {
    public:
        Single(bool g):TestRules(1),gold(g),calls(0) {}
        bool gold;int calls;
        bool eligible(int,int card)const{return card==16;}
        int randomBelow(int,int n) {
            const int schedule[]={0,50,99,0,0,0,99,0,99};
            return n==100 ? (gold?schedule[calls++]:96) : 0;
        }
    };
    Single silver(false),gold(true);
    const std::vector<int> player(1,0);
    chm::Draft d;d.openTurn(0,player,silver);assert(!d.seat(0));
    d.reset();d.openTurn(0,player,gold);
    assert(chm::tierOf(16)==1 && d.seat(0)->tier==1 && d.seat(0)->slots[0].card==16);
    const int header[]={1,1,0,0,0,2,0,0,0};
    const int offers[][10]={
        {0,1,0,0,chm::Deal,1,4,0,0,1},{0,1,0,0,chm::Deal,2,16,0,0,2},
        {1,1,0,0,chm::Deal,1,6,0,0,1},{1,1,0,0,chm::Reroll,1,16,6,0,2},
        {1,1,0,0,chm::Auto,1,16,chm::AIControlled,0,3}};
    std::vector<int> previous(header,header+9);
    for(size_t i=0;i<sizeof(offers)/sizeof(offers[0]);++i)previous.insert(previous.end(),offers[i],offers[i]+10);
    assert(d.decode(previous) && d.owns(1,16) && d.seat(0)->slots[1].card==16);
    assert(d.pick(0,1,2,2));
    d.encode(previous);chm::Draft reload;assert(reload.decode(previous));
    assert(reload.owns(0,16) && reload.history().back().tier==0);
    std::vector<int> rewritten;reload.encode(rewritten);
    assert(rewritten==previous && d.decode(rewritten));
}
void scheduleDistribution() {
    const int safe[]={99,99,0,0,0,99,0,99};
    const std::vector<int> baseline(safe,safe+8);
    int weights[8][3]={}, representative[8][3]={};
    for(int round=0;round<8;++round) for(int roll=0;roll<100;++roll) {
        std::vector<int> input=baseline;input[round]=roll;
        ScheduleRolls source(0,input);
        const int tier=source.run()[round];
        ++weights[round][tier];representative[round][tier]=roll;
    }
    typedef std::map<std::vector<int>,double> Distribution;
    Distribution totals, mixed;
    int mixedModes=0;
    for(int mode=0;mode<100;++mode) {
        ScheduleRolls source(mode,baseline);
        std::vector<int> output=source.run();
        if(source.calls==1) totals[output]+=0.01;
        else ++mixedModes;
    }
    double acceptedWeight=0;
    for(int combination=0;combination<6561;++combination) {
        std::vector<int> input(8);
        int digits=combination;
        double weight=1;
        for(int round=0;round<8;++round) {
            const int tier=digits%3;digits/=3;
            input[round]=representative[round][tier];
            weight*=weights[round][tier];
        }
        ScheduleRolls source(0,input);
        const std::vector<int> output=source.run();
        if(source.calls!=9) continue;
        mixed[output]+=weight;acceptedWeight+=weight;
    }
    for(Distribution::const_iterator it=mixed.begin();it!=mixed.end();++it)
        totals[it->first]+=mixedModes*it->second/(100*acceptedWeight);
    double third=0,prisms=0,mass=0;
    for(Distribution::const_iterator it=totals.begin();it!=totals.end();++it) {
        const std::vector<int>& tiers=it->first;
        assert(tiers[0]==2 || tiers[1]==2 || tiers[2]==2);
        if(tiers[2]==2) third+=it->second;
        for(int i=0;i<8;++i) if(tiers[i]==2) prisms+=it->second;
        mass+=it->second;
    }
    const int silver[]={0,0,2,0,0,0,0,0};
    assert(totals.size()==4617 && std::fabs(mass-1)<1e-10);
    assert(std::fabs(totals[std::vector<int>(8,2)]-.08)<1e-10);
    assert(std::fabs(totals[std::vector<int>(silver,silver+8)]-.04)<1e-10);
    assert(std::fabs(third-.724476)<.0000005 && std::fabs(prisms-4.25998)<.00001);
    std::cout<<"4617 schedules, T25 prismatic "<<100*third<<"%, mean "<<prisms<<" prismatic rounds.\n";
}
void movedPantheon() {
    class PantheonOnly : public TestRules {
    public:
        PantheonOnly(bool gold):TestRules(1),gold_(gold),index_(0) {}
        bool eligible(int,int card) const {return card==165;}
        int randomBelow(int,int limit) {
            // R1 prismatic, R2 gold: P45 is dealt from R2.
            const int mixed[]={0,99,50,0,0,0,99,0,99};
            return limit==100 ? (gold_ ? mixed[index_++] : 88) : 0;
        }
    private:
        bool gold_;
        int index_;
    };
    PantheonOnly gold(true),prism(false);
    chm::Draft d;
    const std::vector<int> player(1,0);
    d.openTurn(0,player,prism);d.openTurn(10,player,prism);
    assert(!d.seat(0));
    d.reset();d.openTurn(0,player,gold);
    assert(!d.seat(0));
    d.openTurn(10,player,gold);
    assert(d.seat(0) && d.seat(0)->tier==1 && d.seat(0)->slots[0].card==165);

    const int old[]={4,1,0,8,2,2,2,2,2,2,2,2,0,
        0,1,0,2,chm::Deal,1,165,0,0,1,
        1,1,0,2,chm::Deal,1,164,0,0,1,
        1,1,0,2,chm::Reroll,1,165,164,0,2,
        1,1,0,2,chm::Pick,1,165,0,0,3};
    assert(d.decode(std::vector<int>(old,old+sizeof(old)/sizeof(*old))));
    assert(d.owns(1,165) && d.pick(0,1,1,1));
    std::vector<int> saved;
    d.encode(saved);assert(d.decode(saved) && d.owns(0,165) && d.history().back().tier==2);
}
// P54 and P57 moved to Gold. P56 returned to Prismatic after a period in Gold.
void oldPrismaticPicks() {
    assert(chm::tierOf(173)==1 && chm::tierOf(175)==2 && chm::tierOf(176)==1);
    const int moved[]={173,175,176};
    for(int i=0;i<3;++i) {
        const int old[]={4,1,0,8,2,2,2,2,2,2,2,2,0,
            0,1,0,2,chm::Deal,1,moved[i],0,0,1,
            0,1,0,2,chm::Pick,1,moved[i],0,0,2};
        chm::Draft d;
        assert(d.decode(std::vector<int>(old,old+sizeof(old)/sizeof(*old))) && d.owns(0,moved[i]));
        std::vector<int> saved;
        d.encode(saved);assert(d.decode(saved) && d.owns(0,moved[i]) && d.history().back().tier==2);
    }
}
// G86 became silver S125. Gold hands and picks that dealt card 486 still load.
void movedToSilver() {
    assert(chm::tierOf(486)==0);
    const int old[]={4,1,0,8,1,1,1,1,1,1,1,1,0,
        0,1,0,1,chm::Deal,1,486,0,0,1,
        0,1,0,1,chm::Pick,1,486,0,0,2};
    chm::Draft d;
    assert(d.decode(std::vector<int>(old,old+sizeof(old)/sizeof(*old))) && d.owns(0,486));
    std::vector<int> saved;
    d.encode(saved);assert(d.decode(saved) && d.owns(0,486) && d.history().back().tier==1);
}
// Pending offers and confirmed picks keep the tier recorded before a balance change.
void auditTierMoves() {
    assert(chm::tierOf(14)==1 && chm::tierOf(532)==0 && chm::tierOf(744)==1 && chm::tierOf(333)==1 && chm::tierOf(753)==1 && chm::tierOf(261)==1);
    assert(chm::tierOf(57)==2 && chm::tierOf(175)==2);
    TestRules rules(1);
    assert(rules.roundMask(57)==255 && rules.roundMask(175)==112);
    const int moved[]={14,532,744,333,57,175,753,261}, oldTier[]={0,1,2,0,1,1,2,0};
    for(size_t i=0;i<sizeof(moved)/sizeof(*moved);++i) {
        const int t=oldTier[i];
        const int old[]={4,1,0,8,t,t,t,t,t,t,t,t,0,
            0,1,0,t,chm::Deal,1,moved[i],0,0,1,
            1,1,0,t,chm::Deal,1,moved[i],0,0,1,
            1,1,0,t,chm::Pick,1,moved[i],0,0,2};
        chm::Draft d;
        assert(d.decode(std::vector<int>(old,old+sizeof(old)/sizeof(*old))) && d.owns(1,moved[i]));
        assert(d.pick(0,1,1,1));
        std::vector<int> saved;
        d.encode(saved);assert(d.decode(saved) && d.owns(0,moved[i]) && d.history().back().tier==t);
    }
}
void speedCalendars() {
    const int percent[]={67,100,150,300};
    const int expected[][8]={
        {0,10,25,40,60,85,110,130}, {0,15,37,60,90,127,164,194},
        {0,22,56,90,134,190,246,291}, {0,45,112,179,269,381,493,582}};
    const std::vector<int> player(1,0);
    std::vector<int> reference;
    for(int speed=0;speed<4;++speed) {
        chm::Draft d;
        TestRules rules(301);
        std::vector<int> sequence;
        for(int r=0;r<8;++r) {
            const int turn=expected[speed][r];
            assert(d.turnOf(r+1,percent[speed])==turn && d.due(turn) && !d.due(turn-1));
            d.openTurn(turn,player,rules,percent[speed]);
            const chm::Seat* hand=d.seat(0);
            assert(hand && hand->round==r+1 && hand->turn==turn && d.powerRound(r+1)==r+1);
            for(int s=0;s<3;++s) sequence.push_back(hand->slots[s].card);
            // Reconnect with an unselected hand. Its calendar and random stream do not reroll.
            std::vector<int> saved;d.encode(saved);
            chm::Draft joined;assert(joined.decode(saved));
            assert(joined.turnOf(8)==expected[speed][7] && joined.seat(0)->turn==turn);
            assert(joined.pick(0,r+1,1,hand->revision));d=joined;
        }
        if(!speed) reference=sequence;
        else assert(sequence==reference);
    }
    assert(chm::atGameSpeed(-25,150)==-56 && chm::atGameSpeed(0,300)==0);
}
void fixture() {
    TestRules rules(101);
    std::vector<int> players; players.push_back(3); players.push_back(0);
    chm::Draft draft; draft.setFixture(true); draft.openTurn(0, players, rules);
    const chm::Seat* a = draft.seat(0);
    assert(a && a->revision==3 && a->slots[1].card==21 && draft.history()[0].player==0);
    for (int i=0;i<3;++i) assert(a->slots[i].card==draft.seat(3)->slots[i].card);
    assert(!draft.redrawLoadedHand(0,0,rules) && a->revision==3);
    assert(draft.reroll(0,1,1,3,rules) && a->slots[0].card==6);
    const int rolls=rules.rolls;
    assert(!draft.canReroll(0,rules) && !draft.reroll(0,1,3,4,rules));
    assert(a->revision==4 && !a->slots[2].rerolled && a->slots[2].card==9);
    assert(!draft.reroll(0,1,1,4,rules) && !draft.pick(0,1,2,3));
    assert(!draft.pick(0,1,4,4) && rolls==rules.rolls);
    assert(draft.canReroll(3,rules)); // Another player's own first refresh is still available.
    std::vector<int> bytes; draft.encode(bytes);
    chm::Draft restored; assert(restored.decode(bytes)); assert(restored.pick(0,1,2,4));
    assert(!restored.pick(0,1,2,4) && restored.seat(0)->owned.count(21));
    assert(restored.seat(3)->locked==0 && restored.history().back().card==21);
    restored.encode(bytes); assert(draft.decode(bytes)); assert(draft.seat(0)->locked==21);
    bytes[0] = 42; assert(!draft.decode(bytes) && draft.seat(0)->locked==21);
}
class CollisionRules : public chm::Rules {
public:
    CollisionRules() : draws(0), scheduleRoll(0) {}
    int randomBelow(int,int exclusive) {
        if (exclusive==100) return scheduleRoll++ < 2 ? 0 : 99; // Only T0 is silver.
        // Seat 1 initially gets the same triple as seat 0 in a different order.
        return draws++==3 ? 2 : 0;
    }
    int roundMask(int card) const {return 255;} // synthetic four-card geometry
    bool eligible(int player,int card) const {
        return card>=4 && card<=(player==4 ? 6 : 7);
    }
private:
    int draws, scheduleRoll;
};
void distinctInitialHands() {
    CollisionRules rules;
    chm::Draft draft;
    std::vector<int> seats;
    for (int p=0;p<5;++p) seats.push_back(p);
    draft.openTurn(0,seats,rules);
    std::set<std::set<int> > seen;
    for (int p=0;p<5;++p) {
        std::set<int> hand;
        for (int slot=0;slot<3;++slot) {
            const int card=draft.seat(p)->slots[slot].card;
            assert(rules.eligible(p,card) && hand.insert(card).second);
        }
        // Four possible triples, then a fifth player eligible for only 4/5/6.
        assert(seen.insert(hand).second==(p<4));
        if (p==4) assert(*hand.begin()==4 && *hand.rbegin()==6);
    }
}
void sixOfferGroups() {
    class Script : public TestRules {
    public:
        Script(const char* draws,bool both) : TestRules(1), draws(draws), both(both) {}
        const char* draws;
        bool both;
        int roundMask(int) const {return 1;}
        bool eligible(int,int c) const {
            // Six development cards at the low end, six military or diplomacy cards at the high end.
            return (c>=1 && c<=3) || (c>=6 && c<=8) || (both && c>=279 && c<=285 && c!=283);
        }
        int randomBelow(int player,int limit) {
            if(player<0) return 96; // Silver opening
            return *draws++=='H' ? limit-1 : 0;
        }
    };
    const struct {const char* draws; bool both; int lastGroup;} cases[]={
        {"LLLLLL",true,2}, {"HHHHHH",true,1},
        {"LLHLLL",true,1}, // The original third card counts even after it was discarded.
        {"LLLLLL",false,1} // No legal alternative, keep the sixth offer.
    };
    for(size_t i=0;i<sizeof(cases)/sizeof(*cases);++i) {
        Script rules(cases[i].draws,cases[i].both);
        chm::Draft d,joined;
        d.openTurn(0,std::vector<int>(1,0),rules);
        for(int slot=3;slot>=2;--slot)
            assert(d.reroll(0,1,slot,d.seat(0)->revision,rules));
        for(int j=0;j<5;++j)
            assert(ChmPoolCatalog::draftGroup[d.history()[j].card]==(cases[i].draws[j]=='H' ? 2 : 1));
        std::vector<int> saved; d.encode(saved); assert(joined.decode(saved));
        assert(joined.reroll(0,1,1,joined.seat(0)->revision,rules));
        assert(joined.seat(0)->seen.size()==6);
        assert(ChmPoolCatalog::draftGroup[joined.seat(0)->slots[0].card]==cases[i].lastGroup);
    }
}
void fullGame(unsigned seed) {
    const int turns[]={0,10,25,40,60,85,110,130};
    std::vector<int> players; players.push_back(3); players.push_back(1);
    chm::Draft original,copy;
    TestRules rules(seed); rules.noBarbarians=rules.noMinors=true;
    bool earlyPrism=false;
    std::set<int> allSeen[2];
    for(int r=0;r<8;++r) {
        original.openTurn(turns[r],players,rules);
        const int afterDeal=rules.rolls;
        original.openTurn(turns[r],players,rules);
        assert(rules.rolls==afterDeal);
        for(size_t p=0;p<players.size();++p) {
            int id=players[p]; const chm::Seat& seat=*original.seat(id);
            assert(seat.round==r+1 && seat.tier==original.seat(1)->tier);
            if(r<3 && seat.tier==2) earlyPrism=true;
            int count=0;
            while(count<3 && seat.slots[count].card) ++count;
            assert(count>=1);
            int groups=0,offers=count;
            for(int slot=0;slot<count;++slot) {
                int card=seat.slots[slot].card;
                groups|=ChmPoolCatalog::draftGroup[card];
                assert(allSeen[p].insert(card).second && !seat.owned.count(card));
                assert(rules.eligible(id,card) && (rules.roundMask(card)&(1<<r)));
            }
            std::vector<int> saved; original.encode(saved); assert(copy.decode(saved));
            TestRules resumed=rules;
            for(int slot=1;slot<=count;++slot) {
                int rev=seat.revision;
                const bool possible=original.canReroll(id,rules);
                const int rollCount=rules.rolls;
                assert(original.reroll(id,r+1,slot,rev,rules)==possible);
                assert(copy.reroll(id,r+1,slot,rev,resumed)==possible);
                if (!possible) {
                    assert(seat.revision==rev && !seat.slots[slot-1].rerolled && rules.rolls==rollCount);
                    continue;
                }
                int card=seat.slots[slot-1].card;
                ++offers; groups|=ChmPoolCatalog::draftGroup[card];
                assert(copy.seat(id)->slots[slot-1].card==card && allSeen[p].insert(card).second);
                assert(copy.seat(id)->slots[slot-1].prize==seat.slots[slot-1].prize);
            }
            assert(offers==6 && groups==3);
            assert(seat.seen==allSeen[p]);
            assert(original.pick(id,r+1,count>1 ? 2 : 1,seat.revision));
        }
    }
    assert(earlyPrism && original.seat(1)->owned.size()==8);
}
void laterPublicEvents() {
    const int turns[]={0,10,25,40,60,85,110,130};
    bool box=false,drop=false,gift=false;
    for(unsigned seed=1; !(box && drop && gift) && seed<=200; ++seed) {
        TestRules rules(seed);
        chm::Draft draft;
        const std::vector<int> players(1,0);
        for(int r=0;r<8;++r) {
            draft.openTurn(turns[r],players,rules);
            const chm::Seat* seat=draft.seat(0);
            int slot=0;
            for(int i=0;i<3;++i) if(seat->slots[i].card==53 || seat->slots[i].card==56 || seat->slots[i].card==88) slot=i;
            assert(draft.pick(0,r+1,slot+1,seat->revision));
        }
        for(int i=0;i<3;++i) {
            const int ids[]={53,56,88};
            const int card=ids[i];
            if(!draft.seat(0)->owned.count(card)) continue;
            if(card==56) {
                int original=0;
                for(size_t j=0;j<draft.history().size();++j)
                    if(draft.history()[j].card==56 && draft.history()[j].action==chm::Pick) original=draft.history()[j].prize;
                assert(!draft.recordPublicEvent(chm::PublicPrize,0,56,original,133));
                assert(draft.recordPublicEvent(chm::PublicPrize,0,56,original%3+1,133));
                assert(!draft.recordPublicEvent(chm::PublicPrize,0,56,original%3+1,133));
                box=true;
            } else if(card==53) {
                assert(draft.recordPublicEvent(chm::GiftSent,0,53,2,134));
                assert(draft.recordPublicEvent(chm::GiftAccepted,0,53,2,135));gift=true;
            } else {
                assert(draft.recordPublicEvent(chm::DropWarning,0,88,4321,136));drop=true;
            }
            std::vector<int> input,reencoded;
            draft.encode(input);
            chm::Draft restored;assert(restored.decode(input));restored.encode(reencoded);
            assert(input==reencoded && restored.seat(0)->round==8 && restored.seat(0)->owned.size()==8);
        }
    }
    assert(box && drop && gift);
}

void overdueHands() {
    const int turns[]={0,10,25,40,60,85,110,130};
    std::vector<int> players; players.push_back(0); players.push_back(1);
    TestRules rules(7723);
    chm::Draft draft;
    std::set<int> peerHands[8];
    draft.openTurn(0,players,rules);
    assert(draft.reroll(0,1,1,3,rules));
    const chm::Seat first=*draft.seat(0);
    for(int r=0;r<8;++r) {
        if(r>0) draft.openTurn(turns[r],players,rules);
        const chm::Seat& peer=*draft.seat(1);
        assert(peer.round==r+1);
        for(int s=0;s<3;++s) peerHands[r].insert(peer.slots[s].card);
        assert(draft.pick(1,r+1,2,peer.revision));
        const chm::Seat& waiting=*draft.seat(0);
        assert(waiting.round==1 && waiting.locked==0 && waiting.revision==first.revision);
        for(int s=0;s<3;++s) {
            assert(waiting.slots[s].card==first.slots[s].card);
            assert(waiting.slots[s].prize==first.slots[s].prize);
            assert(waiting.slots[s].rerolled==first.slots[s].rerolled);
        }
    }
    std::vector<int> saved;
    draft.encode(saved);
    chm::Draft restored;
    assert(restored.decode(saved));
    TestRules resumed=rules;
    const int claimTurn=131;
    assert(!draft.reroll(0,1,1,first.revision,rules,claimTurn)); // used before the timer
    assert(!restored.reroll(0,1,1,first.revision,resumed,claimTurn));
    assert(draft.reroll(0,1,2,first.revision,rules,claimTurn));
    assert(restored.reroll(0,1,2,first.revision,resumed,claimTurn));
    assert(draft.history().back().turn==claimTurn);
    std::set<int> claimed;
    for(int r=0;r<8;++r) {
        const chm::Seat hand=*draft.seat(0);
        assert(hand.round==r+1 && hand.turn==turns[r] && hand.locked==0);
        std::set<int> cards;
        for(int s=0;s<3;++s) {
            const int card=hand.slots[s].card;
            assert(!claimed.count(card) && (rules.roundMask(card)&(1<<r)));
            assert(chm::tierOf(card)==chm::tierOf(*peerHands[r].begin()));
            assert(cards.insert(card).second && restored.seat(0)->slots[s].card==card);
        }
        if(r>0) assert(cards!=peerHands[r]);
        assert(draft.pick(0,r+1,1,hand.revision,false,chm::Unspecified,claimTurn));
        assert(restored.pick(0,r+1,1,hand.revision,false,chm::Unspecified,claimTurn));
        assert(draft.history().back().turn==claimTurn && claimed.insert(hand.slots[0].card).second);
        assert(!draft.pick(0,r+1,1,hand.revision,false,chm::Unspecified,claimTurn));
        assert(draft.dealNext(0,claimTurn,rules)==(r<7));
        assert(restored.dealNext(0,claimTurn,resumed)==(r<7));
        if(r<7) assert(!draft.pick(0,r+1,1,hand.revision,false,chm::Unspecified,claimTurn));
        std::vector<int> a,b;
        draft.encode(a);restored.encode(b);
        assert(a==b && restored.decode(b)); // reconnect also between consecutive overdue choices
    }
    assert(draft.seat(0)->owned.size()==8 && draft.seat(1)->owned.size()==8);
}

void returningCards() {
    // Nine Silver cards for seven Silver rounds. New ones come first, then those passed over in earlier rounds.
    class FewRules : public TestRules {
    public:
        FewRules(unsigned seed):TestRules(seed) {}
        int randomBelow(int player,int limit) {return player<0 ? 99 : TestRules::randomBelow(player,limit);}
        int roundMask(int) const {return 255;}
        bool eligible(int,int c) const {return (c>=2 && c<=10) || (c>=64 && c<=72);}
    };
    const int turns[]={0,10,25,40,60,85,110,130};
    int returned=0;
    for(unsigned seed=1;seed<=300;++seed) {
        FewRules rules(seed);
        chm::Draft d;
        std::set<int> passed,gone;
        for(int round=1;round<=8;++round) {
            std::set<int> now;
            d.openTurn(turns[round-1],std::vector<int>(1,0),rules);
            const chm::Seat* hand=d.seat(0);
            assert(hand->round==round);
            const bool silver=hand->tier==0;
            // A card may appear if it is new, or if no new one was left.
            class Check {
            public:
                static bool allowed(int card,const std::set<int>& passed,const std::set<int>& gone,const std::set<int>& now) {
                    if(gone.count(card) || now.count(card)) return false;
                    if(!passed.count(card)) return true;
                    for(int c=2;c<=10;++c) if(!passed.count(c) && !gone.count(c) && !now.count(c)) return false;
                    return true;
                }
            };
            for(int slot=0;slot<3 && silver;++slot) {
                const int card=hand->slots[slot].card;
                // Six picks and a removed card leave two for the last round.
                if(!card) {assert(round==8 && slot==2);continue;}
                assert(now.count(card)==0 && gone.count(card)==0);
                returned+=passed.count(card)!=0;
                now.insert(card);
            }
            if(silver) {
                int fresh=0,left=0,shown=0;
                for(int c=2;c<=10;++c) if(!gone.count(c)) {++left;if(!passed.count(c)) {++fresh;shown+=now.count(c)!=0;}}
                assert((int)now.size()==std::min(3,left) && shown==std::min(3,fresh));
            }
            if(round==5) {
                const int card=d.bonus(0,0,round,turns[round-1],rules);
                assert(card && Check::allowed(card,passed,gone,now));
                assert(d.removeCard(0,card,round,turns[round-1]));
                gone.insert(card); // A removed card doesn't return.
            }
            for(int slot=1;slot<=3 && silver && hand->slots[slot-1].card;++slot) {
                const bool possible=d.canReroll(0,rules);
                assert(d.reroll(0,round,slot,hand->revision,rules)==possible);
                if(!possible) break;
                const int card=hand->slots[slot-1].card;
                assert(Check::allowed(card,passed,gone,now));
                now.insert(card);
            }
            const int picked=hand->slots[0].card;
            assert(d.pick(0,round,1,hand->revision));
            passed.insert(now.begin(),now.end());
            if(silver) {passed.erase(picked);gone.insert(picked);}
            std::vector<int> saved,again;
            d.encode(saved);assert(d.decode(saved));d.encode(again);assert(saved==again);
        }
        assert(gone.size()==8);
    }
    assert(returned);
}

void unavailableWorldWonder() {
    class WonderRules : public TestRules {
    public:
        WonderRules():TestRules(90),fallback(true) {}
        bool fallback;
        int randomBelow(int,int limit) {return limit==100 ? 88 : 0;}
        int roundMask(int) const {return 1;}
        bool eligible(int,int c) const {return c==162 || (fallback && c==179);}
    } rules;
    chm::Draft d;
    d.openTurn(0,std::vector<int>(1,0),rules);
    const chm::Seat* hand=d.seat(0);
    assert(hand->slots[0].card==162 && hand->slots[1].card==179);
    rules.fallback=false;
    d.replaceOffer(0,1,0,rules,chm::InvalidOffer);
    assert(hand->slots[0].card==179 && !hand->slots[1].card && !hand->locked);
    assert(!d.pick(0,1,1,2));
    d.replaceOffer(0,1,0,rules,chm::InvalidOffer);
    assert(hand->locked==-1 && !d.canReroll(0,rules));
    std::vector<int> bytes;d.encode(bytes);
    chm::Draft copy;assert(copy.decode(bytes) && copy.seat(0)->locked==-1);
}

void venicePrismaticHand() {
    // P63 joins Venice's first prismatic hand even when the draw passes it by.
    class VeniceRules : public TestRules {
    public:
        VeniceRules():TestRules(91) {}
        int randomBelow(int,int limit) {return limit==100 ? 88 : limit-1;}
        int roundMask(int c) const {return c==663 ? 7 : 255;}
        bool eligible(int,int c) const {return c==663 || (c>=672 && c<=691);}
    } rules;
    chm::Draft d;
    d.openTurn(0,std::vector<int>(1,0),rules);
    const chm::Seat* hand=d.seat(0);
    assert(hand->round==1 && hand->slots[2].card==663);
    assert(hand->slots[0].card!=663 && hand->slots[1].card!=663);
}

void civilizationHands() {
    // Whatever the schedule, a civilization's own card is in the first hand of its tier and rounds, and only there.
    class CivRules : public TestRules {
    public:
        CivRules(unsigned seed,int c):TestRules(seed),own(c) {}
        int own;
        bool eligible(int player,int card) const {
            const ChmPoolCatalog::Card* c=ChmPoolCatalog::find(card);
            return card==own ? player==0 : !(c && c->civ[0]);
        }
    };
    const int turns[]={0,10,25,40,60,85,110,130}, games=400;
    std::set<std::string> civs;
    std::cout<<"Own card offered in";
    for(int i=0;i<ChmPoolCatalog::Count;++i) {
        const ChmPoolCatalog::Card& own=ChmPoolCatalog::cards[i];
        if(!own.civ[0]) continue;
        assert(civs.insert(own.civ).second); // The deal makes room for one card.
        int offered=0;
        for(int game=0;game<games;++game) {
            CivRules rules(7919*game+own.id,own.id);
            chm::Draft d;
            const int seats[]={0,1};
            bool seen=false;
            for(int round=1;round<=8;++round) {
                d.openTurn(turns[round-1],std::vector<int>(seats,seats+2),rules);
                const chm::Seat* hand=d.seat(0);
                int found=0;
                for(int s=0;s<3;++s) {
                    found+=hand->slots[s].card==own.id;
                    assert(d.seat(1)->slots[s].card!=own.id);
                }
                const bool first=!seen && hand->tier==own.tier && (own.mask&(1<<(round-1)));
                assert(hand->round==round && found==(first ? 1 : 0));
                assert(hand->slots[0].card!=hand->slots[1].card && hand->slots[1].card!=hand->slots[2].card && hand->slots[0].card!=hand->slots[2].card);
                seen=seen || first;
                for(int player=0;player<2;++player) assert(d.pick(player,round,1,d.seat(player)->revision));
            }
            offered+=seen;
        }
        std::cout<<" "<<(own.civ+13)<<" "<<offered*100/games<<"%";
    }
    std::cout<<" of matches.\n";
}

void importOldSeenCards() {
    // The old first round returned discarded S04 on another slot. S04 also
    // appeared in its second round. Preserve those actual offers on import.
    const int header[]={1,2,0,0,0,0,2,2,2};
    const int oldEvents[][10]={
        {0,1,0,0,chm::Deal,1,4,0,0,1}, {0,1,0,0,chm::Deal,2,5,0,0,2},
        {0,1,0,0,chm::Deal,3,6,0,0,3}, {0,1,0,0,chm::Reroll,1,7,4,0,4},
        {0,1,0,0,chm::Reroll,3,4,6,0,5}, {0,1,0,0,chm::Pick,2,5,0,0,6},
        {0,2,10,0,chm::Deal,1,4,0,0,1},{0,2,10,0,chm::Deal,2,8,0,0,2},
        {0,2,10,0,chm::Deal,3,9,0,0,3}
    };
    std::vector<int> saved(header,header+9);
    for(size_t i=0;i<sizeof(oldEvents)/sizeof(oldEvents[0]);++i)
        saved.insert(saved.end(),oldEvents[i],oldEvents[i]+10);
    chm::Draft d;
    assert(d.decode(saved));
    std::vector<int> same;d.encode(same);assert(d.decode(same) && d.turnOf(4)==50 && d.powerRound(4)==5);
    assert(d.seat(0)->seen.size()==6 && d.seat(0)->slots[0].card==4);
    TestRules source(17);
    const std::set<int> old=d.seat(0)->seen;
    assert(d.reroll(0,2,1,3,source) && !old.count(d.seat(0)->slots[0].card));
    // Queue the next round; after import, every newly generated candidate
    // excludes both old discarded cards and old unselected initial offers.
    const std::vector<int> one(1,0);
    d.openTurn(25,one,source);
    const std::set<int> before=d.seat(0)->seen;
    assert(d.pick(0,2,1,4,false,chm::Unspecified,26) && d.dealNext(0,26,source));
    for (int k=0;k<3;++k) assert(!before.count(d.seat(0)->slots[k].card));
    // Reuse the imported first two rounds in a nearly empty eligible pool.
    class Limited : public TestRules {
    public:
        Limited():TestRules(19) {}
        bool eligible(int,int c) const {return (c>=4 && c<=9) || (c>=64 && c<=72);}
    } limited;
    assert(d.decode(saved));
    // No new card is left, so the two passed over in round one return. The third slot has nothing to change to.
    assert(d.redrawLoadedHand(0,10,limited));
    const chm::Slot* slots=d.seat(0)->slots;
    assert(slots[0].card+slots[1].card==6+7 && slots[0].card!=slots[1].card && slots[2].card==9);
    assert(!d.canReroll(0,limited));
    class OneSpare : public TestRules {
    public:
        OneSpare():TestRules(19) {}
        bool eligible(int,int c) const {return c==10;}
        int roundMask(int c) const {return c==10 ? 2 : 0;}
    } spare;
    assert(d.decode(saved));
    assert(d.redrawLoadedHand(0,10,spare));
    assert(d.seat(0)->slots[0].card==10 && d.seat(0)->slots[1].card==8 && d.seat(0)->slots[2].card==9);
    assert(d.decode(saved));
    d.openTurn(25,one,limited);d.openTurn(50,one,limited);
    assert(d.pick(0,2,2,3,false,chm::Unspecified,51));
    // The owed silver round has only returning cards. The prismatic hand follows.
    assert(d.dealNext(0,51,limited) && d.seat(0)->round==3);
    for(int k=0;k<3;++k) {
        const int card=d.seat(0)->slots[k].card;
        assert(card==4 || card==6 || card==7 || card==9);
    }
    assert(d.pick(0,3,1,3,false,chm::Unspecified,51));
    assert(d.dealNext(0,51,limited) && d.seat(0)->round==4 && d.seat(0)->slots[0].card>=64);
    d.encode(saved);chm::Draft reload;assert(reload.decode(saved));
    assert(reload.seat(0)->seen==d.seat(0)->seen);
}
}
static void randomRewardsSurviveReload() {
    chm::Draft game;
    TestRules rules(81);
    game.openTurn(0,std::vector<int>(1,0),rules);
    const chm::Seat* hand=game.seat(0);
    std::set<int> offered=hand->seen;
    const int a=game.bonus(0,1,1,0,rules),b=game.bonus(0,2,1,0,rules);
    assert(a && b && !offered.count(a) && !offered.count(b));
    assert(game.removeCard(0,b,1,0) && !game.owns(0,b));
    assert(!hand->locked && hand->revision==3);
    std::vector<int> saved;game.encode(saved);
    chm::Draft read;assert(read.decode(saved));
    assert(read.owns(0,a) && !read.owns(0,b) && read.seat(0)->seen.count(b));
    assert(read.pick(0,1,2,3));
}
static void computerCardPool() {
    assert(chm::allowedForAI(557) && chm::allowedForAI(558) && chm::allowedForAI(754));
    assert(chm::allowedForAI(559) && chm::tierOf(559)==1 && ChmPoolCatalog::find(559)->mask==63);
    assert(chm::allowedForAI(562) && chm::tierOf(562)==1 && ChmPoolCatalog::find(562)->mask==255);
    class ComputerRules : public TestRules {
    public:
        ComputerRules(unsigned seed,int mode) : TestRules(seed), firstRoll(mode==100 ? 0 : mode), goldRun(mode==100 ? 8 : 0) {
            noMinors=true;
            noBarbarians=true;
        }
        int firstRoll;
        int goldRun;
        int randomBelow(int player,int limit) {
            if(firstRoll>=0) {int value=firstRoll;firstRoll=-1;return value;}
            // Stress gold with the longest possible run after the guaranteed prismatic.
            if(goldRun>0) {assert(limit==100);return goldRun--==8 ? 99 : 32;}
            return TestRules::randomBelow(player,limit);
        }
        bool eligible(int player,int card) const {
            // Exclude conditional terrain, civilization, religion and spy offers together.
            if(player==1 && (card==57 || card==72 || card==73 || card==92 || card==93 ||
               card==123 || card==143 || card==146 || card==149 || card==156 || card==326 ||
               card==530 || card==531 || card==562)) return false;
            return (player!=1 || chm::allowedForAI(card)) && TestRules::eligible(player,card);
        }
    };
    const int excluded[]={34,69,77,88,266,267,268,475,482,486,498,664,666,667,670,686,725};
    for(size_t i=0;i<sizeof(excluded)/sizeof(*excluded);++i) assert(!chm::allowedForAI(excluded[i]));
    const int turns[]={0,10,25,40,60,85,110,130};
    for(int mode=0;mode<=100;++mode) {
        ComputerRules rules(101+mode,mode);
        chm::Draft draft;
        std::vector<int> seats;seats.push_back(0);seats.push_back(1);
        std::set<int> seen;
        for(int r=0;r<8;++r) {
            draft.openTurn(turns[r],seats,rules);
            const chm::Seat* hand=draft.seat(1);
            assert(hand && hand->round==r+1);
            if(mode==100) assert(hand->tier==(r==0 ? 2 : 1));
            int groups=0;
            for(int i=0;i<3;++i) {
                int card=hand->slots[i].card;
                assert(card && chm::allowedForAI(card) && seen.insert(card).second);
                groups|=ChmPoolCatalog::draftGroup[card];
            }
            // The AI keeps its best card and may replace the same slot three times.
            const int slot=2;
            for(int i=0;i<3;++i) {
                assert(draft.replaceOffer(1,slot,turns[r],rules,i==2 ? chm::FinalComputerOffer : chm::FreeRedraw));
                int card=hand->slots[slot-1].card;
                assert(card && chm::allowedForAI(card) && seen.insert(card).second);
                groups|=ChmPoolCatalog::draftGroup[card];
            }
            // Eight Silver rounds can use up one group. Then there is nothing of it left to offer.
            bool left=false;
            for(int id=1;id<=ChmPoolCatalog::LastID;++id)
                if(!(groups&ChmPoolCatalog::draftGroup[id]) && ChmPoolCatalog::draftGroup[id] && chm::tierOf(id)==hand->tier &&
                   (rules.roundMask(id)&(1<<r)) && rules.eligible(1,id) && !seen.count(id)) left=true;
            assert(groups==3 || !left);
            for(int i=0;i<3;++i) assert(!hand->slots[i].rerolled);
            const std::vector<int> bonuses=draft.bonusPool(1,hand->tier,r+1,rules);
            for(size_t i=0;i<bonuses.size();++i) assert(chm::allowedForAI(bonuses[i]));
            assert(draft.pick(1,r+1,1,hand->revision,true,chm::AIControlled,turns[r]));
            const chm::Seat* human=draft.seat(0);
            assert(draft.pick(0,r+1,1,human->revision,false,chm::Unspecified,turns[r]));
        }
    }
}

int main() {
    TestRules impi(1);
    assert(impi.roundMask(30)==248 && impi.roundMask(81)==248); // S30 and P21 start in round four.
    assert(impi.roundMask(739)==252); // P141 starts in the third round.
    assert(chm::tierOf(133)==1 && impi.roundMask(133)==124 && !impi.roundMask(750));
    sixOfferGroups();
    computerCardPool();
    randomRewardsSurviveReload();
    scheduleDistribution();
    appendedGold();
    promotedCard();
    movedPantheon();
    oldPrismaticPicks();
    movedToSilver();
    auditTierMoves();
    speedCalendars();
    fixture();
    distinctInitialHands();
    laterPublicEvents();
    overdueHands();
    importOldSeenCards();
    returningCards();
    unavailableWorldWonder();
    venicePrismaticHand();
    civilizationHands();
    for(unsigned i=1;i<=1200;++i) fullGame(i);
    std::cout << "Draft fixture and 1,200 complete two-seat schedules passed.\n";
}
