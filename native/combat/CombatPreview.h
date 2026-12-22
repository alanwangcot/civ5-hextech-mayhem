#pragma once
#include <vector>

struct lua_State;
class CvUnit;
class CvCity;

namespace ChmCombat
{
    struct Line
    {
        int card, value;
        const char* kind;
    };
    typedef std::vector<Line> Rows;

    // A normal combat query needs only the number. Hovering also asks which
    // augment contributed it, on the side where that effect actually applies.
    inline int bonus(Rows* rows, int card, int value, const char* kind = "strength")
    {
        if (rows && value) {
            Line line = {card, value, kind};
            rows->push_back(line);
        }
        return value;
    }

    int Received(const CvUnit* unit, const CvCity* city, int source, int damage, Rows* rows = 0);
    int Preview(lua_State* L);
    int PreviewDamage(lua_State* L);
}
