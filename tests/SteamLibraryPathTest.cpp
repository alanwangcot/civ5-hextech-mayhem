#include "../packaging/msi/DetectGame.cpp"
#include <cassert>

// Run from an empty temporary directory with the x86 MSVC toolchain.
int main() {
    const auto steam = fs::current_path() / L"Steam";
    const auto library = fs::current_path() / L"Steam Library \u6d4b\u8bd5";
    const auto game = library / L"steamapps/common/Civilization V BNW";
    fs::create_directories(steam / L"steamapps");
    fs::create_directories(game / L"Assets/DLC/Expansion2");
    std::ofstream(game / L"CivilizationV_DX11.exe").put('x');
    auto encode = [](const fs::path& path) {
        std::string escaped;
        for (char c : path.u8string()) {
            if (c=='\\') escaped += '\\';
            escaped += c;
        }
        return escaped;
    };
    const auto vdf = steam / L"steamapps/libraryfolders.vdf";
    std::ofstream(vdf) << "\"libraryfolders\" { \"0\" { \"path\" \"" << encode(steam)
                       << "\" } \"1\" { \"path\" \"" << encode(library) << "\" \"apps\" { \"8930\" \"1\" } } }";
    std::ofstream(library / L"steamapps/appmanifest_8930.acf")
        << "\"AppState\" { \"appid\" \"8930\" \"installdir\" \"Civilization V BNW\" }";
    assert(gameInSteam(steam).empty()); // Base game present, BNW absent.
    std::ofstream(game / L"Assets/DLC/Expansion2/Expansion2.Civ5Pkg").put('x');
    assert(gameInSteam(steam)==game);
    std::ofstream(vdf) << "\"LibraryFolders\" { // old Steam format\n \"1\" \"" << encode(library) << "\" }";
    assert(gameInSteam(steam)==game);
    assert(gameInSteam(library)==game); // Default library, no libraryfolders.vdf.
    const auto stockName = library / L"steamapps/common/Sid Meier's Civilization V";
    fs::rename(game, stockName);
    assert(gameInSteam(steam)==stockName); // Stale manifest, canonical game folder still present.
}
