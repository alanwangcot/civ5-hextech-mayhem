def apply(edit):
    file = "CvDllDatabaseUtility.cpp"
    pch = '#include "CvGameCoreDLLPCH.h"'
    edit(file, pch, pch + '\n#include "package/CHMPackage.h"')
    anchor = "//The following code depends on a valid initialized database."
    edit(file, anchor, '''if (!ChmPackage::Load(DB))
    {
        LogMsg("Could not load Hextech Mayhem gameplay data: %s", DB.ErrorMessage());
        return false;
    }
    ''' + anchor)
