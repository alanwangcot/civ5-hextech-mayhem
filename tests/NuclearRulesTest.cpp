#include "../native/nuclear/CHMNuclearRules.h"
#include <cassert>

int main()
{
    using namespace ChmNuclearRules;
    assert(ProgressToAnnounce(0,12,100)==-1);
    assert(ProgressToAnnounce(0,2000,100)==20);
    assert(ProgressToAnnounce(2000,2050,100)==-1);
    assert(ProgressToAnnounce(9900,10500,100)==100);
    assert(ProgressToAnnounce(10500,10900,100)==-1);
    assert(ProgressToAnnounce(10000,0,100)==-1);
    const int discount[] = {0, 10, 15, 20};
    const int hammers[] = {402, 362, 342, 322};
    for (int i = 0; i < 4; ++i) {
        assert(ProductionPrice(402, discount[i]) == hammers[i]);
    }
    assert(HasEarlySlot(0, 0, false, 1));
    assert(!HasEarlySlot(0, 1, false, 1)); // Another queue or purchase.
    assert(HasEarlySlot(0, 1, true, 1));   // Continue the reserved order.
    assert(!HasEarlySlot(1, 0, false, 1)); // The completed bomb was used.
    return 0;
}
