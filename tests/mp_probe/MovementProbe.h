#pragma once

namespace MovementProbe
{
    void moved(int owner, int unit, int fromPlot, int toPlot);
    void update();
    void trace(const char* event);
}
