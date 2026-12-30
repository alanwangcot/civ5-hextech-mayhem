"""Late, missing, duplicate and invalid selections cannot change a completed command window."""
import json
import tempfile
from pathlib import Path

from link import connect
from online import arguments, race, summary


def main():
    args = arguments(__doc__)
    stage = args.stage.resolve()
    run = Path(tempfile.mkdtemp(prefix="cutoff-", dir=stage))
    print(run, flush=True)
    records = []
    with connect(args.host, args.unit, 0) as a, connect(args.host, args.unit, 1) as b:
        for scenario in ("ruin", "ranged"):
            for fault in ("late", "missing", "repeated", "altered", "wrong-seat"):
                # The draw normally favors seat 1. Its absence must let seat 0 proceed.
                r = race(stage, run / f"{scenario}-{fault}", [a, b], scenario, 1, None, fault)
                records.append(r)
                print(scenario, fault, r["response"]["priority"], summary([r])["max_ready_ms"], flush=True)
    (run / "results.json").write_text(json.dumps(records, indent=2))


if __name__ == "__main__":
    main()
