"""Check spectator labels against cached game data, optionally using --game for XML fallback."""
import argparse
from contextlib import closing
from pathlib import Path
import sqlite3
import sys
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools" / "spectator"))
from catalog import catalogs
from example import example


def check(db, game):
    labels = catalogs(db, game)
    en, zh = labels["en"], labels["zh-CN"]
    for kind in en:
        assert en[kind] and en[kind].keys() == zh[kind].keys(), kind
        for key, label in zh[kind].items():
            assert any("\u4e00" <= ch <= "\u9fff" for ch in label), (kind, key, label)

    assert zh["cities"]["London"] == zh["cities"]["倫敦"] == "伦敦"
    assert zh["leaders"]["Washington"] == "华盛顿"
    assert "Custom player" not in zh["leaders"] and "Custom city" not in zh["cities"]
    for p in example(db)["frames"][0]["players"]:
        for city in p["cities"]:
            assert city["name"] in zh["cities"], city["name"]
    with closing(sqlite3.connect(db.resolve().as_uri() + "?mode=ro", uri=True)) as conn:
        for kind, table, code, us, cn in [
            ("unit", "Units", "UNIT_CHM_OBSERVATION_BALLOON", "Observation Balloon", "观测气球"),
            ("process", "Processes", "PROCESS_CHM_ENTERTAINMENT", "Entertainment", "娱乐"),
        ]:
            row = conn.execute(f"SELECT ID FROM {table} WHERE Type=?", (code,)).fetchone()
            if row:
                assert en[kind][str(row[0])] == us and zh[kind][str(row[0])] == cn

    # An English installation can have both on-disk languages but only English cached.
    if game:
        with patch.object(Path, "is_file", return_value=False):
            xml = catalogs(db, game)
        for kind in ("civ", "tech", "building", "unit", "project", "specialist", "process",
                     "religion", "pantheon", "eras", "cities", "leaders"):
            assert xml["zh-CN"][kind] == zh[kind], kind
    print("Observer catalogs passed. English and Simplified Chinese labels include demo cities and CHM items.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--db", required=True, type=Path)
    parser.add_argument("--game", type=Path)
    args = parser.parse_args()
    check(args.db, args.game)
