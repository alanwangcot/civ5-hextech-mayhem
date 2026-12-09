-- An assignable capital Scientist seat for G100. The ordinary Palace is unchanged.
INSERT INTO BuildingClasses (Type, DefaultBuilding, Description, MaxPlayerInstances)
SELECT 'BUILDINGCLASS_CHM_PALACE_SCIENCE','BUILDING_CHM_PALACE_SCIENCE','TXT_KEY_BUILDING_PALACE',-1
WHERE NOT EXISTS (SELECT 1 FROM BuildingClasses WHERE Type='BUILDINGCLASS_CHM_PALACE_SCIENCE');
INSERT INTO Buildings (Type, BuildingClass, Description, Civilopedia, Help, Cost, FaithCost,
    GreatWorkCount, SpecialistType, SpecialistCount, PortraitIndex, IconAtlas, NeverCapture)
SELECT 'BUILDING_CHM_PALACE_SCIENCE','BUILDINGCLASS_CHM_PALACE_SCIENCE',Description,Civilopedia,
    'TXT_KEY_SPECIALIST_SCIENTIST',-1,-1,-1,'SPECIALIST_SCIENTIST',1,PortraitIndex,IconAtlas,1
FROM Buildings WHERE Type='BUILDING_PALACE'
AND NOT EXISTS (SELECT 1 FROM Buildings WHERE Type='BUILDING_CHM_PALACE_SCIENCE');
