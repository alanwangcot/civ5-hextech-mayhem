"""Independent SSH streams to the test coordinator's per-seat Unix sockets."""
from contextlib import contextmanager
import json
import re
import subprocess
from time import perf_counter, sleep


def ms():
    return perf_counter() * 1000


def wait_until(t):
    left = t - ms()
    if left > 0:
        sleep(left / 1000)


class Seat:
    def __init__(self, number, proc):
        self.number = number
        self.proc = proc

    def send(self, op, **fields):
        self.proc.stdin.write(json.dumps(dict(op=op, **fields)).encode() + b"\n")
        self.proc.stdin.flush()

    def read(self):
        raw = self.proc.stdout.readline()
        if not raw:
            raise ConnectionError(f"Seat {self.number} disconnected")
        result = json.loads(raw)
        if "error" in result:
            raise RuntimeError(result["error"])
        return result

    def request(self, op, **fields):
        self.send(op, **fields)
        return self.read()

    def calibrate(self, samples=7):
        readings = []
        for _ in range(samples):
            start = ms()
            reply = self.request("time")
            end = ms()
            assert reply["seat"] == self.number
            readings.append((end - start, reply["time"] - (start + end) / 2))
        self.rtt, self.offset = min(readings)
        return readings


@contextmanager
def connect(host, unit, number):
    if not re.fullmatch(r"chm-mp-[a-z0-9-]+", unit) or number not in (0, 1):
        raise ValueError("Invalid test endpoint")
    args = ["ssh", "-T", "-o", "BatchMode=yes", "-o", "StrictHostKeyChecking=yes",
            "-o", "ConnectTimeout=10", "-o", "ServerAliveInterval=15", "--", host,
            f"exec socat -T90 STDIO UNIX-CONNECT:/run/{unit}/seat{number}.sock"]
    with subprocess.Popen(args, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)) as proc:
        link = Seat(number, proc)
        link.request("time")
        try:
            yield link
        finally:
            proc.stdin.close()
            try:
                proc.wait(timeout=4)
            except subprocess.TimeoutExpired:
                proc.terminate()
