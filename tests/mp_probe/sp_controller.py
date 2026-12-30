# Copyright (c) 2026 Alan Wang
# SPDX-License-Identifier: GPL-3.0-only
"""One local test selection. Enter the displayed port, then arm a warrior and right-click."""
from argparse import ArgumentParser
from socket import AF_INET, SOCK_DGRAM, socket
from struct import Struct
from time import perf_counter, sleep

wire = Struct("<9i")

def respond(channel, deny=False):
    data, client = channel.recvfrom(65535)
    start = perf_counter()
    seq, turn, owner, unit, mission, x, y, flags, shift = wire.unpack(data)
    if seq <= 0 or turn < 0 or owner != 0 or unit < 0 or mission != 0 or flags or shift:
        raise ValueError("Expected a single seat 0 move")
    reply = wire.pack(seq, turn, -1, 0, 0, 0, 0, 0, 0) if deny else data
    sleep(max(0, start + .2 - perf_counter()))
    channel.sendto(reply, client)
    return seq, turn, unit, x, y

def retry_receipt(channel, client, order, decide):
    """Drop the first decision. Only the game's original socket can request it again."""
    first = decide(order)
    channel.settimeout(6)
    data, source = channel.recvfrom(128)
    if source != client or data != wire.pack(*order):
        raise ValueError("Expected the original selection from the same socket")
    receipt = decide(list(wire.unpack(data)))
    if receipt != first or receipt["order"] != order:
        raise ValueError("The authority changed the recorded decision")
    step = receipt["step"]
    if step:
        if step[:5] != order[2:7]:
            raise ValueError("Receipt does not match the selected movement")
        answer = Struct("<12i").pack(*order, *step[5:])
    else:
        answer = wire.pack(*order[:2], -1, 0, 0, 0, 0, 0, 0)
    channel.sendto(answer, client)
    channel.sendto(answer, client)  # Duplicate delivery must dispatch just once.
    return receipt


if __name__ == "__main__":
    parser = ArgumentParser()
    parser.add_argument("--deny", action="store_true")
    args = parser.parse_args()
    with socket(AF_INET, SOCK_DGRAM) as channel:
        channel.bind(("127.0.0.1", 0))
        print(channel.getsockname()[1], flush=True)
        print("Denied" if args.deny else "Echoed", *respond(channel, args.deny))
