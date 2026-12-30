"""Virtual server clock, in ms. One contested action per player in this probe."""
from collections import Counter
from random import Random


WINDOW = 20
TARGET = 200
HALF = TARGET // 2
# The longest a click may take to reach the server. An older one was held up by a lost connection.
TRAVEL = 1000
PROFILES = [(50, 150, 0), (150, 50, 0), (50, 150, 10), (150, 50, 10)]


def midpoint(stamp):
    return stamp // WINDOW * WINDOW + WINDOW // 2


def admit(stamp, now):
    """A click from a distant player may miss its window. It joins the earliest one still open."""
    return max(stamp, now - HALF + WINDOW // 2) if now - TRAVEL <= stamp else stamp


def order(arrivals, draw):
    """Input stamps have already been translated to the server's clock."""
    groups = {}
    for received, player, stamp in sorted(arrivals):
        center = midpoint(stamp)
        if stamp <= received <= center + HALF:
            groups.setdefault(center, set()).add(player)
    result = []
    for center, players in sorted(groups.items()):
        tickets = sorted(players)
        draw.shuffle(tickets)
        result.extend((player, center) for player in tickets)
    return result


def delays(profile, network):
    """Sample uplinks then downlinks for both players, in ms."""
    a, b, jitter = profile
    return [[rtt // 2 + network.randint(-jitter, jitter) for rtt in (a, b)] for _ in range(2)]


def contest(profile, clicks, draw, network):
    """A single window, symmetric base RTTs and independent jitter on each leg."""
    a, b, jitter = profile
    up, down = delays(profile, network)
    arrivals = [stamp + uplink for stamp, uplink in zip(clicks, up)]
    queue = order([(arrivals[i], i, clicks[i]) for i in range(2)], draw)
    assert len(queue) == 2, (profile, clicks, arrivals)
    (first, center), (second, other_center) = queue
    assert center == other_center, "Two windows have different resolve and display times"
    resolve = center + HALF
    ready = [resolve + delay for delay in down]
    visible = center + TARGET
    assert max(ready) <= visible
    return dict(rtt_ms=[a, b], jitter_ms=jitter, clicks_ms=clicks, arrival_ms=arrivals,
                priority=[first, second], resolve_ms=resolve, ready_ms=ready,
                visible_ms=visible, effective_ms=visible - clicks[first])


def check_windows(trials=10_000):
    def actors(*arrivals):
        return [player for player, _ in order(arrivals, Random(1))]

    # Player 0 arrives last but clicked in the previous window. A copy adds no ticket.
    assert actors((204, 0, 119), (145, 1, 120), (205, 0, 119)) == [0, 1]
    assert actors((184, 1, 110), (135, 0, 110), (136, 0, 110)) == [1, 0]
    # Exact cutoff is admitted. One ms late cannot reopen the contest.
    assert actors((210, 0, 119), (211, 1, 119)) == [0]
    assert actors((100, 0, 101)) == []

    # Same real click, opposite 1 ms clock errors. Count ties turned into earlier orders.
    splits = []
    for t in range(100, 100 + WINDOW):
        queue = order([(t + 75, 0, t - 1), (t + 25, 1, t + 1)], Random(1))
        if queue[0][1] != queue[1][1]:
            splits.append(t)
    assert splits == [100, 119]

    wins = Counter()
    arrival_first = Counter()
    inbound = outbound = HALF
    for seed in range(trials):
        # Sweep every click position in a window. Mirror both random streams across profiles.
        clicks = [100 + seed % WINDOW] * 2
        paired = [contest(profile, clicks, Random(seed), Random(seed + trials))
                  for profile in PROFILES]
        assert all(game["priority"] == paired[0]["priority"] for game in paired)
        wins[paired[0]["priority"][0]] += 1
        for game in paired:
            fastest = game["arrival_ms"].index(min(game["arrival_ms"]))
            arrival_first[game["rtt_ms"][fastest]] += 1
            inbound = min(inbound, game["resolve_ms"] - max(game["arrival_ms"]))
            outbound = min(outbound, game["visible_ms"] - max(game["ready_ms"]))
    assert arrival_first[50] == trials * len(PROFILES)
    assert all(wins[player] for player in (0, 1))
    return dict(draws=trials, wins=dict(wins), clock_skew_splits_ms=splits,
                min_inbound_slack_ms=inbound, min_return_slack_ms=outbound,
                arrival_first_by_rtt=dict(arrival_first))


if __name__ == "__main__":
    if not __debug__:
        raise SystemExit("Run without -O so the timing checks execute.")
    print(check_windows())
