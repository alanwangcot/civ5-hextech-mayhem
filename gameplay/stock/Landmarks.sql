-- Map models and Strategic View icons for CHM improvements. art/improvements/README.md explains how to replace
-- the stock stand-ins below with custom models and icons.
INSERT INTO ArtDefine_LandmarkTypes (Type,LandmarkType,FriendlyName)
SELECT 'ART_DEF_IMPROVEMENT_CHM_BEACON','Improvement','Beacon'
WHERE NOT EXISTS (SELECT 1 FROM ArtDefine_LandmarkTypes WHERE Type='ART_DEF_IMPROVEMENT_CHM_BEACON');
INSERT INTO ArtDefine_LandmarkTypes (Type,LandmarkType,FriendlyName)
SELECT 'ART_DEF_IMPROVEMENT_CHM_ATLANTIS_PLATFORM','Improvement','Atlantean Platform'
WHERE NOT EXISTS (SELECT 1 FROM ArtDefine_LandmarkTypes WHERE Type='ART_DEF_IMPROVEMENT_CHM_ATLANTIS_PLATFORM');

DELETE FROM ArtDefine_Landmarks
WHERE ImprovementType IN ('ART_DEF_IMPROVEMENT_CHM_BEACON','ART_DEF_IMPROVEMENT_CHM_ATLANTIS_PLATFORM');
-- Stand-in: the Monolith that marks stock Landmarks.
INSERT INTO ArtDefine_Landmarks (Era,State,Scale,ImprovementType,LayoutHandler,ResourceType,Model,TerrainContour)
VALUES ('Any','Any',1.0,'ART_DEF_IMPROVEMENT_CHM_BEACON','SNAPSHOT','ART_DEF_RESOURCE_ALL',
    'Assets/Buildings/Improvements/Monolith/Monolith_EURO.fxsxml',1);
-- Stand-in: the Offshore Platform's oil rig, on every water tile.
INSERT INTO ArtDefine_Landmarks (Era,State,Scale,ImprovementType,LayoutHandler,ResourceType,Model,TerrainContour)
VALUES ('Any','Any',1.0,'ART_DEF_IMPROVEMENT_CHM_ATLANTIS_PLATFORM','SNAPSHOT','ART_DEF_RESOURCE_ALL',
    'Assets/Buildings/Improvements/Oil_Rig/Water/Oil_Platform.fxsxml',1);

INSERT OR REPLACE INTO ArtDefine_StrategicView (StrategicViewType,TileType,Asset)
VALUES ('ART_DEF_IMPROVEMENT_CHM_BEACON','Improvement','SV_Landmark.dds');
INSERT OR REPLACE INTO ArtDefine_StrategicView (StrategicViewType,TileType,Asset)
VALUES ('ART_DEF_IMPROVEMENT_CHM_ATLANTIS_PLATFORM','Improvement','SV_OffshorePlatform.dds');
