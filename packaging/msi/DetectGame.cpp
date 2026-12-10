#define NOMINMAX
#include <windows.h>
#include <msiquery.h>
#include <filesystem>
#include <fstream>
#include <iterator>
#include <string>
#include <vector>

namespace fs = std::filesystem;
using std::wstring;

namespace {
bool hasFile(const fs::path& path) {
    const DWORD attrs = GetFileAttributesW(path.c_str());
    return attrs != INVALID_FILE_ATTRIBUTES && !(attrs & FILE_ATTRIBUTE_DIRECTORY);
}

bool isBnw(const fs::path& root) {
    return root.is_absolute() &&
        (hasFile(root / L"CivilizationV.exe") || hasFile(root / L"CivilizationV_DX11.exe")) &&
        hasFile(root / L"Assets/DLC/Expansion2/Expansion2.Civ5Pkg");
}

wstring registry(HKEY hive, const wchar_t* key, const wchar_t* value, REGSAM view) {
    DWORD bytes = 0;
    const DWORD flags = RRF_RT_REG_SZ | view;
    if (RegGetValueW(hive, key, value, flags, nullptr, nullptr, &bytes) != ERROR_SUCCESS) return {};
    wstring data(bytes / sizeof(wchar_t), L'\0');
    if (RegGetValueW(hive, key, value, flags, nullptr, data.data(), &bytes) != ERROR_SUCCESS) return {};
    return data.c_str();
}

// Steam's UTF-8 KeyValues format uses nested objects and escaped Windows paths.
struct Entry { std::string name, value; std::vector<Entry> children; };
class KeyValues {
    std::string data;
    size_t pos = 0;
    void skip() {
        while (pos < data.size()) {
            if (static_cast<unsigned char>(data[pos]) <= ' ') { ++pos; continue; }
            if (data.compare(pos, 2, "//") != 0) break;
            pos = data.find('\n', pos);
            if (pos == std::string::npos) pos = data.size();
        }
    }
    std::string token() {
        if (data[pos] != '"') {
            const size_t begin = pos;
            while (pos < data.size() && static_cast<unsigned char>(data[pos]) > ' ' &&
                   data[pos] != '{' && data[pos] != '}') ++pos;
            return data.substr(begin, pos - begin);
        }
        ++pos;
        std::string result;
        while (pos < data.size() && data[pos] != '"') {
            if (data[pos] == '\\' && pos + 1 < data.size() &&
                (data[pos + 1] == '\\' || data[pos + 1] == '"')) ++pos;
            result += data[pos++];
        }
        if (pos < data.size()) ++pos;
        return result;
    }
public:
    explicit KeyValues(const fs::path& file) {
        std::ifstream stream(file, std::ios::binary);
        data.assign(std::istreambuf_iterator<char>(stream), {});
        if (data.compare(0, 3, "\xef\xbb\xbf") == 0) pos = 3;
    }
    std::vector<Entry> read() {
        std::vector<Entry> entries;
        while (true) {
            skip();
            if (pos == data.size()) break;
            if (data[pos] == '}') { ++pos; break; }
            if (data[pos] == '{') break;
            Entry entry;
            entry.name = token();
            skip();
            if (pos == data.size() || data[pos] == '}') break;
            if (data[pos] == '{') { ++pos; entry.children = read(); }
            else entry.value = token();
            entries.push_back(std::move(entry));
        }
        return entries;
    }
};

const Entry* find(const std::vector<Entry>& entries, const char* name) {
    for (const Entry& entry : entries) if (!_stricmp(entry.name.c_str(), name)) return &entry;
    return nullptr;
}
fs::path gameInLibrary(const fs::path& library) {
    const auto apps = library / L"steamapps";
    const auto manifest = KeyValues(apps / L"appmanifest_8930.acf").read();
    if (auto state = find(manifest, "AppState")) {
        if (auto dir = find(state->children, "installdir")) {
            const auto folder = fs::u8path(dir->value);
            const auto candidate = apps / L"common" / folder;
            if (folder == folder.filename() && isBnw(candidate)) return candidate;
        }
    }
    const auto standard = apps / L"common/Sid Meier's Civilization V";
    return isBnw(standard) ? standard : fs::path();
}
fs::path gameInSteam(const fs::path& steam) {
    if (steam.empty()) return {};
    auto game = gameInLibrary(steam);
    if (!game.empty()) return game;
    const auto folders = KeyValues(steam / L"steamapps/libraryfolders.vdf").read();
    if (auto libraries = find(folders, "libraryfolders")) {
        for (const Entry& entry : libraries->children) {
            if (entry.name.empty() || entry.name.find_first_not_of("0123456789") != std::string::npos) continue;
            const Entry* path = find(entry.children, "path");
            const auto library = fs::u8path(path ? path->value : entry.value);
            if (library.is_absolute() && (game = gameInLibrary(library)) != fs::path()) return game;
        }
    }
    return {};
}
wstring property(MSIHANDLE session, const wchar_t* name) {
    DWORD length = 0;
    wchar_t empty[] = L"";
    if (MsiGetPropertyW(session, name, empty, &length) != ERROR_MORE_DATA) return {};
    wstring result(++length, L'\0');
    if (MsiGetPropertyW(session, name, result.data(), &length) != ERROR_SUCCESS) return {};
    result.resize(length);
    return result;
}
}

extern "C" UINT __stdcall DetectGame(MSIHANDLE session) {
    if (!property(session, L"CIV5DIR").empty()) return ERROR_SUCCESS;
    // Restore the MSI's own destination, including for uninstall after the game moved.
    const auto saved = property(session, property(session, L"ALLUSERS").empty() ?
                                L"CHM_PREVIOUS_USER" : L"CHM_PREVIOUS_MACHINE");
    if (!saved.empty()) return MsiSetPropertyW(session, L"CIV5DIR", saved.c_str());
    for (DWORD view : {RRF_SUBKEY_WOW6432KEY, RRF_SUBKEY_WOW6464KEY}) {
        auto game = registry(HKEY_LOCAL_MACHINE, L"SOFTWARE\\Microsoft\\Windows\\CurrentVersion\\Uninstall\\Steam App 8930", L"InstallLocation", view);
        if (isBnw(game)) return MsiSetPropertyW(session, L"CIV5DIR", game.c_str());
    }
    for (const auto& steam : {registry(HKEY_CURRENT_USER, L"Software\\Valve\\Steam", L"SteamPath", 0),
                              registry(HKEY_LOCAL_MACHINE, L"SOFTWARE\\Valve\\Steam", L"InstallPath", RRF_SUBKEY_WOW6432KEY),
                              registry(HKEY_LOCAL_MACHINE, L"SOFTWARE\\Valve\\Steam", L"InstallPath", RRF_SUBKEY_WOW6464KEY)}) {
        const auto game = gameInSteam(steam);
        if (!game.empty()) return MsiSetPropertyW(session, L"CIV5DIR", game.c_str());
    }
    return ERROR_SUCCESS; // The interactive directory dialog also accepts a manual path.
}

extern "C" UINT __stdcall CheckGame(MSIHANDLE session) {
    return MsiSetPropertyW(session, L"CHM_VALID_GAME", isBnw(property(session, L"CIV5DIR")) ? L"1" : L"");
}

extern "C" UINT __stdcall SkipSameBuild(MSIHANDLE session) {
    const fs::path root(property(session, L"CIV5DIR"));
    const auto expected = property(session, L"CHM_BUILD_ID");
    std::ifstream marker(root / L"Assets/DLC/HextechMayhem/build-id.txt", std::ios::binary);
    if (!marker || expected.empty()) return ERROR_SUCCESS;

    std::string installed(std::istreambuf_iterator<char>(marker), {});
    if (installed.compare(0, 3, "\xef\xbb\xbf") == 0) installed.erase(0, 3);
    const auto start = installed.find_first_not_of(" \t\r\n");
    if (start == std::string::npos) return ERROR_SUCCESS;
    installed = installed.substr(start, installed.find_last_not_of(" \t\r\n") - start + 1);
    if (wstring(installed.begin(), installed.end()) != expected) return ERROR_SUCCESS;

    MSIHANDLE message = MsiCreateRecord(0);
    MsiRecordSetStringW(message, 0, L"Hextech Mayhem build-id.txt matches this package. Skipping installation.");
    MsiProcessMessage(session, INSTALLMESSAGE_INFO, message);
    MsiCloseHandle(message);
    return ERROR_NO_MORE_ITEMS;
}
