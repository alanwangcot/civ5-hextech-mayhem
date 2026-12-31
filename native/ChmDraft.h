#pragma once

#include "pool/CHMPoolCatalog.h"
#include <map>
#include <set>
#include <vector>

namespace chm {

enum { LastCardID = ChmPoolCatalog::LastID, RoundCount = 8 };
enum Action { Deal, Reroll, Pick, Auto, PublicPrize, DropWarning, GiftSent, GiftAccepted, GiftDeclined, DevGrant, ReplacedOffer, Bonus, Lost };
enum Replacement { InvalidOffer, FreeRedraw, FinalComputerOffer };
enum AutoCause { Unspecified, AIControlled, ForcedEnd };
int tierOf(int card);
const char* aiFlavor(int card);
inline bool allowedForAI(int card) { return aiFlavor(card) != 0; }
int stageOfRound(int round);
int atGameSpeed(int quick, int researchPercent);
bool developerBuild();

struct Rules {
    virtual ~Rules() {}
    // Draws for one seat's offers come from that seat's own stream, so commands
    // from different seats give the same results in any order. -1 is the
    // game-wide schedule, rolled once when the game starts.
    virtual int randomBelow(int player, int exclusive) = 0;
    virtual bool eligible(int player, int card) const = 0;
    virtual bool terrainMatch(int, int) const { return false; }
    virtual int roundMask(int card) const;
};

struct Slot {
    Slot() : card(0), prize(0), rerolled(false) {}
    int card, prize;
    bool rerolled;
};

struct Seat {
    Seat() : round(0), turn(0), tier(0), revision(0), locked(0) {}
    int round, turn, tier, revision, locked;
    Slot slots[3];
    std::set<int> seen, owned;
};

struct Event {
    int player, round, turn, tier, action, slot, card, oldCard, prize, revision;
};

class Draft {
public:
    Draft() { reset(); }
    void reset();
    void setFixture(bool on);
    bool due(int elapsed) const;
    int powerRound(int round) const;
    int roundCount() const { return rounds_; }
    int turnOf(int round, int newGamePercent = 67) const;
    void openTurn(int elapsed, const std::vector<int>& activeMajorSeats, Rules& rules, int newGamePercent = 67);
    bool replaceOffer(int player,int slot,int elapsed,Rules& rules,Replacement reason);
    bool redrawLoadedHand(int player,int elapsed,Rules& rules);
    bool canReroll(int player, Rules& rules) const;
    bool reroll(int player, int round, int slot, int revision, Rules& rules, int elapsed = -1);
    bool pick(int player, int round, int slot, int revision, bool automatic = false,
              AutoCause cause = Unspecified, int elapsed = -1);
    bool dealNext(int player, int elapsed, Rules& rules);
    bool devGrant(int player, int card, int round, int elapsed, Rules& rules);
    std::vector<int> bonusPool(int player,int tier,int round,Rules& rules) const;
    int bonus(int player,int tier,int round,int elapsed,Rules& rules);
    bool removeCard(int player,int card,int round,int elapsed);
    bool devOwns(int player, int card) const;
    bool owns(int player, int card) const;
    bool recordPublicEvent(Action action, int player, int card, int value, int elapsed);
    const Seat* seat(int player) const;
    const std::vector<Event>& history() const { return events_; }
    void encode(std::vector<int>& out, int newGamePercent = 67) const;
    bool decode(const std::vector<int>& in);
private:
    void rollSchedule(Rules& rules);
    void apply(const Event& event);
    void balanceLastOffer(std::vector<int>& choices, int player, const Seat& hand, Action priorDraw) const;
    int prizeFor(int card, int player, Rules& rules) const;
    enum Source { NewHand, Redraw, Award };
    int maskRound(int round) const;
    std::vector<int> pool(int player,int tier,int round,Rules& rules,Source source,bool returning) const;
    std::vector<int> choices(int player,int tier,int round,Rules& rules,Source source) const;
    std::vector<int> redraws(int player,Rules& rules) const;
    bool deal(int player, int round, int elapsed, Rules& rules, std::set<std::vector<int> >& dealt);
    std::map<int, Seat> seats_;
    std::map<int,int> deferred_;
    std::map<int,std::set<int> > devOwned_;
    std::vector<Event> events_;
    int schedule_[RoundCount], opened_, rounds_, researchPercent_;
    bool fixture_;
};

}
