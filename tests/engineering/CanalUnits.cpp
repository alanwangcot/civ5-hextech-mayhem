// Compile against the staged CanalUnits.cpp with its SDK includes removed.
#include <algorithm>
#include <cassert>
#include <cstdlib>
#include <iostream>
#include <vector>

using TeamTypes = int;
enum { NO_TEAM = -1, DOMAIN_SEA, DOMAIN_LAND, DOMAIN_AIR, ACTIVITY_AWAKE, PUF_isEnemy };
struct CvPlot;
using CvCity = CvPlot;
struct CvUnit;
using IDInfo = CvUnit*;
static CvUnit* getUnit(IDInfo unit) { return unit; }
static int plotDistance(int x, int, int xx, int) { return std::abs(x - xx); }

struct CvUnit {
    enum { MOVEFLAG_DESTINATION = 4 };
    CvPlot* tile = nullptr;
    CvUnit* cargo = nullptr;
    int domain = DOMAIN_SEA;
    bool armed = false, trade = false, carried = false, ahoy = false, cleared = false, awake = false;
    int getDomainType() const { return domain; }
    bool isTrade() const { return trade; }
    bool isCargo() const { return carried; }
    IDInfo GetIDInfo() { return this; }
    int getTeam() const { return 0; }
    int getOwner() const { return 0; }
    bool isBarbarian() const { return false; }
    bool canEnterTerritory(int team, bool, bool, bool) const { return team != 1; }
    bool isEnemy(int team, const CvPlot*) const { return team == 2; }
    bool canMoveInto(const CvPlot&, int) const;
    bool isDelayedDeath() const { return false; }
    bool isInCombat() const { return false; }
    CvPlot* plot() const { return tile; }
    void setXY(int, int);
    void ClearMissionQueue() { cleared = true; }
    void SetActivityType(int activity) { awake = activity == ACTIVITY_AWAKE; }
};

struct CvPlot {
    int x = 0, team = NO_TEAM;
    bool water = false, canal = false, city = false, coast = false, land = false;
    bool revealed = true, blocked = false, foe = false;
    std::vector<CvUnit*> units;
    int getX() const { return x; }
    int getY() const { return 0; }
    int getTeam() const { return team; }
    bool isRevealed(int) const { return revealed; }
    bool isMountain() const { return false; }
    const CvCity* getPlotCity() const { return city ? this : nullptr; }
    bool isCoastal() const { return coast || water; }
    bool isValidDomainForLocation(const CvUnit& u) const {
        // BNW accepts any city here, including a newly inland one.
        return city || water || canal || (u.armed && u.ahoy && land);
    }
    bool plotCheck(int flag, int, int) const { assert(flag == PUF_isEnemy); return foe; }
    int getNumFriendlyUnitsOfType(const CvUnit* unit) const {
        for (auto u : units)
            if (u->domain == unit->domain && u->armed == unit->armed && !u->trade) return 1;
        return 0;
    }
    int getNumUnits() const { return int(units.size()); }
    CvUnit* getUnitByIndex(int i) { return units.at(i); }
};

struct CvMap {
    CvPlot plots[10];
    CvMap() { for (int i = 0; i < numPlots(); ++i) plots[i].x = i; }
    CvMap& getMap() { return *this; }
    int numPlots() const { return 10; }
    int getPLOT_UNIT_LIMIT() const { return 1; }
    CvPlot* plotByIndexUnchecked(int i) { return plots + i; }
} GC;

bool CvUnit::canMoveInto(const CvPlot& dest, int flags) const {
    assert(flags == MOVEFLAG_DESTINATION);
    return !dest.blocked;
}
void CvUnit::setXY(int x, int y) {
    if (tile) tile->units.erase(std::find(tile->units.begin(), tile->units.end(), this));
    tile = GC.plots + x;
    tile->units.push_back(this);
    if (cargo) cargo->setXY(x, y);
}

#include "canal_units.inc"

using ChmEngineering::RelocateCanalUnits;

int main() {
    auto& p = GC.plots;
    {
        // Admiral and carrier can share a naval tile. A ship already on the
        // water blocks the carrier, which takes the equally close intact Canal.
        CvUnit carrier, plane, admiral, warship, cargoShip, worker;
        warship.armed = carrier.armed = true;
        plane.domain = DOMAIN_AIR;
        plane.carried = true;
        carrier.cargo = &plane;
        cargoShip.trade = true;
        worker.domain = DOMAIN_LAND;
        p[2].water = p[4].canal = true;
        warship.setXY(2, 0);
        carrier.setXY(3, 0);
        admiral.setXY(3, 0);
        cargoShip.setXY(3, 0);
        worker.setXY(3, 0);
        RelocateCanalUnits(p[3]);
        assert(admiral.tile == p + 2 && carrier.tile == p + 4);
        assert(admiral.awake && admiral.cleared && carrier.awake && carrier.cleared);
        assert(plane.tile == carrier.tile && !plane.cleared);
        assert(cargoShip.tile == p + 3 && worker.tile == p + 3);
    }
    GC = CvMap();
    {
        // A city has lost its port. Land Ahoy opens ordinary land for a
        // combat ship while the Admiral needs a real port or water.
        CvUnit ship, admiral;
        ship.armed = ship.ahoy = admiral.ahoy = true;
        p[2].city = p[3].city = p[4].land = p[5].city = p[5].coast = true;
        p[0].water = true;
        ship.setXY(3, 0);
        admiral.setXY(3, 0);
        RelocateCanalUnits(p[3]);
        assert(ship.tile == p + 4 && admiral.tile == p + 5);
    }
    GC = CvMap();
    {
        // A sea-founded Atlantis city wins the plot-index tie with open water.
        CvUnit admiral;
        p[2].city = p[2].water = p[4].water = true;
        admiral.setXY(3, 0);
        RelocateCanalUnits(p[3]);
        assert(admiral.tile == p + 2);
    }
    GC = CvMap();
    {
        CvUnit ship;
        ship.armed = true;
        ship.setXY(0, 0);
        for (int i = 1; i <= 5; ++i) p[i].water = true;
        p[1].team = 1; // closed borders
        p[2].team = 2; // enemy territory
        p[3].foe = true; // enemy unit in fog
        p[4].blocked = true;
        p[5].revealed = false;
        RelocateCanalUnits(p[0]);
        assert(ship.tile == p && !ship.cleared);
        p[6].water = true;
        RelocateCanalUnits(p[0]);
        assert(ship.tile == p + 6);
    }
    std::cout << "Passed Canal naval relocation, stacking, carrier cargo, borders and Land Ahoy.\n";
}
