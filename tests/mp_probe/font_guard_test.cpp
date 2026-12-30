// Copyright (c) 2026 Alan Wang
// SPDX-License-Identifier: GPL-3.0-only
// Standalone check of FontGuard.cpp. fontguard/CvGameCoreDLLPCH.h stands in for the SDK header.
// It also shows whether Windows refuses a width while another thread draws on the same context.
#include "FontGuard.cpp"
#include <stddef.h>

namespace
{
    FILE* out = NULL;
    HDC dc = NULL;
    volatile LONG stop = 0, drawn = 0, undrawn = 0;
    int bad = 0;

    void say(const char* format, ...)
    {
        va_list args;
        va_start(args, format);
        char line[512];
        _vsnprintf(line, sizeof line - 1, format, args);
        line[sizeof line - 1] = 0;
        va_end(args);
        puts(line);
        if (out) { fprintf(out, "%s\n", line); fflush(out); }
    }
    void check(bool ok, const char* what) { say("%s: %s", ok ? "ok" : "FAILED", what); if (!ok) ++bad; }

    DWORD WINAPI paint(void*)
    {
        for (WORD glyph = 100; !stop; glyph = glyph > 2000 ? 100 : glyph + 1)
            InterlockedIncrement(ExtTextOutW(dc, 0, 1, ETO_GLYPH_INDEX | ETO_OPAQUE, NULL, (LPCWSTR)&glyph, 1, NULL) ? &drawn : &undrawn);
        return 0;
    }

    // Measure as the game does, with old data left in the answer.
    void race(const char* label, DWORD time, int& refused, int& outside, int& none)
    {
        TEXTMETRICW m;
        GetTextMetricsW(dc, &m);
        stop = drawn = undrawn = 0;
        refused = outside = none = 0;
        int calls = 0;
        HANDLE thread = CreateThread(NULL, 0, paint, NULL, 0, NULL);
        for (const DWORD start = GetTickCount(); GetTickCount() - start < time; ++calls)
        {
            ABC abc = {0x5a5a5a, 0x5a5a5a, 0};
            if (!GetCharABCWidthsI(dc, 100 + calls % 1900, 1, NULL, &abc)) ++refused;
            const int width = abc.abcA + (int)abc.abcB;
            if (width < -1000 || width > m.tmMaxCharWidth) ++outside;
            else if (width <= 0) ++none;
        }
        stop = 1;
        WaitForSingleObject(thread, INFINITE);
        CloseHandle(thread);
        say("%s: %d widths, %d refused by Windows, %d would run off the buffer, %d without a width. Characters drawn %d, not drawn %d",
            label, calls, refused, outside, none, (int)drawn, (int)undrawn);
    }

    BOOL WINAPI wide(HDC, UINT, UINT, LPWORD, LPABC abc) { abc->abcA = 4000; abc->abcB = 4000; abc->abcC = 0; return TRUE; }
    typedef char SameLayout[sizeof(Spacing) == sizeof(ABC) && sizeof(FontSize) == sizeof(TEXTMETRICW) &&
        offsetof(FontSize, widest) == offsetof(TEXTMETRICW, tmMaxCharWidth) ? 1 : -1];
    BOOL WINAPI empty(HDC, UINT, UINT, LPWORD, LPABC abc) { abc->abcA = abc->abcC = 0; abc->abcB = 0; return TRUE; }
    BOOL WINAPI never(HDC, UINT, UINT, LPWORD, LPABC) { return FALSE; }
    BOOL WINAPI noMetrics(HDC, FontSize*) { return FALSE; }
    int attempts = 0;
    BOOL WINAPI late(HDC, UINT, UINT, LPWORD, LPABC abc)
    {
        if (++attempts < 4) return FALSE;
        abc->abcA = 1; abc->abcB = 5; abc->abcC = 0;
        return TRUE;
    }
}

int main()
{
    char path[MAX_PATH];
    GetModuleFileNameA(NULL, path, MAX_PATH);
    if (char* name = strrchr(path, '\\')) strcpy(name + 1, "font-guard.txt");
    out = fopen(path, "w");
    dc = CreateCompatibleDC(NULL);
    SetMapMode(dc, MM_TEXT);
    // The game's own settings for its 18 point Chinese text.
    LOGFONTW font = {13, 7, 0, 0, 0, 0, 0, 0, DEFAULT_CHARSET, 0, 0, PROOF_QUALITY, 0, L"SimHei"};
    SelectObject(dc, CreateFontIndirectW(&font));
    BITMAPINFO info = {{sizeof(BITMAPINFOHEADER), 32, -32, 1, 32, BI_RGB}};
    void* bits = NULL;
    SelectObject(dc, CreateDIBSection(dc, &info, DIB_RGB_COLORS, &bits, NULL, 0));
    TEXTMETRICW m;
    GetTextMetricsW(dc, &m);

    int refused, outside, none, unguarded;
    race("Without the guard", 4000, unguarded, outside, none);
    BYTE* image = (BYTE*)GetModuleHandleW(NULL);
    void** abcSlot = slot(image, "GetCharABCWidthsI");
    void** intSlot = slot(image, "GetCharWidthI");
    check(abcSlot && intSlot, "both calls found in the program");
    if (!abcSlot || !intSlot) return 1;
    void* const before[2] = {*abcSlot, *intSlot};

    FontGuard::install();
    check(*abcSlot == (void*)&outlineWidth && *intSlot == (void*)&plainWidth, "guard installed");
    race("With the guard", 4000, refused, outside, none);
    check(!refused && !outside && !none, "every width fits while another thread draws");
    say("Needed another try %d, not measured %d, too wide %d", (int)retried, (int)failed, (int)tooWide);

    ABC abc = {0x5a5a5a, 0x5a5a5a, 0};
    int width = 0x5a5a5a;
    check(GetCharABCWidthsI(NULL, 5, 1, NULL, &abc) && abc.abcA + (int)abc.abcB == 1, "no context gives a character one pixel wide");
    check(GetCharWidthI(NULL, 5, 1, NULL, &width) && width == 1, "the same for a bitmap font");
    ABC two[2];
    check(GetCharABCWidthsI(dc, 100, 2, NULL, two) != 0, "other uses pass straight through");
    FontGuard::remove();
    check(*abcSlot == before[0] && *intSlot == before[1], "guard removed");

    store(abcSlot, (void*)&wide);
    FontGuard::install();
    check(GetCharABCWidthsI(dc, 5, 1, NULL, &abc) && abc.abcA + (int)abc.abcB == m.tmMaxCharWidth, "a width beyond the buffer is cut to fit");
    FontGuard::remove();
    store(abcSlot, (void*)&late);
    FontGuard::install();
    check(GetCharABCWidthsI(dc, 5, 1, NULL, &abc) && abc.abcA + (int)abc.abcB == 6 && attempts == 4, "a brief refusal is tried again");
    FontGuard::remove();
    store(abcSlot, (void*)&empty);
    FontGuard::install();
    check(GetCharABCWidthsI(dc, 5, 1, NULL, &abc) && abc.abcA + (int)abc.abcB == m.tmMaxCharWidth, "a width of 0 never reaches the game");
    FontGuard::remove();
    store(abcSlot, (void*)&never);
    FontGuard::install();
    metrics = &noMetrics;
    const DWORD start = GetTickCount();
    bool drawable = true;
    for (UINT glyph = 5; glyph < 105; ++glyph)
        drawable = GetCharABCWidthsI(dc, glyph, 1, NULL, &abc) && abc.abcA + (int)abc.abcB == m.tmMaxCharWidth && drawable;
    say("100 characters while Windows refuses everything: %d ms", (int)(GetTickCount() - start));
    check(drawable, "when Windows refuses everything, the last known size is used");
    FontGuard::remove();
    store(abcSlot, before[0]);
    say(bad ? "%d checks FAILED" : "Font guard passed", bad);
    if (out) fclose(out);
    if (GetConsoleWindow() && !getenv("CHM_TEST")) { puts("Press Enter to close."); getchar(); }
    return bad != 0;
}
