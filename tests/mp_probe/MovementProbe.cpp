// One turn-zero out-and-back test per process. Absent from all play builds.
#include "CvGameCoreDLLPCH.h"
#include "MovementProbe.h"
#include "CvUnit.h"
#include "CvPlayer.h"
#include "CvPlot.h"
#include <winsock2.h>
#include <cstdio>
#pragma comment(lib, "ws2_32.lib")

namespace MovementProbe
{
    namespace
    {
        struct Step {
            int turn, owner, unit, from, to, sequence, moves;
        };
        enum Role { Off, Source, Fault, Repair };
        Role role = Off;
        bool started = false, pending = false, received = false, announced = false;
        SOCKET channel = INVALID_SOCKET;
        sockaddr_in endpoint = {};
        Step local = {}, result = {};
        DWORD delay = 0, receivedAt = 0;
        const wchar_t* logPath = NULL;

        void record(const char* event, int value)
        {
            if (!logPath) return;
            FILE* log = _wfopen(logPath, L"a");
            if (!log) return;
            fprintf(log, "%lu %s %d %d %d %d %d %d\n", GetTickCount(), event,
                    local.turn, local.owner, local.unit, local.from, local.to, value);
            fclose(log);
        }

        void finish()
        {
            pending = false;
            if (channel != INVALID_SOCKET) {
                closesocket(channel);
                channel = INVALID_SOCKET;
                WSACleanup();
            }
        }

        void begin()
        {
            started = true;
            const char* name = getenv("CHM_PROBE_ROLE");
            if (!name || !*name) return;
            logPath = _wgetenv(L"CHM_PROBE_LOG");
            if (!strcmp(name, "fault")) { role = Fault; return; }
            const char* port = getenv("CHM_PROBE_PORT");
            if (!port || atoi(port) < 1 || atoi(port) > 65535) return;
            const char* ms = getenv("CHM_PROBE_DELAY_MS");
            if (ms) delay = atoi(ms);
            WSADATA data;
            if (WSAStartup(MAKEWORD(2,2), &data)) return;
            channel = socket(AF_INET, SOCK_DGRAM, IPPROTO_UDP);
            endpoint.sin_family = AF_INET;
            endpoint.sin_addr.s_addr = htonl(INADDR_LOOPBACK);
            endpoint.sin_port = htons((u_short)atoi(port));
            u_long nonblocking = 1;
            if (channel == INVALID_SOCKET || ioctlsocket(channel, FIONBIO, &nonblocking)) {
                record("socket-error", WSAGetLastError());
                if (channel == INVALID_SOCKET) WSACleanup();
                finish();
                return;
            }
            if (!strcmp(name, "source")) role = Source;
            else if (!strcmp(name, "repair") && !bind(channel, (sockaddr*)&endpoint, sizeof(endpoint)))
                role = Repair;
            else {
                record("bind-error", WSAGetLastError());
                finish();
                return;
            }
            record("ready", (int)delay);
        }
    }

    void trace(const char* event)
    {
        if (local.sequence) record(event, pending);
    }

    void moved(int owner, int id, int from, int to)
    {
        if (role == Off || owner != 0 || local.sequence >= 2) return;
        if (local.sequence && (id != local.unit || channel == INVALID_SOCKET)) return;
        CvUnit* unit = GET_PLAYER((PlayerTypes)owner).getUnit(id);
        if (GC.getGame().getElapsedGameTurns() != 0 || !unit || unit->isDelayedDeath() ||
            !unit->IsCombatUnit() || unit->isEmbarked() || unit->isFighting() ||
            !unit->plot() || unit->plot()->GetPlotIndex() != to) return;
        if (!local.sequence && unit->getMoves() <= 1) return;

        Step step = { GC.getGame().getGameTurn(), owner, id, from, to, local.sequence + 1, unit->getMoves() };
        local = step;
        if (role == Source) {
            const int sent = sendto(channel, (const char*)&local, sizeof(local), 0,
                                    (sockaddr*)&endpoint, sizeof(endpoint));
            record(sent == sizeof(local) ? "sent" : "send-error", local.moves);
            if (local.sequence == 2) finish();
            return;
        }
        // A second move can spend the remaining points before the reply arrives.
        // Discard the first result and wait for the result of the return move.
        if (local.sequence == 2) {
            received = false;
            record("superseded", local.moves);
            return;
        }

        // Only the receiver is perturbed. Use the same setter as normal movement.
        unit->setMoves(local.moves - 1);
        local.moves = unit->getMoves();
        record("fault", local.moves);
        pending = role == Repair;
        // If the host result preceded the order, reconcile inside the move.
        if (pending && received) update();
    }

    void update()
    {
        if (!started) begin();
        if (role != Repair || channel == INVALID_SOCKET) return;
        if (!received) {
            if (recv(channel, (char*)&result, sizeof(result), 0) != sizeof(result)) return;
            received = true;
            receivedAt = GetTickCount();
            record("received", result.moves);
        }
        // Model delivery delay while continuing normal game updates.
        if (GetTickCount() - receivedAt < delay) return;
        if (!pending) {
            if (!announced) record("available", result.moves);
            announced = true;
            return;
        }
        CvUnit* unit = GET_PLAYER((PlayerTypes)local.owner).getUnit(local.unit);
        if (!unit || unit->isDelayedDeath() || GC.getGame().getGameTurn() != local.turn ||
            !unit->plot() || unit->plot()->GetPlotIndex() != local.to || unit->getMoves() != local.moves) {
            record("stale", local.moves);
            finish();
            return;
        }
        if (result.turn != local.turn || result.owner != local.owner || result.unit != local.unit ||
            result.from != local.from || result.to != local.to ||
            result.sequence != local.sequence || result.moves < 0 || result.moves > unit->maxMoves()) {
            record("unrelated", result.moves);
            received = false;
            return;
        }
        unit->setMoves(result.moves);
        record("corrected", unit->getMoves());
        finish();
    }
}
