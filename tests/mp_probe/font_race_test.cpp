// Copyright (c) 2026 Alan Wang
// SPDX-License-Identifier: GPL-3.0-only
// Run Civ V's own text code from a local copy of its program: one thread lays out new
// Chinese text while another draws what is new, as the interface's threads do.
// Usage: font_race_test.exe CivilizationV_DX11.exe [seconds] [guarded|unguarded] [drawing threads]
#include "FontGuard.cpp"

namespace
{
    // The font object's parts that the measuring and drawing code uses.
    template <class T> T& at(BYTE* object, int offset) { return *(T*)(object + offset); }
    BYTE font[0x300];
    Cell* cells;
    int* places;
    int widths[0x1000], columns, rows;
    volatile LONG stop = 0, empty = 0, wrong = 0, uploads = 0, undrawn = 0, unmeasured = 0, unplaced = 0;

    // Stand in for the two calls that queue a texture upload.
    int __stdcall upload(int, int, int left, int top, int right, int bottom, const BYTE*, int, int, int)
    {
        InterlockedIncrement(&uploads);
        if (right <= left || bottom <= top) InterlockedIncrement(&empty);
        const int cell = top / at<int>(font, 0x264) * columns + left / at<int>(font, 0x260);
        if (cell >= 0 && cell < 0x1000) widths[cell] = right - left;
        return 0;
    }
    int __stdcall queue(int) { return 0; }

    BOOL WINAPI countDrawn(HDC dc, int x, int y, UINT options, const RECT* r, LPCWSTR s, UINT n, const INT* dx)
    {
        const BOOL ok = ExtTextOutW(dc, x, y, options, r, s, n, dx);
        if (!ok) InterlockedIncrement(&undrawn);
        return ok;
    }
    BOOL WINAPI countMeasured(HDC dc, UINT first, UINT n, LPWORD glyphs, LPABC abc)
    {
        const BOOL ok = GetCharABCWidthsI(dc, first, n, glyphs, abc);
        if (!ok) InterlockedIncrement(&unmeasured);
        return ok;
    }
    DWORD WINAPI countPlaced(HDC dc, LPCWSTR s, int n, int most, LPGCP_RESULTSW out, DWORD options)
    {
        const DWORD size = GetCharacterPlacementW(dc, s, n, most, out, options);
        if (!size) InterlockedIncrement(&unplaced);
        return size;
    }

    BYTE* program = NULL;
    BYTE* code(int address) { return program + address - 0x400000; }

    // Windows leaves the addresses alone in a program that is loaded without its libraries.
    void relocate()
    {
        const IMAGE_NT_HEADERS* nt = (const IMAGE_NT_HEADERS*)(program + ((const IMAGE_DOS_HEADER*)program)->e_lfanew);
        const IMAGE_DATA_DIRECTORY& table = nt->OptionalHeader.DataDirectory[IMAGE_DIRECTORY_ENTRY_BASERELOC];
        const int moved = (int)program - 0x400000;
        DWORD before;
        VirtualProtect(program, nt->OptionalHeader.SizeOfImage, PAGE_EXECUTE_READWRITE, &before);
        if (*(int*)(code(0x4d7693) + 2) != 0x939214) return;
        for (BYTE* at = program + table.VirtualAddress, *end = at + table.Size; at < end;)
        {
            const IMAGE_BASE_RELOCATION& block = *(const IMAGE_BASE_RELOCATION*)at;
            const WORD* entries = (const WORD*)(at + sizeof block);
            for (DWORD i = 0; i < (block.SizeOfBlock - sizeof block) / 2; ++i)
                if (entries[i] >> 12 == IMAGE_REL_BASED_HIGHLOW) *(int*)(program + block.VirtualAddress + (entries[i] & 0xfff)) += moved;
            at += block.SizeOfBlock;
        }
    }

    void import(BYTE* image, const char* name, void* value)
    {
        void** where = slot(image, name);
        if (!where || !store(where, value)) { printf("%s is missing\n", name); exit(2); }
    }
    void jump(BYTE* from, void* to)
    {
        from[0] = 0xE9;
        *(int*)(from + 1) = (int)((BYTE*)to - from - 5);
    }

    typedef void (__fastcall *Layout)(BYTE* font, int, LPCWSTR text, int length);
    typedef void (__fastcall *DrawNew)(BYTE* font, int);
    DrawNew drawNew;
    DWORD WINAPI painting(void*) { while (!stop) drawNew(font, 0); return 0; }

    // As at 0x4d8431: no cell has a character, so none needs drawing.
    void clear()
    {
        memset(places, 0xff, 0x40000);
        memset(cells, 0, columns * rows * sizeof(Cell));
        for (int i = 0; i < columns * rows; ++i) cells[i].drawn = 1;
        memset(widths, 0, sizeof widths);
        at<int>(font, 0x280) = 0;
    }
}

int main(int count, char** args)
{
    setvbuf(stdout, NULL, _IONBF, 0);
    BYTE* image = count > 1 ? (BYTE*)LoadLibraryExA(args[1], NULL, DONT_RESOLVE_DLL_REFERENCES) : NULL;
    if (!image) { printf("Civ V's program did not load, error %d\n", (int)GetLastError()); return 2; }
    program = image;
    relocate();
    const DWORD time = 1000 * (count > 2 ? atoi(args[2]) : 6);
    const bool guarded = count <= 3 || strcmp(args[3], "unguarded") != 0;
    const int painters = count > 4 ? atoi(args[4]) : 1;
    import(image, "ExtTextOutW", (void*)&countDrawn);
    import(image, "GetCharABCWidthsI", (void*)&countMeasured);
    import(image, "GetCharWidthI", (void*)&GetCharWidthI);
    import(image, "GetCharacterPlacementW", (void*)&countPlaced);
    store((void**)code(0x939810), (void*)&memset);
    jump(code(0x833bc0), (void*)&upload);
    jump(code(0x8334c0), (void*)&queue);
    drawNew = (DrawNew)code(0x4d7d20);
    const Layout layOut = (Layout)code(0x4d7a70);

    HDC dc = CreateCompatibleDC(NULL);
    SetMapMode(dc, MM_TEXT);
    LOGFONTW face = {13, 7, 0, 0, 0, 0, 0, 0, DEFAULT_CHARSET, 0, 0, PROOF_QUALITY, 0, L"SimHei"};
    SelectObject(dc, CreateFontIndirectW(&face));
    TEXTMETRICW m;
    GetTextMetricsW(dc, &m);
    const int wide = m.tmMaxCharWidth, high = m.tmHeight + 1;
    BITMAPINFO info = {{sizeof(BITMAPINFOHEADER), wide, -high, 1, 32, BI_RGB}};
    void* bits = NULL;
    SelectObject(dc, CreateDIBSection(dc, &info, DIB_RGB_COLORS, &bits, NULL, 0));
    columns = 1024 / wide;
    rows = 512 / high;
    cells = (Cell*)calloc(columns * rows, sizeof(Cell));
    places = (int*)malloc(0x40000);
    at<HDC>(font, 0x208) = dc;
    at<BYTE>(font, 0x24b) = m.tmPitchAndFamily;
    at<void*>(font, 0x254) = bits;
    at<void*>(font, 0x258) = malloc(wide * high);
    at<void*>(font, 0x25c) = malloc(wide * high);
    at<int>(font, 0x260) = wide;
    at<int>(font, 0x264) = high;
    at<int>(font, 0x268) = columns;
    at<int>(font, 0x26c) = rows;
    at<int>(font, 0x270) = 1024;
    at<int>(font, 0x274) = 512;
    at<Cell*>(font, 0x278) = cells;
    at<int*>(font, 0x27c) = places;
    at<int>(font, 0x284) = columns * rows;

    BYTE before[0x1000];
    memcpy(before, code(0x4d7000), sizeof before);
    if (guarded) guard(program);
    if (guarded && !ordered) { puts("The guard does not know this program"); return 2; }
    // Chinese where the font has it, otherwise whatever the font has.
    static WCHAR letters[0x10000];
    int known = 0;
    for (int pass = 0; pass < 2 && known < 1000; ++pass)
        for (int c = pass ? 0x21 : 0x4e00; c < (pass ? 0xfff0 : 0x9fa0); ++c)
        {
            const WCHAR letter = (WCHAR)c;
            WORD glyph = 0xffff;
            if (GetGlyphIndicesW(dc, &letter, 1, &glyph, GGI_MARK_NONEXISTING_GLYPHS) == 1 && glyph && glyph != 0xffff) letters[known++] = letter;
        }
    if (!known) { puts("The font has no characters"); return 2; }

    // Text whose characters are all known already is by far the most common.
    clear();
    layOut(font, 0, letters, min(known, 100));
    LARGE_INTEGER from, to, second;
    QueryPerformanceCounter(&from);
    for (int i = 0; i < 2000; ++i) layOut(font, 0, letters, min(known, 100));
    QueryPerformanceCounter(&to);
    QueryPerformanceFrequency(&second);
    printf("100 known characters take %.1f microseconds\n", (to.QuadPart - from.QuadPart) * 500.0 / second.QuadPart);

    int texts = 0, characters = 0, missing = 0;
    for (const DWORD start = GetTickCount(); GetTickCount() - start < time; ++texts)
    {
        clear();
        stop = 0;
        HANDLE threads[4];
        for (int i = 0; i < painters; ++i) threads[i] = CreateThread(NULL, 0, painting, NULL, 0, NULL);
        for (int line = 0; line < 8; ++line)
        {
            WCHAR text[24];
            for (int i = 0; i < 24; ++i) text[i] = letters[(texts * 192 + line * 24 + i) % known];
            layOut(font, 0, text, 24);
        }
        stop = 1;
        WaitForMultipleObjects(painters, threads, TRUE, INFINITE);
        for (int i = 0; i < painters; ++i) CloseHandle(threads[i]);
        drawNew(font, 0);
        for (int i = 0; i < at<int>(font, 0x280); ++i)
        {
            ++characters;
            if (!cells[i].drawn || !widths[i]) ++missing;
            else if (widths[i] != cells[i].width) ++wrong;
        }
    }
    printf("%d letters, %d texts, %d characters, %d uploads\n", known, texts, characters, (int)uploads);
    printf("%d EMPTY uploads (one crashes NVIDIA's driver), %d characters never drawn, %d with another width\n", (int)empty, missing, (int)wrong);
    printf("Refused by Windows: %d drawn, %d measured, %d laid out\n", (int)undrawn, (int)unmeasured, (int)unplaced);
    FontGuard::remove();
    const bool same = memcmp(before, code(0x4d7000), sizeof before) == 0;
    puts(same ? "ok: the program is as it was" : "FAILED: the program was left changed");
    return !same || empty || missing || wrong || undrawn;
}
