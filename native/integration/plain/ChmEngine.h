#pragma once

// A plain Brave New World match has no cards. The match code it shares with
// the CHM build asks these questions, and here the answer is always no.
namespace chm {
struct Slot { bool rerolled; };
struct Seat { int round, revision, locked; Slot slots[3]; };
}

namespace ChmEffects {
struct Owned { int target; };
struct State { const Owned* Find(int, int) const { return 0; } };
}

class ChmEngine
{
public:
    bool receive(int, int, int, int, int, int) { return false; }
    bool delegatesCardActions(int) const { return false; }
    const ChmEngine& draft() const { return *this; }
    const chm::Seat* seat(int) const { return 0; }
    const ChmEffects::State& effects() const { return effects_; }
private:
    ChmEffects::State effects_;
};
