"""Time one independent match worker and two replicas over delayed loopback UDP."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
import json
import os
from random import Random
import socket
import subprocess
from time import perf_counter, sleep

from peer import Peer
from races import check_result
from run import DLL, prepare
from windows import HALF, PROFILES, TARGET, WINDOW, delays, order


def measure(folder, cores, scenario, profile, seed, baseline):
    worker, a, b = cores
    assert len({p.p.pid for p in cores}) == 3
    assert all(p.send("state") == dict(baseline, net=True) for p in cores)
    initial = worker.send("contest setup")
    assert initial == a.send("contest setup") == b.send("contest setup")
    up, down = delays(profile, Random(1750 + seed))

    with ExitStack() as stack:
        def endpoint():
            channel = stack.enter_context(socket.socket(socket.AF_INET, socket.SOCK_DGRAM))
            channel.bind(("127.0.0.1", 0))
            channel.settimeout(2)
            return channel

        server = endpoint()
        clients = [endpoint(), endpoint()]
        seats = {c.getsockname(): i for i, c in enumerate(clients)}
        pool = stack.enter_context(ThreadPoolExecutor(max_workers=2))
        # Scripted simultaneous clicks at the midpoint of the first window.
        click = WINDOW // 2
        start = perf_counter()

        def clock():
            return (perf_counter() - start) * 1000

        def wait_until(deadline):
            remaining = deadline - clock()
            if remaining > 0:
                sleep(remaining / 1000)

        def client(seat, replica):
            channel = clients[seat]
            wait_until(click + up[seat])
            channel.sendto(str(click).encode(), server.getsockname())
            payload, address = channel.recvfrom(2048)
            assert address == server.getsockname()
            sleep(down[seat] / 1000)
            confirmed = json.loads(payload)
            # Only the accepted command crosses to the replicas. No speculative shot or move.
            result = replica.send(f"contest {confirmed['winner']}")
            ready = clock() - click
            assert result == confirmed, (folder, seat, result, confirmed)
            wait_until(click + TARGET)
            return dict(ready_ms=ready, released_ms=clock() - click)

        jobs = [pool.submit(client, seat, replica) for seat, replica in enumerate((a, b))]
        arrivals = []
        for _ in clients:
            data, source = server.recvfrom(64)
            arrivals.append((clock(), seats[source], int(data)))
        wait_until(click + HALF)
        begin = clock()
        priority = [actor for actor, _ in order(arrivals, Random(seed))]
        assert len(priority) == 2, (folder, "Input missed cutoff", arrivals)
        first, second = [worker.send(f"contest {player}") for player in priority]
        check_result(scenario, initial, first, second, priority[0])
        payload = json.dumps(first).encode()
        for address in seats:
            server.sendto(payload, address)
        sent = clock()
        observed = [job.result() for job in jobs]
        assert all(p.send("contest state") == second for p in cores)

    return dict(scenario=scenario, profile=profile, seed=seed, up_ms=up, down_ms=down,
                arrivals_ms=[[seat, t - click] for t, seat, _ in arrivals], priority=priority,
                confirmed=first, rejected=second, server_ms=sent - begin, sent_ms=sent - click,
                clients=observed)


def main():
    work, run, save, baseline = prepare("authority-", __doc__)
    wsl = os.environ.get("CHM_TEST_WSL_WORKER")
    results = []
    for scenario in ("ruin", "ranged"):
        for seed in (0, 1):
            for profile in PROFILES:
                folder = run / (f"{scenario}-{seed}-" + "-".join(map(str, profile)))
                with ExitStack() as stack:
                    cores = [stack.enter_context(Peer(
                        work, DLL, folder / role, save, {"CHM_TEST_MP": "1"}, scenario,
                        wsl_worker=wsl if role == "worker" else None))
                        for role in ("worker", "a", "b")]
                    result = measure(folder, cores, scenario, profile, seed, baseline)
                    if not wsl:
                        # Query outside the timed interval. A WSL bridge PID would measure wsl.exe.
                        result["worker_peak_bytes"] = int(subprocess.check_output([
                            "powershell.exe", "-NoProfile", "-NonInteractive", "-Command",
                            f"(Get-Process -Id {cores[0].p.pid}).PeakWorkingSet64"]))
                if wsl:
                    result["worker_peak_bytes"] = int((folder / "worker/wine-peak-kib.txt").read_text()) * 1024
                assert result["confirmed"]["winner"] == seed
                results.append(result)
                late = any(c["ready_ms"] > TARGET for c in result["clients"])
                print("MATCH, LATE" if late else "MATCH", folder.name, result["clients"], flush=True)
    clients = [c for r in results for c in r["clients"]]
    summary = dict(worker="WSL" if wsl else "Windows", cases=len(results),
                   missed=sum(c["ready_ms"] > TARGET for c in clients),
                   max_ready_ms=max(c["ready_ms"] for c in clients),
                   max_release_ms=max(c["released_ms"] for c in clients),
                   max_server_ms=max(r["server_ms"] for r in results),
                   peak_mib=max(r["worker_peak_bytes"] for r in results) / 2**20)
    print(summary)
    report = dict(build=baseline["build"], summary=summary, cases=results)
    (run / "results.json").write_text(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
