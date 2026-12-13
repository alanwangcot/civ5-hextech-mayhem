-- Map models and Strategic View icons are loaded from the package's Art directory.
INSERT INTO ArtDefine_LandmarkTypes (Type,LandmarkType,FriendlyName)
SELECT 'ART_DEF_IMPROVEMENT_CHM_BEACON','Improvement','Beacon'
WHERE NOT EXISTS (SELECT 1 FROM ArtDefine_LandmarkTypes WHERE Type='ART_DEF_IMPROVEMENT_CHM_BEACON');
INSERT INTO ArtDefine_LandmarkTypes (Type,LandmarkType,FriendlyName)
SELECT 'ART_DEF_IMPROVEMENT_CHM_ATLANTIS_PLATFORM','Improvement','Atlantean Platform'
WHERE NOT EXISTS (SELECT 1 FROM ArtDefine_LandmarkTypes WHERE Type='ART_DEF_IMPROVEMENT_CHM_ATLANTIS_PLATFORM');

DELETE FROM ArtDefine_Landmarks
WHERE ImprovementType IN ('ART_DEF_IMPROVEMENT_CHM_BEACON','ART_DEF_IMPROVEMENT_CHM_ATLANTIS_PLATFORM');
INSERT INTO ArtDefine_Landmarks (Era,State,Scale,ImprovementType,LayoutHandler,ResourceType,Model,TerrainContour)
VALUES ('Any','Any',1.0,'ART_DEF_IMPROVEMENT_CHM_BEACON','SNAPSHOT','ART_DEF_RESOURCE_ALL',
    'CHM_Beacon.fxsxml',1);
INSERT INTO ArtDefine_Landmarks (Era,State,Scale,ImprovementType,LayoutHandler,ResourceType,Model,TerrainContour)
VALUES ('Any','Any',1.0,'ART_DEF_IMPROVEMENT_CHM_ATLANTIS_PLATFORM','SNAPSHOT','ART_DEF_RESOURCE_ALL',
    'CHM_Atlantis.fxsxml',1);

INSERT OR REPLACE INTO ArtDefine_StrategicView (StrategicViewType,TileType,Asset)
VALUES ('ART_DEF_IMPROVEMENT_CHM_BEACON','Improvement','CHM_SV_Beacon.dds');
INSERT OR REPLACE INTO ArtDefine_StrategicView (StrategicViewType,TileType,Asset)
VALUES ('ART_DEF_IMPROVEMENT_CHM_ATLANTIS_PLATFORM','Improvement','CHM_SV_Atlantis.dds');
