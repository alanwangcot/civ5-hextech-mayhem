-- Quick-speed round strengths. Base entries are the T0, T60 and T130 anchors.
CREATE TABLE CHM_RoundValues (
    CardID INTEGER NOT NULL, Name TEXT NOT NULL,
    R1 INTEGER NOT NULL, R2 INTEGER NOT NULL, R3 INTEGER NOT NULL, R4 INTEGER NOT NULL,
    R5 INTEGER NOT NULL, R6 INTEGER NOT NULL, R7 INTEGER NOT NULL, R8 INTEGER NOT NULL,
    PRIMARY KEY(CardID,Name)
);
INSERT INTO CHM_RoundValues SELECT CardID,Name,
    Early,(Early*50+Mid*10+30)/60,(Early*35+Mid*25+30)/60,(Early*20+Mid*40+30)/60,
    Mid,(Mid*45+Late*25+35)/70,(Mid*20+Late*50+35)/70,Late
FROM CHM_Values;
INSERT OR REPLACE INTO CHM_RoundValues SELECT * FROM CHM_RoundOverrides;

-- These are lump sums, fixed economic awards/credits, or the length of an economic effect.
-- Ongoing tile/city yields, real-price refunds, percentages and tactical timers retain their units.
ALTER TABLE CHM_RoundValues ADD COLUMN SpeedScaled INTEGER NOT NULL DEFAULT 0;
UPDATE CHM_RoundValues SET SpeedScaled=1 WHERE
    (Name='Gold' AND CardID IN (9,10,11,13,19,21,22,24,36,56,70,71,86,89))
    OR (Name='Culture' AND CardID IN (6,37,56))
    OR (Name='Faith' AND CardID IN (7,56,69))
    OR (Name='Production' AND CardID IN (3,33,56))
    OR (Name='Food' AND CardID IN (2,56,70))
    OR (Name='Science' AND CardID IN (12,56,70))
    OR (Name IN ('GoldPerTile','MaxGold') AND CardID=10)
    OR (Name='BaseCulture' AND CardID=25)
    OR (Name='Turns' AND CardID=27)
    OR (Name='Cooldown' AND CardID IN (29,34,77))
    OR (Name='Delay' AND CardID=66)
    OR (Name='MaxRefund' AND CardID=17)
    OR (Name IN ('MinPayout','MaxPayout') AND CardID=30)
    OR (Name IN ('MinScience','MaxCulture') AND CardID=60);
