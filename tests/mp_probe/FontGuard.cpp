// Copyright (c) 2026 Alan Wang
// SPDX-License-Identifier: GPL-3.0-only
#include "CvGameCoreDLLPCH.h"
#include "FontGuard.h"

namespace
{
    // The SDK leaves out the Windows drawing header. These match ABC and TEXTMETRICW.
    struct Spacing { int before; UINT body; int after; };
    struct FontSize { LONG upTo[6], widest, rest[4]; WCHAR characters[4]; BYTE style[5]; };
    typedef char SameSize[sizeof(Spacing) == 12 && sizeof(FontSize) == 60 ? 1 : -1];

    typedef BOOL (WINAPI *Outline)(HDC, UINT, UINT, LPWORD, Spacing*);
    typedef BOOL (WINAPI *Plain)(HDC, UINT, UINT, LPWORD, LPINT);
    typedef BOOL (WINAPI *Metrics)(HDC, FontSize*);

    void** outlineSlot = NULL;
    void** plainSlot = NULL;
    Outline outline = NULL;
    Plain plain = NULL;
    Metrics metrics = NULL;

    // The hooks can run on another thread. Only count there.
    volatile LONG retried = 0, failed = 0, tooWide = 0, lastGlyph = 0, lastWidth = 0, lastError = 0;
    LONG reported = 0;

    // Another thread can hold the drawing context for a moment. A character is
    // measured once, so waiting is better than drawing it wrong until Civ V exits.
    // When a whole wait was in vain, the next ones are short.
    const int PATIENCE = 80, HASTE = 4;
    volatile LONG hopeless = 0;
    int tries() { return hopeless ? HASTE : PATIENCE; }
    void pause(int i) { Sleep(i < 10 ? 0 : 1); }

    // Civ V keeps one drawing context for each size of its text.
    struct Known { HDC dc; LONG widest; };
    Known sizes[16] = {};
    volatile LONG nextSize = 0;

    // The buffer's width, or -1 when Windows has never said.
    int widest(HDC dc)
    {
        FontSize m;
        for (int i = 0, most = tries(); i < most; ++i)
        {
            if (metrics(dc, &m) && m.widest > 0)
            {
                for (int k = 0; k < 16; ++k)
                    if (sizes[k].dc == dc) { sizes[k].widest = m.widest; return m.widest; }
                Known& size = sizes[(InterlockedIncrement(&nextSize) - 1) & 15];
                size.dc = NULL;
                size.widest = m.widest;
                size.dc = dc;
                return m.widest;
            }
            pause(i);
        }
        for (int k = 0; k < 16; ++k)
            if (sizes[k].dc == dc) return sizes[k].widest;
        return -1;
    }

    int fit(HDC dc, UINT glyph, bool known, int width)
    {
        const int limit = widest(dc);
        if (known && (limit < 0 || width <= limit)) return width;
        InterlockedExchange(&lastGlyph, (LONG)glyph);
        InterlockedExchange(&lastWidth, known ? width : -1);
        InterlockedIncrement(known ? &tooWide : &failed);
        return max(limit, 1);
    }

    template <class Call> bool measure(const Call& call)
    {
        const int most = tries();
        for (int i = 0; i < most; ++i)
        {
            if (call())
            {
                if (i) InterlockedIncrement(&retried);
                InterlockedExchange(&hopeless, 0);
                return true;
            }
            if (!i) InterlockedExchange(&lastError, (LONG)GetLastError());
            pause(i);
        }
        InterlockedExchange(&hopeless, 1);
        return false;
    }

    struct OutlineCall
    {
        HDC dc; UINT glyph; LPWORD glyphs; Spacing* abc;
        // A character without a width is an answer that the game cannot use.
        bool operator()() const { return outline(dc, glyph, 1, glyphs, abc) && abc->before + (int)abc->body > 0; }
    };
    struct PlainCall
    {
        HDC dc; UINT glyph; LPWORD glyphs; LPINT width;
        bool operator()() const { return plain(dc, glyph, 1, glyphs, width) && *width > 0; }
    };

    BOOL WINAPI outlineWidth(HDC dc, UINT glyph, UINT count, LPWORD glyphs, Spacing* abc)
    {
        if (count != 1 || !abc) return outline(dc, glyph, count, glyphs, abc);
        const OutlineCall call = {dc, glyph, glyphs, abc};
        const bool known = measure(call);
        const int width = known ? abc->before + (int)abc->body : 0, kept = fit(dc, glyph, known, width);
        if (!known || kept != width)
        {
            abc->before = 0;
            abc->body = (UINT)kept;
            abc->after = 0;
        }
        return TRUE;
    }

    BOOL WINAPI plainWidth(HDC dc, UINT glyph, UINT count, LPWORD glyphs, LPINT width)
    {
        if (count != 1 || !width) return plain(dc, glyph, count, glyphs, width);
        const PlainCall call = {dc, glyph, glyphs, width};
        const bool known = measure(call);
        *width = fit(dc, glyph, known, known ? *width : 0);
        return TRUE;
    }

    // Where the game's own program keeps the address of a function it imports from GDI.
    void** slot(BYTE* image, const char* name)
    {
        const IMAGE_DOS_HEADER* dos = (const IMAGE_DOS_HEADER*)image;
        if (dos->e_magic != IMAGE_DOS_SIGNATURE) return NULL;
        const IMAGE_NT_HEADERS* nt = (const IMAGE_NT_HEADERS*)(image + dos->e_lfanew);
        const IMAGE_DATA_DIRECTORY& table = nt->OptionalHeader.DataDirectory[IMAGE_DIRECTORY_ENTRY_IMPORT];
        if (nt->Signature != IMAGE_NT_SIGNATURE || !table.VirtualAddress) return NULL;
        for (const IMAGE_IMPORT_DESCRIPTOR* dll = (const IMAGE_IMPORT_DESCRIPTOR*)(image + table.VirtualAddress); dll->Name; ++dll)
        {
            if (_stricmp((const char*)(image + dll->Name), "gdi32.dll") != 0 || !dll->OriginalFirstThunk) continue;
            const IMAGE_THUNK_DATA* names = (const IMAGE_THUNK_DATA*)(image + dll->OriginalFirstThunk);
            IMAGE_THUNK_DATA* calls = (IMAGE_THUNK_DATA*)(image + dll->FirstThunk);
            for (; names->u1.AddressOfData; ++names, ++calls)
                if (!IMAGE_SNAP_BY_ORDINAL(names->u1.Ordinal) &&
                    strcmp((const char*)((const IMAGE_IMPORT_BY_NAME*)(image + names->u1.AddressOfData))->Name, name) == 0)
                    return (void**)&calls->u1.Function;
        }
        return NULL;
    }

    bool store(void** where, void* value)
    {
        DWORD before;
        if (!VirtualProtect(where, sizeof(void*), PAGE_READWRITE, &before)) return false;
        InterlockedExchangePointer(where, value);
        VirtualProtect(where, sizeof(void*), before, &before);
        return true;
    }
}

void FontGuard::install()
{
    // The match server's program draws no text and imports neither call.
    BYTE* image = (BYTE*)GetModuleHandleW(NULL);
    outlineSlot = slot(image, "GetCharABCWidthsI");
    plainSlot = slot(image, "GetCharWidthI");
    const HMODULE gdi = GetModuleHandleW(L"gdi32.dll");
    metrics = gdi ? (Metrics)GetProcAddress(gdi, "GetTextMetricsW") : NULL;
    if (!outlineSlot || !plainSlot || !metrics)
    {
        outlineSlot = plainSlot = NULL;
        return;
    }
    outline = (Outline)*outlineSlot;
    plain = (Plain)*plainSlot;
    if (!store(outlineSlot, (void*)&outlineWidth)) outlineSlot = NULL;
    if (!store(plainSlot, (void*)&plainWidth)) plainSlot = NULL;
}

void FontGuard::remove()
{
    // Leave a hook that another program has added since then.
    if (outlineSlot && *outlineSlot == (void*)&outlineWidth) store(outlineSlot, (void*)outline);
    if (plainSlot && *plainSlot == (void*)&plainWidth) store(plainSlot, (void*)plain);
    outlineSlot = plainSlot = NULL;
}

void FontGuard::update()
{
    const LONG total = retried + failed + tooWide;
    if (total == reported) return;
    reported = total;
    if (FILogFile* log = LOGFILEMGR.GetLog("CHMFont.log", 0))
        log->Msg("Character widths: %d needed another try, %d could not be measured, %d were too wide. "
                 "Last glyph %d, width %d, error %d, GDI objects %d",
                 (int)retried, (int)failed, (int)tooWide, (int)lastGlyph, (int)lastWidth, (int)lastError,
                 (int)GetGuiResources(GetCurrentProcess(), GR_GDIOBJECTS));
}
