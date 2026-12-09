-- The city panel reads the profession from the building row. The DLL awards
-- the actual slots to the appropriate owner; both buildings start with zero.
UPDATE Buildings SET SpecialistType='SPECIALIST_SCIENTIST'
WHERE BuildingClass IN ('BUILDINGCLASS_PALACE','BUILDINGCLASS_NATIONAL_COLLEGE')
  AND SpecialistCount=0 AND COALESCE(SpecialistType,'')='';
