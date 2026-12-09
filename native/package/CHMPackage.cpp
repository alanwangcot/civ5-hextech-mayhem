#include "CvGameCoreDLLPCH.h"
#include "CHMPackage.h"
#include <CvGameDatabase.h>
#include <CvLocalization.h>
#include <fstream>
#include <iterator>

#ifndef CHM_BUILD_ID
#define CHM_BUILD_ID "dev"
#endif

namespace ChmPackage
{
    bool Load(Database::Connection& db)
    {
        Database::Results found;
        if (!db.Execute(found, "SELECT 1 FROM sqlite_master WHERE name='CHM_PackageVersion'"))
            return false;
        const bool hasVersion=found.Step();
        found.Release();
        bool current=false;
        if(hasVersion) {
            if(!db.Execute(found,"SELECT BuildID FROM CHM_PackageVersion")) return false;
            current=found.Step() && std::string(found.GetText(0))==CHM_BUILD_ID;
            found.Release();
        }
        if (!current)
        {
            // .Civ5Pkg discovery loads the GameCore. Load its companion rows
            // here, before BNW allocates IDs or caches the promotion entries.
            HMODULE module = NULL;
            if (!GetModuleHandleExW(GET_MODULE_HANDLE_EX_FLAG_FROM_ADDRESS |
                    GET_MODULE_HANDLE_EX_FLAG_UNCHANGED_REFCOUNT,
                    reinterpret_cast<LPCWSTR>(&Load), &module))
                return false;
            wchar_t dllPath[MAX_PATH];
            const DWORD size = GetModuleFileNameW(module, dllPath, MAX_PATH);
            if (!size || size >= MAX_PATH)
                return false;
            std::wstring path(dllPath, size);
            path.erase(path.find_last_of(L"\\/") + 1);
            path += L"CHM_Gameplay.sql";
            std::ifstream input(path.c_str(), std::ios::binary);
            if (!input)
                return false;
            const std::string sql((std::istreambuf_iterator<char>(input)), std::istreambuf_iterator<char>());
            const std::string header=std::string("-- Hextech Mayhem gameplay ")+CHM_BUILD_ID+"\n";
            if(sql.compare(0,header.size(),header)!=0) return false;
            if (!db.ExecuteMultiple(sql.c_str()))
            {
                db.ExecuteMultiple("ROLLBACK TO chm_import; RELEASE chm_import;");
                return false;
            }
        }
        // Stock unit panels resolve the Description and Help database columns.
        // A literal is supported by the stock Lua and native text renderers.
        const char* language = Localization::GetCurrentLanguage().GetType();
        const bool chinese = language && _stricmp(language, "zh_Hant_HK") == 0;
        const char* update = chinese ?
            "UPDATE UnitPromotions SET Description=(SELECT ChineseName FROM CHM_PromotionText WHERE Type=UnitPromotions.Type),"
            "Help=(SELECT ChineseHelp FROM CHM_PromotionText WHERE Type=UnitPromotions.Type) WHERE Type IN (SELECT Type FROM CHM_PromotionText)" :
            "UPDATE UnitPromotions SET Description=(SELECT EnglishName FROM CHM_PromotionText WHERE Type=UnitPromotions.Type),"
            "Help=(SELECT EnglishHelp FROM CHM_PromotionText WHERE Type=UnitPromotions.Type) WHERE Type IN (SELECT Type FROM CHM_PromotionText)";
        const char* processText = chinese ?
            "UPDATE Processes SET Description=(SELECT ChineseName FROM CHM_ProcessText WHERE Type=Processes.Type),"
            "Help=(SELECT ChineseHelp FROM CHM_ProcessText WHERE Type=Processes.Type),"
            "Strategy=(SELECT ChineseHelp FROM CHM_ProcessText WHERE Type=Processes.Type) WHERE Type IN (SELECT Type FROM CHM_ProcessText)" :
            "UPDATE Processes SET Description=(SELECT EnglishName FROM CHM_ProcessText WHERE Type=Processes.Type),"
            "Help=(SELECT EnglishHelp FROM CHM_ProcessText WHERE Type=Processes.Type),"
            "Strategy=(SELECT EnglishHelp FROM CHM_ProcessText WHERE Type=Processes.Type) WHERE Type IN (SELECT Type FROM CHM_ProcessText)";
        return db.Execute(update) && db.Execute(processText);
    }
}
