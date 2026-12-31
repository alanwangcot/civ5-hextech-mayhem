"""Upgrade an isolated copy of a real BNW cache, preserving promotion IDs and rollback."""
import argparse
from pathlib import Path
import runpy
import sqlite3
import tempfile
import zipfile

ROOT=Path(__file__).resolve().parents[1]


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--game",type=Path,required=True)
    ap.add_argument("--cache",type=Path,required=True)
    ap.add_argument("--legacy-zip",type=Path,required=True)
    args=ap.parse_args()
    with sqlite3.connect(args.cache.resolve().as_uri()+"?mode=ro",uri=True) as source, sqlite3.connect(":memory:") as db:
        source.backup(db)
        if not db.execute("SELECT 1 FROM sqlite_master WHERE name='CHM_Augments'").fetchone():
            with zipfile.ZipFile(args.legacy_zip) as z:
                db.executescript(z.read("HextechMayhem/CHM_Gameplay.sql").decode("utf-8-sig"))
        def promotions():
            return dict(db.execute("SELECT Type,ID FROM UnitPromotions"))
        before=promotions()
        assert any(k.startswith("PROMOTION_CHM_") for k in before)
        old_count=db.execute("SELECT count(*) FROM CHM_Augments").fetchone()[0]
        old_columns=[col[1] for col in db.execute("PRAGMA table_info(CHM_RoundValues)")]
        assert old_count <= 429
        previous=dict(db.execute("SELECT Code,CardID FROM CHM_Augments")) if old_count in (399,424,427,428,429) else {}
        if "G27" in previous:
            assert previous.pop("G27")==57
            previous["P155"]=57
        if "S133" in previous:
            assert previous.pop("S133")==333
            previous["G161"]=333
        if "P153" in previous:
            assert previous.pop("P153")==753
            previous["G163"]=753
        if "S61" in previous:
            assert previous.pop("S61")==261
            previous["G164"]=261
        if "P144" in previous:
            assert previous.pop("P144")==744
            previous["G160"]=744
        with tempfile.TemporaryDirectory() as directory:
            sql_file=Path(directory)/"CHM_Gameplay.sql"
            runpy.run_path(str(ROOT/"tools/package.py"))["make_gameplay_sql"](sql_file,args.game,"test-eight")
            sql=sql_file.read_text(encoding="utf-8")
            try:
                db.executescript(sql.replace("RELEASE chm_import;","SELECT * FROM CHM_ForcedUpgradeFailure;"))
            except sqlite3.OperationalError as exc:
                assert "CHM_ForcedUpgradeFailure" in str(exc), exc
                db.execute("ROLLBACK TO chm_import")
                db.execute("RELEASE chm_import")
            assert db.execute("SELECT count(*) FROM CHM_Augments").fetchone()[0]==old_count
            assert promotions()==before
            assert [col[1] for col in db.execute("PRAGMA table_info(CHM_RoundValues)")]==old_columns
            db.executescript(sql)
            assert db.execute("SELECT BuildID FROM CHM_PackageVersion").fetchone()==("test-eight",)
            assert db.execute("SELECT count(*) FROM CHM_Augments").fetchone()==(429,)
            assert db.execute("SELECT count(*) FROM CHM_Augments WHERE RoundMask != 0").fetchone()==(415,)
            assert db.execute("SELECT Code,Tier,RoundMask FROM CHM_Augments WHERE CardID=57").fetchone()==("P155","PRISMATIC",255)
            assert db.execute("SELECT Code,Tier,RoundMask FROM CHM_Augments WHERE CardID=175").fetchone()==("P56","PRISMATIC",112)
            assert db.execute("SELECT Code,Tier,RoundMask FROM CHM_Augments WHERE CardID=333").fetchone()==("G161","GOLD",7)
            assert db.execute("SELECT Code,Tier,RoundMask FROM CHM_Augments WHERE CardID=744").fetchone()==("G160","GOLD",1)
            assert db.execute("SELECT Code,Tier,RoundMask FROM CHM_Augments WHERE CardID=753").fetchone()==("G163","GOLD",252)
            assert db.execute("SELECT Code,Tier,RoundMask FROM CHM_Augments WHERE CardID=261").fetchone()==("G164","GOLD",255)
            assert db.execute("SELECT count(*) FROM CHM_Augments WHERE Code='P144'").fetchone()==(0,)
            assert db.execute("SELECT Domain,PrereqTech FROM Units WHERE Type='UNIT_CHM_ATLANTIS_WORKBOAT'").fetchone()==("DOMAIN_SEA",None)
            platform="IMPROVEMENT_CHM_ATLANTIS_PLATFORM"
            assert db.execute("SELECT YieldType,Yield FROM Improvement_Yields WHERE ImprovementType=?",(platform,)).fetchall()==[("YIELD_PRODUCTION",1)]
            tech_yields="SELECT TechType,YieldType,Yield FROM Improvement_TechYieldChanges WHERE ImprovementType=?"
            assert db.execute(tech_yields,(platform,)).fetchall()==[("TECH_SCIENTIFIC_THEORY","YIELD_FOOD",1)]
            assert db.execute("SELECT Kill,Time FROM Builds WHERE Type='BUILD_CHM_ATLANTIS_PLATFORM'").fetchone()==(
                0,db.execute("SELECT Time FROM Builds WHERE Type='BUILD_FARM'").fetchone()[0])
            assert db.execute("SELECT count(*) FROM Unit_Builds WHERE UnitType='UNIT_WORKER' AND BuildType='BUILD_CHM_ATLANTIS_PLATFORM'").fetchone()==(1,)
            assert db.execute("SELECT R8,SpeedScaled FROM CHM_RoundValues WHERE CardID=71 AND Name='Gold'").fetchone()==(450,1)
            assert db.execute("SELECT R8,SpeedScaled FROM CHM_RoundValues WHERE CardID=42 AND Name='Gold'").fetchone()==(1,0)
            assert all(promotions()[key]==value for key,value in before.items())
            assert all(db.execute("SELECT CardID FROM CHM_Augments WHERE Code=?", (code,)).fetchone()==(card,)
                       for code,card in previous.items())
            after=promotions()
            # Earlier packages also granted Production at Scientific Theory.
            db.execute("INSERT INTO Improvement_TechYieldChanges (ImprovementType,TechType,YieldType,Yield) VALUES (?,?,?,1)",
                       (platform,"TECH_SCIENTIFIC_THEORY","YIELD_PRODUCTION"))
            db.executescript(sql)
            assert db.execute(tech_yields,(platform,)).fetchall()==[("TECH_SCIENTIFIC_THEORY","YIELD_FOOD",1)]
            assert after==promotions()
            assert db.execute("SELECT DISTINCT IconAtlas,PortraitIndex FROM UnitPromotions "
                              "WHERE Type GLOB 'PROMOTION_CHM_*'").fetchall()==[("CHM_AUGMENT_PROMOTION_ATLAS",0)]
            assert db.execute("SELECT count(*) FROM IconTextureAtlases "
                              "WHERE Atlas='CHM_AUGMENT_PROMOTION_ATLAS'").fetchone()==(4,)
            assert db.execute("SELECT IconSize,Filename,CAST(IconsPerRow AS INT),CAST(IconsPerColumn AS INT) FROM IconTextureAtlases "
                              "WHERE Atlas='CHM_FORMATIONS_ATLAS' ORDER BY IconSize").fetchall()==[
                                  (size,f"CHM_Formations{size}.dds",2,1) for size in (45,64)]
            assert db.execute("SELECT count(*) FROM Unit_Builds WHERE UnitType='UNIT_CHM_ATLANTIS_WORKBOAT'").fetchone()==(1,)
    print("Real BNW cache: rollback, upgrade, all original promotion IDs and a second import passed.")


if __name__=="__main__":
    main()
