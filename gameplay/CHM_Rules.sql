-- Stable integer IDs are shared by the DLL, UI and saves. Mask bit 0 is the turn-0 draft.
CREATE TABLE CHM_Augments (
    CardID INTEGER PRIMARY KEY,
    Code TEXT NOT NULL UNIQUE,
    Tier TEXT NOT NULL,
    RoundMask INTEGER NOT NULL,
    NativeCiv TEXT,
    NeedsBarbarians INTEGER NOT NULL,
    NeedsCityStates INTEGER NOT NULL,
    NeedsNukes INTEGER NOT NULL,
    EffectKey TEXT NOT NULL UNIQUE
);
CREATE TABLE CHM_Values (
    CardID INTEGER NOT NULL REFERENCES CHM_Augments(CardID),
    Name TEXT NOT NULL,
    Early INTEGER NOT NULL, Mid INTEGER NOT NULL, Late INTEGER NOT NULL,
    PRIMARY KEY (CardID, Name)
);
CREATE TABLE CHM_RoundOverrides (
    CardID INTEGER NOT NULL REFERENCES CHM_Augments(CardID), Name TEXT NOT NULL,
    R1 INTEGER NOT NULL, R2 INTEGER NOT NULL, R3 INTEGER NOT NULL, R4 INTEGER NOT NULL,
    R5 INTEGER NOT NULL, R6 INTEGER NOT NULL, R7 INTEGER NOT NULL, R8 INTEGER NOT NULL,
    PRIMARY KEY(CardID,Name)
);
CREATE TABLE CHM_Triggers (
    CardID INTEGER NOT NULL REFERENCES CHM_Augments(CardID),
    Event TEXT NOT NULL,
    PRIMARY KEY (CardID, Event)
);
CREATE TABLE CHM_References (
    CardID INTEGER NOT NULL REFERENCES CHM_Augments(CardID),
    GameType TEXT NOT NULL,
    PRIMARY KEY (CardID, GameType)
);

-- S01  DiscountPlotPurchases
INSERT INTO CHM_Augments VALUES (1, 'S01', 'SILVER', 3, NULL, 0, 0, 0, 'DiscountPlotPurchases');
INSERT INTO CHM_Values VALUES (1, 'DiscountPercent', 50, 50, 50);
INSERT INTO CHM_Values VALUES (1, 'Purchases', 5, 5, 5);
INSERT INTO CHM_Triggers VALUES (1, 'PlotPurchaseQuote');
INSERT INTO CHM_Triggers VALUES (1, 'PlotPurchased');

-- S02  ReturnFoodOnGrowth
INSERT INTO CHM_Augments VALUES (2, 'S02', 'SILVER', 3, NULL, 0, 0, 0, 'ReturnFoodOnGrowth');
INSERT INTO CHM_Values VALUES (2, 'Food', 10, 10, 10);
INSERT INTO CHM_Values VALUES (2, 'Growths', 2, 2, 2);
INSERT INTO CHM_Values VALUES (2, 'FoodKeptPercent', 50, 50, 50);
INSERT INTO CHM_Triggers VALUES (2, 'Picked');
INSERT INTO CHM_Triggers VALUES (2, 'PopulationGrew');

-- S03  CapitalWorkerBuildingCredit
INSERT INTO CHM_Augments VALUES (3, 'S03', 'SILVER', 3, NULL, 0, 0, 0, 'CapitalWorkerBuildingCredit');
INSERT INTO CHM_Values VALUES (3, 'Production', 20, 20, 20);
INSERT INTO CHM_Triggers VALUES (3, 'Picked');
INSERT INTO CHM_Triggers VALUES (3, 'ProductionApplied');
INSERT INTO CHM_References VALUES (3, 'UNITCLASS_WORKER');

-- S04  PromoteLandUnitMobility
INSERT INTO CHM_Augments VALUES (4, 'S04', 'SILVER', 255, NULL, 0, 0, 0, 'PromoteLandUnitMobility');
INSERT INTO CHM_Values VALUES (4, 'Units', 1, 1, 1);
INSERT INTO CHM_Values VALUES (4, 'Moves', 1, 1, 1);
INSERT INTO CHM_Values VALUES (4, 'Sight', 1, 1, 1);
INSERT INTO CHM_Triggers VALUES (4, 'Use');
INSERT INTO CHM_Triggers VALUES (4, 'UnitUpgraded');

-- S05  ClaimCapitalBorderLand
INSERT INTO CHM_Augments VALUES (5, 'S05', 'SILVER', 0, NULL, 0, 0, 0, 'ClaimCapitalBorderLand');
INSERT INTO CHM_Values VALUES (5, 'Claims', 1, 2, 3);
INSERT INTO CHM_Values VALUES (5, 'Radius', 3, 3, 3);
INSERT INTO CHM_Triggers VALUES (5, 'Use');

-- S06  PalaceCulture
INSERT INTO CHM_Augments VALUES (6, 'S06', 'SILVER', 255, NULL, 0, 0, 0, 'PalaceCulture');
INSERT INTO CHM_Values VALUES (6, 'Culture', 10, 32, 75);
INSERT INTO CHM_Values VALUES (6, 'PalaceCulture', 1, 1, 1);
INSERT INTO CHM_Triggers VALUES (6, 'Picked');
INSERT INTO CHM_Triggers VALUES (6, 'BuildingYield');
INSERT INTO CHM_References VALUES (6, 'BUILDINGCLASS_PALACE');

-- S07  CapitalFaith
INSERT INTO CHM_Augments VALUES (7, 'S07', 'SILVER', 7, NULL, 0, 0, 0, 'CapitalFaith');
INSERT INTO CHM_Values VALUES (7, 'Faith', 10, 25, 50);
INSERT INTO CHM_Values VALUES (7, 'CapitalFaith', 1, 1, 1);
INSERT INTO CHM_Triggers VALUES (7, 'Picked');
INSERT INTO CHM_Triggers VALUES (7, 'CityYield');

-- S08  FastFarmsAndMines
INSERT INTO CHM_Augments VALUES (8, 'S08', 'SILVER', 31, NULL, 0, 0, 0, 'FastFarmsAndMines');
INSERT INTO CHM_Values VALUES (8, 'Builds', 5, 5, 5);
INSERT INTO CHM_Values VALUES (8, 'WorkerTurns', 1, 1, 1);
INSERT INTO CHM_Triggers VALUES (8, 'WorkerBuild');
INSERT INTO CHM_References VALUES (8, 'IMPROVEMENT_FARM');
INSERT INTO CHM_References VALUES (8, 'IMPROVEMENT_MINE');

-- S09  GoldAndHappiness
INSERT INTO CHM_Augments VALUES (9, 'S09', 'SILVER', 255, NULL, 0, 0, 0, 'GoldAndHappiness');
INSERT INTO CHM_Values VALUES (9, 'Gold', 23, 60, 120);
INSERT INTO CHM_Values VALUES (9, 'Happiness', 2, 2, 2);
INSERT INTO CHM_Triggers VALUES (9, 'Picked');
INSERT INTO CHM_Triggers VALUES (9, 'PlayerHappiness');

-- S10  RevealWithScout
INSERT INTO CHM_Augments VALUES (10, 'S10', 'SILVER', 255, NULL, 0, 0, 0, 'RevealWithScout');
INSERT INTO CHM_Values VALUES (10, 'Radius', 4, 4, 4);
INSERT INTO CHM_Values VALUES (10, 'Gold', 10, 30, 65);
INSERT INTO CHM_Values VALUES (10, 'GoldPerTile', 2, 2, 2);
INSERT INTO CHM_Values VALUES (10, 'MaxGold', 36, 75, 145);
INSERT INTO CHM_Triggers VALUES (10, 'Use');
INSERT INTO CHM_Triggers VALUES (10, 'PlotRevealed');

-- S11  PocketTreasury
INSERT INTO CHM_Augments VALUES (11, 'S11', 'SILVER', 0, NULL, 0, 0, 0, 'PocketTreasury');
INSERT INTO CHM_Values VALUES (11, 'Gold', 55, 110, 210);
INSERT INTO CHM_Triggers VALUES (11, 'Picked');

-- S12  CurrentResearch
INSERT INTO CHM_Augments VALUES (12, 'S12', 'SILVER', 255, NULL, 0, 0, 0, 'CurrentResearch');
INSERT INTO CHM_Values VALUES (12, 'Science', 20, 48, 115);
INSERT INTO CHM_Triggers VALUES (12, 'Picked');

-- S13  WildwoodForage
INSERT INTO CHM_Augments VALUES (13, 'S13', 'SILVER', 255, NULL, 0, 0, 0, 'WildwoodForage');
INSERT INTO CHM_Values VALUES (13, 'PlotYield', 1, 1, 1);
INSERT INTO CHM_Values VALUES (13, 'Gold', 10, 10, 10);
INSERT INTO CHM_Triggers VALUES (13, 'Picked');
INSERT INTO CHM_Triggers VALUES (13, 'PlotYield');
INSERT INTO CHM_References VALUES (13, 'FEATURE_FOREST');
INSERT INTO CHM_References VALUES (13, 'FEATURE_JUNGLE');

-- G144 RiverFarms (ID 14, shown as S14 until the 2026-12-11 audit)
INSERT INTO CHM_Augments VALUES (14, 'G144', 'GOLD', 255, NULL, 0, 0, 0, 'RiverFarms');
INSERT INTO CHM_Values VALUES (14, 'PlotYield', 1, 1, 1);
INSERT INTO CHM_Values VALUES (14, 'Gold', 0, 0, 0);
INSERT INTO CHM_Triggers VALUES (14, 'Picked');
INSERT INTO CHM_Triggers VALUES (14, 'PlotYield');
INSERT INTO CHM_References VALUES (14, 'IMPROVEMENT_FARM');

-- S15  ShareExperience
INSERT INTO CHM_Augments VALUES (15, 'S15', 'SILVER', 0, NULL, 0, 0, 0, 'ShareExperience');
INSERT INTO CHM_Values VALUES (15, 'Experience', 10, 15, 20);
INSERT INTO CHM_Values VALUES (15, 'SharePercent', 50, 50, 50);
INSERT INTO CHM_Values VALUES (15, 'Radius', 2, 2, 2);
INSERT INTO CHM_Triggers VALUES (15, 'Use');

-- G135 ProductiveHerds (ID 16)
INSERT INTO CHM_Augments VALUES (16, 'G135', 'GOLD', 255, NULL, 0, 0, 0, 'ProductiveHerds');
INSERT INTO CHM_Values VALUES (16, 'PlotYield', 1, 1, 1);
INSERT INTO CHM_Values VALUES (16, 'Gold', 0, 0, 0);
INSERT INTO CHM_Values VALUES (16, 'PlotGold', 1, 1, 1);
INSERT INTO CHM_Triggers VALUES (16, 'Picked');
INSERT INTO CHM_Triggers VALUES (16, 'PlotYield');
INSERT INTO CHM_References VALUES (16, 'IMPROVEMENT_PASTURE');
INSERT INTO CHM_References VALUES (16, 'IMPROVEMENT_CAMP');

-- S17  PurchaseRefund
INSERT INTO CHM_Augments VALUES (17, 'S17', 'SILVER', 255, NULL, 0, 0, 0, 'PurchaseRefund');
INSERT INTO CHM_Values VALUES (17, 'Purchases', 3, 3, 3);
INSERT INTO CHM_Values VALUES (17, 'RefundPercent', 30, 30, 30);
INSERT INTO CHM_Values VALUES (17, 'MaxRefund', 100, 100, 100);
INSERT INTO CHM_Triggers VALUES (17, 'Purchased');

-- S18  ScholarCity
INSERT INTO CHM_Augments VALUES (18, 'S18', 'SILVER', 14, NULL, 0, 0, 0, 'ScholarCity');
INSERT INTO CHM_Values VALUES (18, 'Science', 1, 1, 1);
INSERT INTO CHM_Values VALUES (18, 'Culture', 1, 1, 1);
INSERT INTO CHM_Values VALUES (18, 'BuildingBonus', 1, 1, 1);
INSERT INTO CHM_Triggers VALUES (18, 'CityYield');

-- S19  BarbarianBounties
INSERT INTO CHM_Augments VALUES (19, 'S19', 'SILVER', 7, NULL, 1, 0, 0, 'BarbarianBounties');
INSERT INTO CHM_Values VALUES (19, 'Gold', 20, 35, 55);
INSERT INTO CHM_Values VALUES (19, 'Kills', 2, 2, 2);
INSERT INTO CHM_Triggers VALUES (19, 'Picked');
INSERT INTO CHM_Triggers VALUES (19, 'UnitKilled');

-- S20  InfluenceAndGold
INSERT INTO CHM_Augments VALUES (20, 'S20', 'SILVER', 255, NULL, 0, 1, 0, 'InfluenceAndGold');
INSERT INTO CHM_Values VALUES (20, 'Influence', 35, 35, 35);
INSERT INTO CHM_Triggers VALUES (20, 'Use');

-- S21  MealVoucher
INSERT INTO CHM_Augments VALUES (21, 'S21', 'SILVER', 63, NULL, 0, 0, 0, 'MealVoucher');
INSERT INTO CHM_Values VALUES (21, 'Gold', 50, 50, 50);
INSERT INTO CHM_Triggers VALUES (21, 'Picked');

-- S22  UnitUpgradeCredit
INSERT INTO CHM_Augments VALUES (22, 'S22', 'SILVER', 255, NULL, 0, 0, 0, 'UnitUpgradeCredit');
INSERT INTO CHM_Values VALUES (22, 'Gold', 80, 160, 320);
INSERT INTO CHM_Triggers VALUES (22, 'UpgradeQuote');
INSERT INTO CHM_Triggers VALUES (22, 'UnitUpgraded');

-- S23  TwoBuildingCredits
INSERT INTO CHM_Augments VALUES (23, 'S23', 'SILVER', 0, NULL, 0, 0, 0, 'TwoBuildingCredits');
INSERT INTO CHM_Values VALUES (23, 'Cities', 2, 2, 2);
INSERT INTO CHM_Values VALUES (23, 'Production', 8, 16, 32);
INSERT INTO CHM_Triggers VALUES (23, 'Picked');
INSERT INTO CHM_Triggers VALUES (23, 'CapitalReady');
INSERT INTO CHM_Triggers VALUES (23, 'ProductionApplied');

-- S24  RoadTolls
INSERT INTO CHM_Augments VALUES (24, 'S24', 'SILVER', 255, NULL, 0, 0, 0, 'RoadTolls');
INSERT INTO CHM_Values VALUES (24, 'PlotYield', 1, 1, 1);
INSERT INTO CHM_Values VALUES (24, 'Gold', 12, 12, 12);
INSERT INTO CHM_Triggers VALUES (24, 'Picked');
INSERT INTO CHM_Triggers VALUES (24, 'PlotYield');
INSERT INTO CHM_References VALUES (24, 'ROUTE_ROAD');
INSERT INTO CHM_References VALUES (24, 'ROUTE_RAILROAD');

-- S25  NextPolicyCulture
INSERT INTO CHM_Augments VALUES (25, 'S25', 'SILVER', 255, NULL, 0, 0, 0, 'NextPolicyCulture');
INSERT INTO CHM_Values VALUES (25, 'PolicyCostPercent', 15, 15, 15);
INSERT INTO CHM_Values VALUES (25, 'BaseCulture', 15, 15, 15);
INSERT INTO CHM_Triggers VALUES (25, 'Picked');

-- S26  RestoreAndFortifyCity
INSERT INTO CHM_Augments VALUES (26, 'S26', 'SILVER', 248, NULL, 0, 0, 0, 'RestoreAndFortifyCity');
INSERT INTO CHM_Values VALUES (26, 'Food', 1, 1, 1);
INSERT INTO CHM_Values VALUES (26, 'Production', 1, 1, 1);
INSERT INTO CHM_Values VALUES (26, 'Culture', 1, 1, 1);
INSERT INTO CHM_Triggers VALUES (26, 'Use');
INSERT INTO CHM_Triggers VALUES (26, 'CityYield');

-- S27  MilitaryProductionCredit
INSERT INTO CHM_Augments VALUES (27, 'S27', 'SILVER', 255, NULL, 0, 0, 0, 'MilitaryProductionCredit');
INSERT INTO CHM_Values VALUES (27, 'Turns', 10, 10, 10);
INSERT INTO CHM_Values VALUES (27, 'ProductionPercent', 50, 50, 50);
INSERT INTO CHM_Triggers VALUES (27, 'Use');
INSERT INTO CHM_Triggers VALUES (27, 'ProductionOrder');

-- S28  ThirdAttack
INSERT INTO CHM_Augments VALUES (28, 'S28', 'SILVER', 0, NULL, 0, 0, 0, 'ThirdAttack');
INSERT INTO CHM_Values VALUES (28, 'Units', 1, 2, 3);
INSERT INTO CHM_Values VALUES (28, 'EveryNthAttack', 3, 3, 3);
INSERT INTO CHM_Values VALUES (28, 'AttackPercent', 25, 25, 25);
INSERT INTO CHM_Triggers VALUES (28, 'Use');
INSERT INTO CHM_Triggers VALUES (28, 'AttackStarted');
INSERT INTO CHM_Triggers VALUES (28, 'CombatStrength');
INSERT INTO CHM_Triggers VALUES (28, 'UnitUpgraded');

-- S29  OwnedBeacon
INSERT INTO CHM_Augments VALUES (29, 'S29', 'SILVER', 62, NULL, 0, 0, 0, 'OwnedBeacon');
INSERT INTO CHM_Values VALUES (29, 'Radius', 3, 3, 3);
INSERT INTO CHM_Values VALUES (29, 'Beacons', 3, 3, 3);
INSERT INTO CHM_Values VALUES (29, 'Cooldown', 10, 10, 10);
INSERT INTO CHM_Triggers VALUES (29, 'Use');
INSERT INTO CHM_Triggers VALUES (29, 'PlotOwnershipChanged');

-- S30  ScienceAsFaith
INSERT INTO CHM_Augments VALUES (30, 'S30', 'SILVER', 255, NULL, 0, 0, 0, 'ScienceAsFaith');
INSERT INTO CHM_Values VALUES (30, 'ScienceTurns', 1, 1, 1);
INSERT INTO CHM_Values VALUES (30, 'MinPayout', 20, 45, 80);
INSERT INTO CHM_Values VALUES (30, 'MaxPayout', 45, 100, 190);
INSERT INTO CHM_Triggers VALUES (30, 'Picked');
INSERT INTO CHM_Triggers VALUES (30, 'TurnYieldRecorded');

-- G01  AgileWorker
INSERT INTO CHM_Augments VALUES (31, 'G01', 'GOLD', 3, NULL, 0, 0, 0, 'AgileWorker');
INSERT INTO CHM_Values VALUES (31, 'Workers', 2, 2, 2);
INSERT INTO CHM_Values VALUES (31, 'Moves', 1, 1, 1);
INSERT INTO CHM_Triggers VALUES (31, 'Picked');
INSERT INTO CHM_Triggers VALUES (31, 'CapitalReady');
INSERT INTO CHM_References VALUES (31, 'UNITCLASS_WORKER');

-- G02  ScoutPair
INSERT INTO CHM_Augments VALUES (32, 'G02', 'GOLD', 3, NULL, 0, 0, 0, 'ScoutPair');
INSERT INTO CHM_Values VALUES (32, 'Scouts', 2, 2, 2);
INSERT INTO CHM_Triggers VALUES (32, 'Picked');
INSERT INTO CHM_Triggers VALUES (32, 'CapitalReady');
INSERT INTO CHM_References VALUES (32, 'UNIT_SCOUT');
INSERT INTO CHM_References VALUES (32, 'PROMOTION_GOODY_HUT_PICKER');

-- G03  CapitalGrowthProduction
INSERT INTO CHM_Augments VALUES (33, 'G03', 'GOLD', 3, NULL, 0, 0, 0, 'CapitalGrowthProduction');
INSERT INTO CHM_Values VALUES (33, 'Food', 2, 2, 2);
INSERT INTO CHM_Values VALUES (33, 'Growths', 5, 5, 5);
INSERT INTO CHM_Values VALUES (33, 'Production', 10, 10, 10);
INSERT INTO CHM_Triggers VALUES (33, 'Picked');
INSERT INTO CHM_Triggers VALUES (33, 'PopulationGrew');
INSERT INTO CHM_Triggers VALUES (33, 'CityYield');

-- G04  OrdinaryBuildingCity
INSERT INTO CHM_Augments VALUES (34, 'G04', 'GOLD', 254, NULL, 0, 0, 0, 'OrdinaryBuildingCity');
INSERT INTO CHM_Values VALUES (34, 'BuildingPercent', 30, 30, 30);
INSERT INTO CHM_Values VALUES (34, 'CityProduction', 5, 5, 5);
INSERT INTO CHM_Values VALUES (34, 'Cooldown', 15, 15, 15);
INSERT INTO CHM_Triggers VALUES (34, 'Use');
INSERT INTO CHM_Triggers VALUES (34, 'BuildingAllowed');
INSERT INTO CHM_Triggers VALUES (34, 'ProductionApplied');

-- G05  GiftCavalry
INSERT INTO CHM_Augments VALUES (35, 'G05', 'GOLD', 255, NULL, 0, 0, 0, 'GiftCavalry');
INSERT INTO CHM_Values VALUES (35, 'Horses', 2, 2, 2);
INSERT INTO CHM_Values VALUES (35, 'Units', 1, 2, 1);
INSERT INTO CHM_Triggers VALUES (35, 'Picked');
INSERT INTO CHM_Triggers VALUES (35, 'CapitalReady');
INSERT INTO CHM_References VALUES (35, 'RESOURCE_HORSE');
INSERT INTO CHM_References VALUES (35, 'UNITCLASS_HORSEMAN');

-- G06  CapitalLibraryBounty
INSERT INTO CHM_Augments VALUES (36, 'G06', 'GOLD', 255, 'CIVILIZATION_ASSYRIA', 0, 0, 0, 'CapitalLibraryBounty');
INSERT INTO CHM_Values VALUES (36, 'Gold', 30, 30, 30);
INSERT INTO CHM_Triggers VALUES (36, 'Picked');
INSERT INTO CHM_Triggers VALUES (36, 'BuildingConstructed');
INSERT INTO CHM_Triggers VALUES (36, 'BuildingAllowed');
INSERT INTO CHM_References VALUES (36, 'BUILDINGCLASS_LIBRARY');
INSERT INTO CHM_References VALUES (36, 'BUILDING_PAPER_MAKER');
INSERT INTO CHM_References VALUES (36, 'BUILDING_LIBRARY');

-- G07  GoldenAgeCulture
INSERT INTO CHM_Augments VALUES (37, 'G07', 'GOLD', 255, NULL, 0, 0, 0, 'GoldenAgeCulture');
INSERT INTO CHM_Values VALUES (37, 'Culture', 25, 60, 120);
INSERT INTO CHM_Values VALUES (37, 'GoldenAges', 1, 1, 1);
INSERT INTO CHM_Triggers VALUES (37, 'Picked');

-- G08  FoundingClaims
INSERT INTO CHM_Augments VALUES (38, 'G08', 'GOLD', 15, NULL, 0, 0, 0, 'FoundingClaims');
INSERT INTO CHM_Values VALUES (38, 'Cities', 3, 3, 3);
INSERT INTO CHM_Values VALUES (38, 'PlotsPerCity', 5, 5, 5);
INSERT INTO CHM_Values VALUES (38, 'DiscountPercent', 20, 20, 20);
INSERT INTO CHM_Triggers VALUES (38, 'Picked');
INSERT INTO CHM_Triggers VALUES (38, 'CityFounded');
INSERT INTO CHM_Triggers VALUES (38, 'PlotPurchaseQuote');

-- G09  BorrowPyramid
INSERT INTO CHM_Augments VALUES (39, 'G09', 'GOLD', 255, 'CIVILIZATION_MAYA', 0, 0, 0, 'BorrowPyramid');
INSERT INTO CHM_Values VALUES (39, 'CapitalGrant', 1, 1, 1);
INSERT INTO CHM_Triggers VALUES (39, 'Picked');
INSERT INTO CHM_Triggers VALUES (39, 'TechnologyAcquired');
INSERT INTO CHM_Triggers VALUES (39, 'BuildingAllowed');
INSERT INTO CHM_Triggers VALUES (39, 'CityFounded');
INSERT INTO CHM_References VALUES (39, 'TECH_POTTERY');
INSERT INTO CHM_References VALUES (39, 'BUILDING_MAYA_PYRAMID');
INSERT INTO CHM_References VALUES (39, 'BUILDING_SHRINE');
INSERT INTO CHM_References VALUES (39, 'BUILDINGCLASS_SHRINE');

-- G10  ArcherConversion
INSERT INTO CHM_Augments VALUES (40, 'G10', 'GOLD', 0, NULL, 0, 0, 0, 'ArcherConversion');
INSERT INTO CHM_Values VALUES (40, 'Archers', 1, 1, 1);
INSERT INTO CHM_Values VALUES (40, 'Converts', 1, 1, 1);
INSERT INTO CHM_Values VALUES (40, 'HitPoints', 10, 10, 10);
INSERT INTO CHM_Values VALUES (40, 'PerUnitPerTurn', 1, 1, 1);
INSERT INTO CHM_Triggers VALUES (40, 'Picked');
INSERT INTO CHM_Triggers VALUES (40, 'Use');
INSERT INTO CHM_Triggers VALUES (40, 'MeleeResolved');
INSERT INTO CHM_References VALUES (40, 'UNITCLASS_ARCHER');

-- G11  TreasuryInterest
INSERT INTO CHM_Augments VALUES (41, 'G11', 'GOLD', 254, NULL, 0, 0, 0, 'TreasuryInterest');
INSERT INTO CHM_Values VALUES (41, 'InterestPercent', 4, 4, 4);
INSERT INTO CHM_Triggers VALUES (41, 'TurnStarted');

-- G12  MineFood
INSERT INTO CHM_Augments VALUES (42, 'G12', 'GOLD', 255, NULL, 0, 0, 0, 'MineFood');
INSERT INTO CHM_Values VALUES (42, 'Gold', 1, 1, 1);
INSERT INTO CHM_Triggers VALUES (42, 'Picked');
INSERT INTO CHM_Triggers VALUES (42, 'PlotYield');
INSERT INTO CHM_References VALUES (42, 'IMPROVEMENT_MINE');
INSERT INTO CHM_References VALUES (42, 'IMPROVEMENT_QUARRY');

-- G13  ReassignCityProduction
INSERT INTO CHM_Augments VALUES (43, 'G13', 'GOLD', 0, NULL, 0, 0, 0, 'ReassignCityProduction');
INSERT INTO CHM_Values VALUES (43, 'Production', 3, 6, 10);
INSERT INTO CHM_Triggers VALUES (43, 'Use');
INSERT INTO CHM_Triggers VALUES (43, 'CityYield');
INSERT INTO CHM_Triggers VALUES (43, 'TurnStarted');

-- G14  VeteranUpgrades
INSERT INTO CHM_Augments VALUES (44, 'G14', 'GOLD', 255, NULL, 0, 0, 0, 'VeteranUpgrades');
INSERT INTO CHM_Values VALUES (44, 'Experience', 15, 15, 15);
INSERT INTO CHM_Values VALUES (44, 'DiscountPercent', 25, 25, 25);
INSERT INTO CHM_Triggers VALUES (44, 'UnitTrained');
INSERT INTO CHM_Triggers VALUES (44, 'UpgradeQuote');

-- G15  VictoryHealing
INSERT INTO CHM_Augments VALUES (45, 'G15', 'GOLD', 255, NULL, 0, 0, 0, 'VictoryHealing');
INSERT INTO CHM_Values VALUES (45, 'ExtraHealing', 7, 7, 7);
INSERT INTO CHM_Values VALUES (45, 'OnKillHealing', 12, 12, 12);
INSERT INTO CHM_Values VALUES (45, 'PerUnitPerTurn', 1, 1, 1);
INSERT INTO CHM_Triggers VALUES (45, 'UnitHealed');
INSERT INTO CHM_Triggers VALUES (45, 'UnitKilled');

-- G16  FriendlyTradeProduction
INSERT INTO CHM_Augments VALUES (46, 'G16', 'GOLD', 255, NULL, 0, 0, 0, 'FriendlyTradeProduction');
INSERT INTO CHM_Values VALUES (46, 'Caravans', 1, 1, 1);
INSERT INTO CHM_Values VALUES (46, 'RouteSlots', 1, 1, 1);
INSERT INTO CHM_Values VALUES (46, 'OriginProduction', 2, 2, 2);
INSERT INTO CHM_Values VALUES (46, 'DestinationProduction', 2, 2, 2);
INSERT INTO CHM_Triggers VALUES (46, 'Picked');
INSERT INTO CHM_Triggers VALUES (46, 'TradeRouteChanged');
INSERT INTO CHM_Triggers VALUES (46, 'DiplomacyChanged');
INSERT INTO CHM_References VALUES (46, 'UNIT_CARAVAN');

-- G17  Eureka
INSERT INTO CHM_Augments VALUES (47, 'G17', 'GOLD', 255, NULL, 0, 0, 0, 'Eureka');
INSERT INTO CHM_Values VALUES (47, 'StartingCharges', 1, 1, 1);
INSERT INTO CHM_Values VALUES (47, 'ChargesPerEra', 1, 1, 1);
INSERT INTO CHM_Values VALUES (47, 'SciencePercent', 35, 35, 35);
INSERT INTO CHM_Values VALUES (47, 'PerTech', 1, 1, 1);
INSERT INTO CHM_Triggers VALUES (47, 'Use');
INSERT INTO CHM_Triggers VALUES (47, 'OrderCompleted');
INSERT INTO CHM_Triggers VALUES (47, 'EraEntered');

-- G18  WoodlandPoetry
INSERT INTO CHM_Augments VALUES (48, 'G18', 'GOLD', 255, NULL, 0, 0, 0, 'WoodlandPoetry');
INSERT INTO CHM_Values VALUES (48, 'PlotYield', 1, 1, 1);
INSERT INTO CHM_Triggers VALUES (48, 'Picked');
INSERT INTO CHM_Triggers VALUES (48, 'PlotYield');
INSERT INTO CHM_References VALUES (48, 'FEATURE_FOREST');
INSERT INTO CHM_References VALUES (48, 'FEATURE_JUNGLE');

-- G19  HuntWithInfantry
INSERT INTO CHM_Augments VALUES (49, 'G19', 'GOLD', 255, NULL, 0, 0, 0, 'HuntWithInfantry');
INSERT INTO CHM_Values VALUES (49, 'GoldPercent', 30, 30, 30);
INSERT INTO CHM_Values VALUES (49, 'Units', 1, 1, 1);
INSERT INTO CHM_Triggers VALUES (49, 'Picked');
INSERT INTO CHM_Triggers VALUES (49, 'UnitKilled');

-- G20  CityStatePatron
INSERT INTO CHM_Augments VALUES (50, 'G20', 'GOLD', 255, NULL, 0, 1, 0, 'CityStatePatron');
INSERT INTO CHM_Values VALUES (50, 'Influence', 90, 90, 90);
INSERT INTO CHM_Values VALUES (50, 'GiftInfluencePercent', 35, 35, 35);
INSERT INTO CHM_Triggers VALUES (50, 'Use');
INSERT INTO CHM_Triggers VALUES (50, 'MinorGoldGift');

-- G21  SettlerAndGranary
INSERT INTO CHM_Augments VALUES (51, 'G21', 'GOLD', 12, NULL, 0, 0, 0, 'SettlerAndGranary');
INSERT INTO CHM_Values VALUES (51, 'Settlers', 1, 1, 1);
INSERT INTO CHM_Values VALUES (51, 'Cities', 1, 1, 1);
INSERT INTO CHM_Triggers VALUES (51, 'Picked');
INSERT INTO CHM_Triggers VALUES (51, 'CapitalReady');
INSERT INTO CHM_Triggers VALUES (51, 'CityFounded');
INSERT INTO CHM_References VALUES (51, 'UNITCLASS_SETTLER');
INSERT INTO CHM_References VALUES (51, 'BUILDINGCLASS_GRANARY');
INSERT INTO CHM_References VALUES (51, 'BUILDINGCLASS_MONUMENT');

-- G22  WonderConsolation
INSERT INTO CHM_Augments VALUES (52, 'G22', 'GOLD', 255, NULL, 0, 0, 0, 'WonderConsolation');
INSERT INTO CHM_Values VALUES (52, 'ProductionPercent', 15, 15, 15);
INSERT INTO CHM_Values VALUES (52, 'RefundCulturePercent', 50, 50, 50);
INSERT INTO CHM_Triggers VALUES (52, 'ProductionApplied');
INSERT INTO CHM_Triggers VALUES (52, 'WonderLost');

-- G23  ScatterLuxuries
INSERT INTO CHM_Augments VALUES (53, 'G23', 'GOLD', 255, NULL, 0, 0, 0, 'ScatterLuxuries');
INSERT INTO CHM_Values VALUES (53, 'Luxuries', 3, 3, 3);
INSERT INTO CHM_Triggers VALUES (53, 'Picked');
INSERT INTO CHM_Triggers VALUES (53, 'CapitalReady');

-- G24  GlassCannon
INSERT INTO CHM_Augments VALUES (54, 'G24', 'GOLD', 255, NULL, 0, 0, 0, 'GlassCannon');
INSERT INTO CHM_Values VALUES (54, 'Units', 3, 3, 3);
INSERT INTO CHM_Values VALUES (54, 'AttackPercent', 100, 100, 100);
INSERT INTO CHM_Values VALUES (54, 'DamageTakenPercent', 50, 50, 50);
INSERT INTO CHM_References VALUES (54, 'PROMOTION_CHM_GLASS_CANNON');
INSERT INTO CHM_Triggers VALUES (54, 'CombatStrength');
INSERT INTO CHM_Triggers VALUES (54, 'DamageTaken');
INSERT INTO CHM_Triggers VALUES (54, 'UnitUpgraded');
INSERT INTO CHM_Triggers VALUES (54, 'UnitTrained');

-- G25  HillsideHarvest
INSERT INTO CHM_Augments VALUES (55, 'G25', 'GOLD', 255, NULL, 0, 0, 0, 'HillsideHarvest');
INSERT INTO CHM_Values VALUES (55, 'PlotYield', 1, 1, 1);
INSERT INTO CHM_Values VALUES (55, 'Happiness', 2, 2, 2);
INSERT INTO CHM_Triggers VALUES (55, 'Picked');
INSERT INTO CHM_Triggers VALUES (55, 'PlotYield');

-- G26  SupplyBox
INSERT INTO CHM_Augments VALUES (56, 'G26', 'GOLD', 255, NULL, 0, 0, 0, 'SupplyBox');
INSERT INTO CHM_Values VALUES (56, 'Food', 25, 60, 110);
INSERT INTO CHM_Values VALUES (56, 'Gold', 95, 220, 400);
INSERT INTO CHM_Values VALUES (56, 'Production', 36, 90, 170);
INSERT INTO CHM_Values VALUES (56, 'Culture', 35, 90, 180);
INSERT INTO CHM_Values VALUES (56, 'Faith', 35, 90, 180);
INSERT INTO CHM_Values VALUES (56, 'Science', 30, 75, 150);
INSERT INTO CHM_Triggers VALUES (56, 'OfferGenerated');
INSERT INTO CHM_Triggers VALUES (56, 'Picked');
INSERT INTO CHM_Triggers VALUES (56, 'CapitalReady');

-- G27  BorrowLongbow
INSERT INTO CHM_Augments VALUES (57, 'G27', 'GOLD', 255, 'CIVILIZATION_ENGLAND', 0, 0, 0, 'BorrowLongbow');
INSERT INTO CHM_Values VALUES (57, 'Units', 1, 1, 1);
INSERT INTO CHM_Values VALUES (57, 'RangePromotions', 1, 1, 1);
INSERT INTO CHM_Triggers VALUES (57, 'Picked');
INSERT INTO CHM_Triggers VALUES (57, 'TechnologyAcquired');
INSERT INTO CHM_Triggers VALUES (57, 'UnitAllowed');
INSERT INTO CHM_Triggers VALUES (57, 'UnitTrained');
INSERT INTO CHM_References VALUES (57, 'TECH_MACHINERY');
INSERT INTO CHM_References VALUES (57, 'UNIT_ENGLISH_LONGBOWMAN');
INSERT INTO CHM_References VALUES (57, 'UNITCLASS_CROSSBOW');

-- G28  PlantCapitalForests
INSERT INTO CHM_Augments VALUES (58, 'G28', 'GOLD', 0, NULL, 0, 0, 0, 'PlantCapitalForests');
INSERT INTO CHM_Values VALUES (58, 'PlotYield', 1, 1, 1);
INSERT INTO CHM_Values VALUES (58, 'Forests', 1, 2, 3);
INSERT INTO CHM_Values VALUES (58, 'Radius', 3, 3, 3);
INSERT INTO CHM_Values VALUES (58, 'MissingGold', 25, 25, 25);
INSERT INTO CHM_Triggers VALUES (58, 'Picked');
INSERT INTO CHM_Triggers VALUES (58, 'PlotYield');
INSERT INTO CHM_Triggers VALUES (58, 'CapitalReady');
INSERT INTO CHM_References VALUES (58, 'FEATURE_FOREST');

-- G29  FreeMilitaryUpgrades
INSERT INTO CHM_Augments VALUES (59, 'G29', 'GOLD', 255, NULL, 0, 0, 0, 'FreeMilitaryUpgrades');
INSERT INTO CHM_Values VALUES (59, 'Upgrades', 5, 5, 5);
INSERT INTO CHM_Triggers VALUES (59, 'UpgradeQuote');
INSERT INTO CHM_Triggers VALUES (59, 'UnitUpgraded');

-- G30  ScienceToCulture
INSERT INTO CHM_Augments VALUES (60, 'G30', 'GOLD', 255, NULL, 0, 0, 0, 'ScienceToCulture');
INSERT INTO CHM_Values VALUES (60, 'ScienceTurns', 1, 1, 1);
INSERT INTO CHM_Values VALUES (60, 'MinScience', 12, 30, 60);
INSERT INTO CHM_Values VALUES (60, 'CulturePercent', 8, 8, 8);
INSERT INTO CHM_Values VALUES (60, 'MaxCulture', 30, 30, 30);
INSERT INTO CHM_Triggers VALUES (60, 'Picked');
INSERT INTO CHM_Triggers VALUES (60, 'TechnologyResearched');
INSERT INTO CHM_Triggers VALUES (60, 'TurnYieldRecorded');

-- P01  FirstSettlements
INSERT INTO CHM_Augments VALUES (61, 'P01', 'PRISMATIC', 3, NULL, 0, 0, 0, 'FirstSettlements');
INSERT INTO CHM_Values VALUES (61, 'Settlers', 1, 1, 1);
INSERT INTO CHM_Values VALUES (61, 'Cities', 2, 2, 2);
INSERT INTO CHM_Triggers VALUES (61, 'Picked');
INSERT INTO CHM_Triggers VALUES (61, 'CityFounded');
INSERT INTO CHM_References VALUES (61, 'UNITCLASS_SETTLER');
INSERT INTO CHM_References VALUES (61, 'BUILDINGCLASS_LIBRARY');
INSERT INTO CHM_References VALUES (61, 'BUILDINGCLASS_GRANARY');

-- P02  SingleCapital
INSERT INTO CHM_Augments VALUES (62, 'P02', 'PRISMATIC', 3, NULL, 0, 0, 0, 'SingleCapital');
INSERT INTO CHM_Values VALUES (62, 'Population', 3, 3, 3);
INSERT INTO CHM_Values VALUES (62, 'FoodPercent', 35, 35, 35);
INSERT INTO CHM_Values VALUES (62, 'ProductionPercent', 30, 30, 30);
INSERT INTO CHM_Values VALUES (62, 'Plots', 3, 3, 3);
INSERT INTO CHM_Triggers VALUES (62, 'Picked');
INSERT INTO CHM_Triggers VALUES (62, 'CityYield');
INSERT INTO CHM_Triggers VALUES (62, 'CityOwnershipChanged');

-- P03  FleetLandUnits
INSERT INTO CHM_Augments VALUES (63, 'P03', 'PRISMATIC', 255, NULL, 0, 0, 0, 'FleetLandUnits');
INSERT INTO CHM_Values VALUES (63, 'Scouts', 1, 1, 1);
INSERT INTO CHM_Values VALUES (63, 'Infantry', 1, 1, 1);
INSERT INTO CHM_Values VALUES (63, 'Moves', 1, 1, 1);
INSERT INTO CHM_Triggers VALUES (63, 'Picked');
INSERT INTO CHM_Triggers VALUES (63, 'CapitalReady');
INSERT INTO CHM_Triggers VALUES (63, 'UnitCreated');
INSERT INTO CHM_Triggers VALUES (63, 'UnitUpgraded');
INSERT INTO CHM_References VALUES (63, 'UNIT_SHOSHONE_PATHFINDER');

-- P04  DesertHillYields
INSERT INTO CHM_Augments VALUES (64, 'P04', 'PRISMATIC', 255, NULL, 0, 0, 0, 'DesertHillYields');
INSERT INTO CHM_Values VALUES (64, 'DesertYield', 1, 1, 1);
INSERT INTO CHM_Triggers VALUES (64, 'Picked');
INSERT INTO CHM_Triggers VALUES (64, 'PlotYield');
INSERT INTO CHM_References VALUES (64, 'TERRAIN_DESERT');
INSERT INTO CHM_References VALUES (64, 'FEATURE_FLOOD_PLAINS');

-- P05  EngineerAndCapitalWonders
INSERT INTO CHM_Augments VALUES (65, 'P05', 'PRISMATIC', 255, NULL, 0, 0, 0, 'EngineerAndCapitalWonders');
INSERT INTO CHM_Values VALUES (65, 'Engineers', 1, 1, 1);
INSERT INTO CHM_Values VALUES (65, 'WonderPercent', 25, 25, 25);
INSERT INTO CHM_Triggers VALUES (65, 'Picked');
INSERT INTO CHM_Triggers VALUES (65, 'CapitalReady');
INSERT INTO CHM_Triggers VALUES (65, 'ProductionApplied');
INSERT INTO CHM_References VALUES (65, 'UNITCLASS_ENGINEER');

-- P06  GiftScientist
INSERT INTO CHM_Augments VALUES (66, 'P06', 'PRISMATIC', 255, NULL, 0, 0, 0, 'GiftScientist');
INSERT INTO CHM_Values VALUES (66, 'Scientists', 1, 1, 1);
INSERT INTO CHM_Values VALUES (66, 'ReplacementScientists', 1, 1, 1);
INSERT INTO CHM_Values VALUES (66, 'AcademyScience', 3, 3, 3);
INSERT INTO CHM_Values VALUES (66, 'Delay', 5, 5, 5);
INSERT INTO CHM_Triggers VALUES (66, 'Picked');
INSERT INTO CHM_Triggers VALUES (66, 'GreatPersonUsed');
INSERT INTO CHM_Triggers VALUES (66, 'PlotYield');
INSERT INTO CHM_Triggers VALUES (66, 'TurnYieldRecorded');
INSERT INTO CHM_References VALUES (66, 'UNITCLASS_SCIENTIST');
INSERT INTO CHM_References VALUES (66, 'IMPROVEMENT_ACADEMY');

-- P07  BorrowSolidarity
INSERT INTO CHM_Augments VALUES (67, 'P07', 'PRISMATIC', 255, 'CIVILIZATION_POLAND', 0, 0, 0, 'BorrowSolidarity');
INSERT INTO CHM_Values VALUES (67, 'FreePolicies', 1, 1, 2);
INSERT INTO CHM_Values VALUES (67, 'PoliciesPerEra', 1, 1, 1);
INSERT INTO CHM_Triggers VALUES (67, 'Picked');
INSERT INTO CHM_Triggers VALUES (67, 'EraEntered');

-- P08  CopyMilitaryUnits
INSERT INTO CHM_Augments VALUES (68, 'P08', 'PRISMATIC', 0, NULL, 0, 0, 0, 'CopyMilitaryUnits');
INSERT INTO CHM_Values VALUES (68, 'Copies', 2, 3, 4);
INSERT INTO CHM_Values VALUES (68, 'PerUnitClass', 1, 1, 1);
INSERT INTO CHM_Triggers VALUES (68, 'Use');

-- P09  ProphetAndHolySites
INSERT INTO CHM_Augments VALUES (69, 'P09', 'PRISMATIC', 252, NULL, 0, 0, 0, 'ProphetAndHolySites');
INSERT INTO CHM_Values VALUES (69, 'Prophets', 1, 1, 1);
INSERT INTO CHM_Values VALUES (69, 'Faith', 65, 130, 260);
INSERT INTO CHM_Values VALUES (69, 'Food', 3, 3, 3);
INSERT INTO CHM_Values VALUES (69, 'Production', 3, 3, 3);
INSERT INTO CHM_Triggers VALUES (69, 'Picked');
INSERT INTO CHM_Triggers VALUES (69, 'CapitalReady');
INSERT INTO CHM_Triggers VALUES (69, 'PlotYield');
INSERT INTO CHM_References VALUES (69, 'UNITCLASS_PROPHET');
INSERT INTO CHM_References VALUES (69, 'IMPROVEMENT_HOLY_SITE');

-- P10  CapitalPopulationBounty
INSERT INTO CHM_Augments VALUES (70, 'P10', 'PRISMATIC', 3, NULL, 0, 0, 0, 'CapitalPopulationBounty');
INSERT INTO CHM_Values VALUES (70, 'Population', 2, 2, 2);
INSERT INTO CHM_Values VALUES (70, 'Food', 15, 30, 60);
INSERT INTO CHM_Values VALUES (70, 'Science', 12, 24, 48);
INSERT INTO CHM_Values VALUES (70, 'Gold', 12, 24, 48);
INSERT INTO CHM_Triggers VALUES (70, 'Picked');
INSERT INTO CHM_Triggers VALUES (70, 'PopulationGrew');

-- P11  BuyWonder
INSERT INTO CHM_Augments VALUES (71, 'P11', 'PRISMATIC', 255, NULL, 0, 0, 0, 'BuyWonder');
INSERT INTO CHM_Values VALUES (71, 'Gold', 100, 240, 450);
INSERT INTO CHM_Values VALUES (71, 'PerEra', 1, 1, 1);
INSERT INTO CHM_Values VALUES (71, 'GoldPerProduction', 2, 2, 2);
INSERT INTO CHM_Triggers VALUES (71, 'Picked');
INSERT INTO CHM_Triggers VALUES (71, 'Use');

-- P12  BorrowPersianGoldenAge
INSERT INTO CHM_Augments VALUES (72, 'P12', 'PRISMATIC', 255, 'CIVILIZATION_PERSIA', 0, 0, 0, 'BorrowPersianGoldenAge');
INSERT INTO CHM_Values VALUES (72, 'GoldenAges', 1, 1, 1);
INSERT INTO CHM_Values VALUES (72, 'LengthPercent', 50, 50, 50);
INSERT INTO CHM_Values VALUES (72, 'Moves', 1, 1, 1);
INSERT INTO CHM_Values VALUES (72, 'StrengthPercent', 10, 10, 10);
INSERT INTO CHM_Triggers VALUES (72, 'Picked');
INSERT INTO CHM_Triggers VALUES (72, 'GoldenAgeStarted');
INSERT INTO CHM_Triggers VALUES (72, 'CombatStrength');
INSERT INTO CHM_Triggers VALUES (72, 'UnitMovement');

-- P13  BorrowTerraceFarm
INSERT INTO CHM_Augments VALUES (73, 'P13', 'PRISMATIC', 255, 'CIVILIZATION_INCA', 0, 0, 0, 'BorrowTerraceFarm');
INSERT INTO CHM_Values VALUES (73, 'Workers', 1, 1, 1);
INSERT INTO CHM_Triggers VALUES (73, 'Picked');
INSERT INTO CHM_Triggers VALUES (73, 'BuildAllowed');
INSERT INTO CHM_Triggers VALUES (73, 'WorkerBuild');
INSERT INTO CHM_Triggers VALUES (73, 'PlotYield');
INSERT INTO CHM_References VALUES (73, 'TECH_CONSTRUCTION');
INSERT INTO CHM_References VALUES (73, 'UNITCLASS_WORKER');
INSERT INTO CHM_References VALUES (73, 'IMPROVEMENT_TERRACE_FARM');

-- P14  ResurrectLandUnits
INSERT INTO CHM_Augments VALUES (74, 'P14', 'PRISMATIC', 255, NULL, 0, 0, 0, 'ResurrectLandUnits');
INSERT INTO CHM_Values VALUES (74, 'Charges', 6, 6, 6);
INSERT INTO CHM_Values VALUES (74, 'DelayTurns', 1, 1, 1);
INSERT INTO CHM_Triggers VALUES (74, 'UnitDiedInCombat');
INSERT INTO CHM_Triggers VALUES (74, 'TurnStarted');

-- P15  CityTeleport
INSERT INTO CHM_Augments VALUES (75, 'P15', 'PRISMATIC', 255, NULL, 0, 0, 0, 'CityTeleport');
INSERT INTO CHM_Values VALUES (75, 'Infantry', 1, 2, 3);
INSERT INTO CHM_Values VALUES (75, 'UsesPerTurn', 2, 2, 2);
INSERT INTO CHM_Triggers VALUES (75, 'Picked');
INSERT INTO CHM_Triggers VALUES (75, 'Use');

-- P16  SecondShot
INSERT INTO CHM_Augments VALUES (76, 'P16', 'PRISMATIC', 255, NULL, 0, 0, 0, 'SecondShot');
INSERT INTO CHM_Values VALUES (76, 'Units', 5, 5, 5);
INSERT INTO CHM_Values VALUES (76, 'Moves', 1, 1, 1);
INSERT INTO CHM_References VALUES (76, 'PROMOTION_LOGISTICS');
INSERT INTO CHM_Triggers VALUES (76, 'UnitTrained');
INSERT INTO CHM_Triggers VALUES (76, 'UnitUpgraded');

-- P17  TwinBuildings
INSERT INTO CHM_Augments VALUES (77, 'P17', 'PRISMATIC', 255, NULL, 0, 0, 0, 'TwinBuildings');
INSERT INTO CHM_Values VALUES (77, 'Cities', 2, 2, 2);
INSERT INTO CHM_Values VALUES (77, 'Production', 5, 5, 5);
INSERT INTO CHM_Values VALUES (77, 'Cooldown', 15, 15, 15);
INSERT INTO CHM_Triggers VALUES (77, 'Use');
INSERT INTO CHM_Triggers VALUES (77, 'BuildingConstructed');

-- P18  ResearchAndGold
INSERT INTO CHM_Augments VALUES (78, 'P18', 'PRISMATIC', 255, NULL, 0, 0, 0, 'ResearchAndGold');
INSERT INTO CHM_Values VALUES (78, 'Technologies', 1, 1, 1);
INSERT INTO CHM_Values VALUES (78, 'GoldPercent', 100, 100, 100);
INSERT INTO CHM_Triggers VALUES (78, 'Use');

-- P19  MarkedBarbarianHunters
INSERT INTO CHM_Augments VALUES (79, 'P19', 'PRISMATIC', 0, NULL, 1, 0, 0, 'MarkedBarbarianHunters');
INSERT INTO CHM_Values VALUES (79, 'Infantry', 2, 2, 2);
INSERT INTO CHM_Values VALUES (79, 'StrengthPercent', 20, 20, 20);
INSERT INTO CHM_Values VALUES (79, 'Kills', 3, 3, 3);
INSERT INTO CHM_Values VALUES (79, 'PromotionsPerKill', 1, 1, 1);
INSERT INTO CHM_Triggers VALUES (79, 'Picked');
INSERT INTO CHM_Triggers VALUES (79, 'UnitKilled');
INSERT INTO CHM_Triggers VALUES (79, 'UnitUpgraded');

-- P20  CityStateAllies
INSERT INTO CHM_Augments VALUES (80, 'P20', 'PRISMATIC', 255, NULL, 0, 1, 0, 'CityStateAllies');
INSERT INTO CHM_Values VALUES (80, 'CityStates', 2, 2, 2);
INSERT INTO CHM_Values VALUES (80, 'Influence', 90, 90, 90);
INSERT INTO CHM_Values VALUES (80, 'YieldPercent', 25, 25, 25);
INSERT INTO CHM_Triggers VALUES (80, 'Use');
INSERT INTO CHM_Triggers VALUES (80, 'MinorAllyChanged');
INSERT INTO CHM_Triggers VALUES (80, 'CityYield');

-- P21  IndustrialImprovements
INSERT INTO CHM_Augments VALUES (81, 'P21', 'PRISMATIC', 255, NULL, 0, 0, 0, 'IndustrialImprovements');
INSERT INTO CHM_Values VALUES (81, 'PlotYield', 1, 1, 1);
INSERT INTO CHM_Values VALUES (81, 'Workers', 1, 1, 1);
INSERT INTO CHM_Triggers VALUES (81, 'Picked');
INSERT INTO CHM_Triggers VALUES (81, 'PlotYield');
INSERT INTO CHM_References VALUES (81, 'UNITCLASS_WORKER');
INSERT INTO CHM_References VALUES (81, 'IMPROVEMENT_MINE');
INSERT INTO CHM_References VALUES (81, 'IMPROVEMENT_QUARRY');

-- P22  BorrowRomanConstruction
INSERT INTO CHM_Augments VALUES (82, 'P22', 'PRISMATIC', 255, 'CIVILIZATION_ROME', 0, 0, 0, 'BorrowRomanConstruction');
INSERT INTO CHM_Values VALUES (82, 'ProductionPercent', 25, 25, 25);
INSERT INTO CHM_Values VALUES (82, 'Selections', 1, 1, 1);
INSERT INTO CHM_References VALUES (82, 'UNIT_ROMAN_LEGION');
INSERT INTO CHM_Triggers VALUES (82, 'Use');
INSERT INTO CHM_Triggers VALUES (82, 'ProductionApplied');

-- P23  ScientistAndEngineer
INSERT INTO CHM_Augments VALUES (83, 'P23', 'PRISMATIC', 252, NULL, 0, 0, 0, 'ScientistAndEngineer');
INSERT INTO CHM_Values VALUES (83, 'Scientists', 1, 1, 1);
INSERT INTO CHM_Values VALUES (83, 'Engineers', 1, 1, 1);
INSERT INTO CHM_Triggers VALUES (83, 'Picked');
INSERT INTO CHM_Triggers VALUES (83, 'CapitalReady');
INSERT INTO CHM_References VALUES (83, 'UNITCLASS_SCIENTIST');
INSERT INTO CHM_References VALUES (83, 'UNITCLASS_ENGINEER');

-- P24  RecruitArmy
INSERT INTO CHM_Augments VALUES (84, 'P24', 'PRISMATIC', 252, NULL, 0, 0, 0, 'RecruitArmy');
INSERT INTO CHM_Values VALUES (84, 'Troops', 2, 2, 2);
INSERT INTO CHM_Values VALUES (84, 'Generals', 1, 1, 1);
INSERT INTO CHM_Values VALUES (84, 'StrengthPercent', 20, 20, 20);
INSERT INTO CHM_References VALUES (84, 'UNIT_EGYPTIAN_WARCHARIOT');
INSERT INTO CHM_References VALUES (84, 'UNITCLASS_HORSEMAN');
INSERT INTO CHM_References VALUES (84, 'UNIT_MONGOLIAN_KESHIK');
INSERT INTO CHM_Triggers VALUES (84, 'Picked');
INSERT INTO CHM_Triggers VALUES (84, 'CapitalReady');
INSERT INTO CHM_Triggers VALUES (84, 'UnitUpgraded');
INSERT INTO CHM_References VALUES (84, 'UNIT_MONGOLIAN_KHAN');

-- P25  EmpirePopulationGrant
INSERT INTO CHM_Augments VALUES (85, 'P25', 'PRISMATIC', 252, NULL, 0, 0, 0, 'EmpirePopulationGrant');
INSERT INTO CHM_Values VALUES (85, 'Population', 1, 1, 1);
INSERT INTO CHM_Values VALUES (85, 'LargestCities', 2, 2, 2);
INSERT INTO CHM_Values VALUES (85, 'ExtraPopulation', 1, 1, 1);
INSERT INTO CHM_References VALUES (85, 'BUILDINGCLASS_MEDICAL_LAB');
INSERT INTO CHM_Triggers VALUES (85, 'Picked');
INSERT INTO CHM_References VALUES (85, 'BUILDINGCLASS_AQUEDUCT');

-- P26  GoldPurchaseProduction
INSERT INTO CHM_Augments VALUES (86, 'P26', 'PRISMATIC', 255, NULL, 0, 0, 0, 'GoldPurchaseProduction');
INSERT INTO CHM_Values VALUES (86, 'Gold', 240, 600, 1200);
INSERT INTO CHM_Values VALUES (86, 'PerTurn', 1, 1, 1);
INSERT INTO CHM_Values VALUES (86, 'ProductionPercent', 15, 15, 15);
INSERT INTO CHM_Triggers VALUES (86, 'Picked');
INSERT INTO CHM_Triggers VALUES (86, 'Purchased');

-- P27  EarlyAtomicBomb
INSERT INTO CHM_Augments VALUES (87, 'P27', 'PRISMATIC', 64, NULL, 0, 0, 1, 'EarlyAtomicBomb');
INSERT INTO CHM_Values VALUES (87, 'Uranium', 1, 1, 1);
INSERT INTO CHM_Values VALUES (87, 'EarlyBombs', 1, 1, 1);
INSERT INTO CHM_Values VALUES (87, 'PreIndustrialDiscount', 0, 0, 0);
INSERT INTO CHM_Values VALUES (87, 'IndustrialDiscount', 10, 10, 10);
INSERT INTO CHM_Values VALUES (87, 'ModernDiscount', 15, 15, 15);
INSERT INTO CHM_Values VALUES (87, 'AtomicDiscount', 20, 20, 20);
INSERT INTO CHM_Triggers VALUES (87, 'Picked');
INSERT INTO CHM_Triggers VALUES (87, 'ResourceRevealed');
INSERT INTO CHM_Triggers VALUES (87, 'ResourceConnected');
INSERT INTO CHM_Triggers VALUES (87, 'ProjectAllowed');
INSERT INTO CHM_Triggers VALUES (87, 'UnitAllowed');
INSERT INTO CHM_Triggers VALUES (87, 'PurchaseQuote');
INSERT INTO CHM_Triggers VALUES (87, 'ProductionApplied');
INSERT INTO CHM_References VALUES (87, 'RESOURCE_URANIUM');
INSERT INTO CHM_References VALUES (87, 'PROJECT_MANHATTAN_PROJECT');
INSERT INTO CHM_References VALUES (87, 'TECH_ATOMIC_THEORY');
INSERT INTO CHM_References VALUES (87, 'TECH_NUCLEAR_FISSION');
INSERT INTO CHM_References VALUES (87, 'UNIT_ATOMIC_BOMB');

-- P28  WarnThenAirdrop
INSERT INTO CHM_Augments VALUES (88, 'P28', 'PRISMATIC', 255, NULL, 0, 0, 0, 'WarnThenAirdrop');
INSERT INTO CHM_Values VALUES (88, 'Charges', 1, 1, 1);
INSERT INTO CHM_Values VALUES (88, 'Units', 6, 6, 6);
INSERT INTO CHM_Values VALUES (88, 'WarningTurns', 2, 2, 2);
INSERT INTO CHM_Values VALUES (88, 'Radius', 2, 2, 2);
INSERT INTO CHM_Triggers VALUES (88, 'Use');
INSERT INTO CHM_Triggers VALUES (88, 'TurnStarted');

-- P29  WaterwayTrade
INSERT INTO CHM_Augments VALUES (89, 'P29', 'PRISMATIC', 255, NULL, 0, 0, 0, 'WaterwayTrade');
INSERT INTO CHM_Values VALUES (89, 'PlotYield', 1, 1, 1);
INSERT INTO CHM_Values VALUES (89, 'Gold', 30, 30, 30);
INSERT INTO CHM_Triggers VALUES (89, 'Picked');
INSERT INTO CHM_Triggers VALUES (89, 'PlotYield');
INSERT INTO CHM_References VALUES (89, 'FEATURE_RIVER');

-- P30  CultureArsenal
INSERT INTO CHM_Augments VALUES (90, 'P30', 'PRISMATIC', 255, NULL, 0, 0, 0, 'CultureArsenal');
INSERT INTO CHM_Values VALUES (90, 'FreePolicies', 1, 1, 1);
INSERT INTO CHM_Values VALUES (90, 'CulturePercent', 33, 33, 33);
INSERT INTO CHM_Triggers VALUES (90, 'Picked');
INSERT INTO CHM_Triggers VALUES (90, 'TurnYieldRecorded');
INSERT INTO CHM_Triggers VALUES (90, 'ProductionApplied');

-- G31  ScatterSalt
INSERT INTO CHM_Augments VALUES (91, 'G31', 'GOLD', 255, NULL, 0, 0, 0, 'ScatterSalt');
INSERT INTO CHM_Values VALUES (91, 'Deposits', 4, 4, 4);
INSERT INTO CHM_Values VALUES (91, 'Radius', 3, 3, 3);
INSERT INTO CHM_Triggers VALUES (91, 'Picked');
INSERT INTO CHM_Triggers VALUES (91, 'CapitalReady');
INSERT INTO CHM_References VALUES (91, 'RESOURCE_SALT');

-- Eight-round expansion. Card codes and save IDs are stable across tier moves.
INSERT INTO CHM_Augments VALUES (92, 'S31', 'SILVER', 255, NULL, 0, 0, 0, 'Expansion_S31');
INSERT INTO CHM_Augments VALUES (93, 'S32', 'SILVER', 255, NULL, 0, 0, 0, 'Expansion_S32');
INSERT INTO CHM_Augments VALUES (94, 'S33', 'SILVER', 255, NULL, 0, 0, 0, 'Expansion_S33');
INSERT INTO CHM_Augments VALUES (95, 'S34', 'SILVER', 31, NULL, 0, 0, 0, 'Expansion_S34');
INSERT INTO CHM_Augments VALUES (96, 'S35', 'SILVER', 30, NULL, 0, 0, 0, 'Expansion_S35');
INSERT INTO CHM_Augments VALUES (97, 'S36', 'SILVER', 254, NULL, 0, 0, 0, 'Expansion_S36');
INSERT INTO CHM_Augments VALUES (98, 'S37', 'SILVER', 255, NULL, 0, 0, 0, 'Expansion_S37');
INSERT INTO CHM_Augments VALUES (99, 'S38', 'SILVER', 248, NULL, 0, 0, 0, 'Expansion_S38');
INSERT INTO CHM_Augments VALUES (100, 'S39', 'SILVER', 252, NULL, 0, 0, 0, 'Expansion_S39');
INSERT INTO CHM_Augments VALUES (101, 'S40', 'SILVER', 240, NULL, 0, 0, 0, 'Expansion_S40');
INSERT INTO CHM_Augments VALUES (102, 'S41', 'SILVER', 248, NULL, 0, 0, 0, 'Expansion_S41');
INSERT INTO CHM_Augments VALUES (103, 'S42', 'SILVER', 255, NULL, 0, 0, 0, 'Expansion_S42');
INSERT INTO CHM_Augments VALUES (104, 'S43', 'SILVER', 255, NULL, 0, 0, 0, 'Expansion_S43');
INSERT INTO CHM_Augments VALUES (105, 'S44', 'SILVER', 255, NULL, 0, 0, 0, 'Expansion_S44');
INSERT INTO CHM_Augments VALUES (106, 'S45', 'SILVER', 255, NULL, 0, 0, 0, 'Expansion_S45');
INSERT INTO CHM_Augments VALUES (107, 'S46', 'SILVER', 7, NULL, 0, 0, 0, 'Expansion_S46');
INSERT INTO CHM_Augments VALUES (108, 'S47', 'SILVER', 30, NULL, 0, 0, 0, 'Expansion_S47');
INSERT INTO CHM_Augments VALUES (109, 'S48', 'SILVER', 224, NULL, 0, 0, 0, 'Expansion_S48');
INSERT INTO CHM_Augments VALUES (110, 'S49', 'SILVER', 255, NULL, 0, 0, 0, 'Expansion_S49');
INSERT INTO CHM_Augments VALUES (111, 'S50', 'SILVER', 252, NULL, 0, 0, 0, 'Expansion_S50');
INSERT INTO CHM_Augments VALUES (112, 'S51', 'SILVER', 254, NULL, 0, 0, 0, 'Expansion_S51');
INSERT INTO CHM_Augments VALUES (113, 'S52', 'SILVER', 255, NULL, 0, 0, 0, 'Expansion_S52');
INSERT INTO CHM_Augments VALUES (114, 'S53', 'SILVER', 255, NULL, 0, 0, 0, 'Expansion_S53');
INSERT INTO CHM_Augments VALUES (115, 'S54', 'SILVER', 254, NULL, 0, 1, 0, 'Expansion_S54');
INSERT INTO CHM_Augments VALUES (116, 'S55', 'SILVER', 31, NULL, 1, 0, 0, 'Expansion_S55');
INSERT INTO CHM_Augments VALUES (117, 'S56', 'SILVER', 252, NULL, 0, 0, 0, 'Expansion_S56');
INSERT INTO CHM_Augments VALUES (118, 'S57', 'SILVER', 254, NULL, 0, 0, 0, 'Expansion_S57');
INSERT INTO CHM_Augments VALUES (119, 'S58', 'SILVER', 254, NULL, 0, 0, 0, 'Expansion_S58');
INSERT INTO CHM_Augments VALUES (120, 'S59', 'SILVER', 252, NULL, 0, 0, 0, 'Expansion_S59');
INSERT INTO CHM_Augments VALUES (121, 'S60', 'SILVER', 255, NULL, 0, 0, 0, 'Expansion_S60');
INSERT INTO CHM_Augments VALUES (122, 'G48', 'SILVER', 224, NULL, 0, 0, 0, 'Expansion_G48');
INSERT INTO CHM_Augments VALUES (123, 'G32', 'GOLD', 255, NULL, 0, 0, 0, 'Expansion_G32');
INSERT INTO CHM_Augments VALUES (124, 'G33', 'GOLD', 252, NULL, 0, 0, 0, 'Expansion_G33');
INSERT INTO CHM_Augments VALUES (125, 'G34', 'GOLD', 255, 'CIVILIZATION_AMERICA', 0, 0, 0, 'Expansion_G34');
INSERT INTO CHM_Augments VALUES (126, 'G35', 'GOLD', 254, NULL, 0, 0, 0, 'Expansion_G35');
INSERT INTO CHM_Augments VALUES (127, 'G36', 'GOLD', 255, 'CIVILIZATION_NETHERLANDS', 0, 0, 0, 'Expansion_G36');
INSERT INTO CHM_Augments VALUES (128, 'G37', 'GOLD', 255, NULL, 0, 0, 0, 'Expansion_G37');
INSERT INTO CHM_Augments VALUES (129, 'G38', 'GOLD', 255, NULL, 0, 0, 0, 'Expansion_G38');
INSERT INTO CHM_Augments VALUES (130, 'G40', 'GOLD', 254, 'CIVILIZATION_AZTEC', 0, 0, 0, 'Expansion_G40');
INSERT INTO CHM_Augments VALUES (131, 'G41', 'GOLD', 252, 'CIVILIZATION_ARABIA', 0, 0, 0, 'Expansion_G41');
INSERT INTO CHM_Augments VALUES (132, 'G42', 'GOLD', 192, NULL, 0, 0, 0, 'Expansion_G42');
INSERT INTO CHM_Augments VALUES (133, 'G43', 'GOLD', 48, NULL, 0, 0, 0, 'Expansion_G43');
INSERT INTO CHM_Augments VALUES (134, 'G44', 'GOLD', 224, NULL, 0, 0, 0, 'Expansion_G44');
INSERT INTO CHM_Augments VALUES (135, 'G45', 'GOLD', 252, NULL, 0, 0, 0, 'Expansion_G45');
INSERT INTO CHM_Augments VALUES (136, 'G46', 'GOLD', 252, NULL, 0, 0, 0, 'Expansion_G46');
INSERT INTO CHM_Augments VALUES (137, 'G47', 'GOLD', 248, NULL, 0, 0, 0, 'Expansion_G47');
INSERT INTO CHM_Augments VALUES (138, 'G49', 'GOLD', 240, NULL, 0, 0, 0, 'Expansion_G49');
INSERT INTO CHM_Augments VALUES (139, 'G50', 'GOLD', 255, NULL, 0, 0, 0, 'Expansion_G50');
INSERT INTO CHM_Augments VALUES (140, 'G51', 'GOLD', 240, NULL, 0, 0, 0, 'Expansion_G51');
INSERT INTO CHM_Augments VALUES (141, 'G52', 'GOLD', 255, NULL, 0, 0, 0, 'Expansion_G52');
INSERT INTO CHM_Augments VALUES (142, 'G53', 'GOLD', 252, 'CIVILIZATION_OTTOMAN', 0, 0, 0, 'Expansion_G53');
INSERT INTO CHM_Augments VALUES (143, 'G54', 'GOLD', 240, NULL, 0, 0, 0, 'Expansion_G54');
INSERT INTO CHM_Augments VALUES (144, 'G55', 'GOLD', 254, NULL, 0, 0, 0, 'Expansion_G55');
INSERT INTO CHM_Augments VALUES (145, 'G56', 'GOLD', 252, NULL, 0, 0, 0, 'Expansion_G56');
INSERT INTO CHM_Augments VALUES (146, 'G57', 'GOLD', 254, NULL, 0, 0, 0, 'Expansion_G57');
INSERT INTO CHM_Augments VALUES (147, 'G58', 'GOLD', 252, NULL, 0, 0, 0, 'Expansion_G58');
INSERT INTO CHM_Augments VALUES (148, 'G59', 'GOLD', 255, NULL, 0, 0, 0, 'Expansion_G59');
INSERT INTO CHM_Augments VALUES (149, 'G60', 'GOLD', 255, NULL, 0, 0, 0, 'Expansion_G60');
INSERT INTO CHM_Augments VALUES (150, 'G61', 'GOLD', 248, NULL, 0, 0, 0, 'Expansion_G61');
INSERT INTO CHM_Augments VALUES (151, 'P31', 'PRISMATIC', 30, 'CIVILIZATION_POLYNESIA', 0, 0, 0, 'Expansion_P31');
INSERT INTO CHM_Augments VALUES (152, 'P32', 'PRISMATIC', 124, NULL, 0, 0, 0, 'Expansion_P32');
INSERT INTO CHM_Augments VALUES (153, 'P33', 'PRISMATIC', 255, 'CIVILIZATION_INCA', 0, 0, 0, 'Expansion_P33');
INSERT INTO CHM_Augments VALUES (154, 'P34', 'PRISMATIC', 252, NULL, 0, 0, 0, 'Expansion_P34');
INSERT INTO CHM_Augments VALUES (155, 'P35', 'PRISMATIC', 252, NULL, 0, 0, 0, 'Expansion_P35');
INSERT INTO CHM_Augments VALUES (156, 'P36', 'PRISMATIC', 248, NULL, 0, 0, 0, 'Expansion_P36');
INSERT INTO CHM_Augments VALUES (157, 'P37', 'PRISMATIC', 240, NULL, 0, 0, 0, 'Expansion_P37');
INSERT INTO CHM_Augments VALUES (158, 'P38', 'PRISMATIC', 252, 'CIVILIZATION_MOROCCO', 0, 0, 0, 'Expansion_P38');
INSERT INTO CHM_Augments VALUES (159, 'P39', 'PRISMATIC', 254, NULL, 0, 0, 0, 'Expansion_P39');
INSERT INTO CHM_Augments VALUES (160, 'P40', 'PRISMATIC', 248, NULL, 0, 0, 0, 'Expansion_P40');
INSERT INTO CHM_Augments VALUES (161, 'P41', 'PRISMATIC', 252, NULL, 0, 0, 0, 'Expansion_P41');
INSERT INTO CHM_Augments VALUES (162, 'P42', 'PRISMATIC', 224, NULL, 0, 0, 0, 'Expansion_P42');
INSERT INTO CHM_Augments VALUES (163, 'P43', 'PRISMATIC', 252, NULL, 0, 0, 0, 'Expansion_P43');
INSERT INTO CHM_Augments VALUES (164, 'P44', 'PRISMATIC', 252, NULL, 0, 0, 0, 'Expansion_P44');
INSERT INTO CHM_Augments VALUES (165, 'P45', 'GOLD', 14, NULL, 0, 0, 0, 'Expansion_P45');
INSERT INTO CHM_Augments VALUES (166, 'P46', 'PRISMATIC', 252, NULL, 0, 0, 0, 'Expansion_P46');
INSERT INTO CHM_Augments VALUES (167, 'P47', 'PRISMATIC', 224, NULL, 0, 0, 0, 'Expansion_P47');
INSERT INTO CHM_Augments VALUES (168, 'P48', 'PRISMATIC', 224, NULL, 0, 0, 0, 'Expansion_P48');
INSERT INTO CHM_Augments VALUES (169, 'P49', 'PRISMATIC', 240, NULL, 0, 0, 0, 'Expansion_P49');
INSERT INTO CHM_Augments VALUES (170, 'P50', 'PRISMATIC', 192, NULL, 0, 0, 0, 'Expansion_P50');
INSERT INTO CHM_Augments VALUES (171, 'P52', 'PRISMATIC', 248, 'CIVILIZATION_BABYLON', 0, 0, 0, 'Expansion_P52');
INSERT INTO CHM_Augments VALUES (172, 'P53', 'PRISMATIC', 252, 'CIVILIZATION_SIAM', 0, 0, 0, 'Expansion_P53');
INSERT INTO CHM_Augments VALUES (173, 'P54', 'GOLD', 128, NULL, 0, 0, 0, 'Expansion_P54');
INSERT INTO CHM_Augments VALUES (174, 'P55', 'PRISMATIC', 96, NULL, 0, 0, 0, 'Expansion_P55');
INSERT INTO CHM_Augments VALUES (175, 'P56', 'GOLD', 112, NULL, 0, 0, 0, 'Expansion_P56');
INSERT INTO CHM_Augments VALUES (176, 'P57', 'GOLD', 192, NULL, 0, 0, 0, 'Expansion_P57');
INSERT INTO CHM_Augments VALUES (177, 'P58', 'PRISMATIC', 224, NULL, 0, 0, 0, 'Expansion_P58');
INSERT INTO CHM_Augments VALUES (178, 'P59', 'PRISMATIC', 248, NULL, 0, 0, 0, 'Expansion_P59');
INSERT INTO CHM_Augments VALUES (179, 'P60', 'PRISMATIC', 192, NULL, 0, 0, 0, 'Expansion_P60');

INSERT INTO CHM_Values VALUES (35,'Experience',0,15,0);
INSERT INTO CHM_Values VALUES (49,'Experience',30,30,30);
INSERT INTO CHM_Values VALUES (75,'Experience',0,0,0);
INSERT INTO CHM_RoundOverrides VALUES (35,'Units',1,1,1,2,2,1,1,1);
INSERT INTO CHM_RoundOverrides VALUES (35,'Experience',0,15,30,0,15,0,15,0);
INSERT INTO CHM_RoundOverrides VALUES (71,'Gold',100,130,170,210,250,310,380,450);
INSERT INTO CHM_RoundOverrides VALUES (75,'Infantry',1,1,1,1,2,2,2,3);
INSERT INTO CHM_RoundOverrides VALUES (75,'Experience',0,15,0,15,0,0,0,0);
