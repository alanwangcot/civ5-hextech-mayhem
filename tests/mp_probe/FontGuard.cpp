// Copyright (c) 2026 Alan Wang
// SPDX-License-Identifier: GPL-3.0-only
#include "CvGameCoreDLLPCH.h"
#include "FontGuard.h"

extern "C" LONGLONG _InterlockedCompareExchange64(volatile LONGLONG*, LONGLONG, LONGLONG);
#pragma intrinsic(_InterlockedCompareExchange64)

namespace
{
    // The SDK leaves out the Windows drawing header. These match ABC and TEXTMETRICW.
    struct Spacing { int before; UINT body; int after; };
    struct FontSize { LONG upTo[6], widest, rest[4]; WCHAR characters[4]; BYTE style[5]; };
    typedef char SameSize[sizeof(Spacing) == 12 && sizeof(FontSize) == 60 ? 1 : -1];

    typedef BOOL (WINAPI *Outline)(HDC, UINT, UINT, LPWORD, Spacing*);
    typedef BOOL (WINAPI *Plain)(HDC, UINT, UINT, LPWORD, LPINT);
    typedef BOOL (WINAPI *Metrics)(HDC, FontSize*);
    typedef BOOL (WINAPI *Draw)(HDC, int, int, UINT, const RECT*, LPCWSTR, UINT, const INT*);
    typedef DWORD (WINAPI *Place)(HDC, LPCWSTR, int, int, void*, DWORD);

    void** outlineSlot = NULL;
    void** plainSlot = NULL;
    void** drawSlot = NULL;
    void** placeSlot = NULL;
    Outline outline = NULL;
    Plain plain = NULL;
    Metrics metrics = NULL;
    Draw draw = NULL;
    Place place = NULL;

    // One thread at a time uses Civ V's drawing contexts. Windows refuses the others.
    // Nothing but Windows' own drawing calls runs inside, so nobody can wait in a circle.
    CRITICAL_SECTION drawing;
    struct Turn
    {
        Turn() { EnterCriticalSection(&drawing); }
        ~Turn() { LeaveCriticalSection(&drawing); }
    };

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
        bool operator()() const { return outline(dc, glyph, 1, glyphs, abc) != 0; }
    };
    struct PlainCall
    {
        HDC dc; UINT glyph; LPWORD glyphs; LPINT width;
        bool operator()() const { return plain(dc, glyph, 1, glyphs, width) != 0; }
    };

    BOOL WINAPI outlineWidth(HDC dc, UINT glyph, UINT count, LPWORD glyphs, Spacing* abc)
    {
        if (count != 1 || !abc) return outline(dc, glyph, count, glyphs, abc);
        const Turn turn;
        const OutlineCall call = {dc, glyph, glyphs, abc};
        // A character can have no width of its own. The game cannot use that answer.
        const int width = measure(call) ? abc->before + (int)abc->body : 0;
        const bool known = width > 0;
        const int kept = fit(dc, glyph, known, width);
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
        const Turn turn;
        const PlainCall call = {dc, glyph, glyphs, width};
        const int own = measure(call) ? *width : 0;
        *width = fit(dc, glyph, own > 0, own);
        return TRUE;
    }

    BOOL WINAPI drawText(HDC dc, int x, int y, UINT options, const RECT* box, LPCWSTR text, UINT count, const INT* widths)
    {
        const Turn turn;
        return draw(dc, x, y, options, box, text, count, widths);
    }

    DWORD WINAPI placeText(HDC dc, LPCWSTR text, int count, int most, void* result, DWORD options)
    {
        const Turn turn;
        return place(dc, text, count, most, result, options);
    }

    // Civ V's table of the characters that a font has on its texture.
    struct Cell { WORD glyph; int width; BYTE corners[36]; volatile BYTE drawn; };
    typedef char SameCell[sizeof(Cell) == 0x30 ? 1 : -1];
    typedef int (__fastcall *Find)(BYTE* font, int, UINT glyph);
    Find find = NULL;
    volatile LONG adding = 0;

    // Civ V finds a character's cell here, and adds the character when it is new. It
    // marks the cell for drawing before it has the width, while other threads draw all
    // marked cells. Such a picture is 0 wide. Mark the cell when it is complete.
    int __fastcall findCell(BYTE* font, int, UINT glyph)
    {
        volatile int& known = (*(int**)(font + 0x27c))[(WORD)glyph];
        const int ready = known;
        if (ready != -1 && !adding) return ready;
        const Turn turn;
        if (known != -1) return known;
        InterlockedExchange(&adding, 1);
        const int cell = find(font, 0, glyph);
        (*(Cell**)(font + 0x278))[cell].drawn = 0;
        InterlockedExchange(&adding, 0);
        return cell;
    }

    // The code around the two calls to that function, and where it marks the cell. It is
    // the same in Civ V's DirectX 9, DirectX 11 and tablet programs. -1 is any byte.
    const short LINE[] = {0x0f,0xb7,0x54,0x7c,0x34,0x52,0x8b,0xce,0xe8,-1,-1,-1,-1,0x89,0x84,0xbc,0x34,0x60,0,0};
    const short SINGLE[] = {0x50,0x8b,0xce,0xe8,-1,-1,-1,-1,0x85,0xc0,0x7c,0x1c,0x3b,0x86,0x84,2,0,0};
    const short MARK[] = {0xc6,0x44,0x11,0x2c,0,0x8b,0x86,0x7c,2,0,0,0x8b,0x8e,0x80,2,0,0,0x89,0x0c,0x98};
    BYTE* calls[2] = {};
    BYTE* mark = NULL;

    template <int N> BYTE* search(BYTE* from, size_t size, const short (&bytes)[N])
    {
        for (BYTE* at = from; at + N <= from + size; ++at)
        {
            int i = 0;
            while (i < N && (bytes[i] < 0 || bytes[i] == at[i])) ++i;
            if (i == N) return at;
        }
        return NULL;
    }

    BYTE* target(BYTE* call) { return call + 4 + *(int*)call; }

    // Other threads can be running this code, so change it in one step.
    void aim(BYTE* call, void* function)
    {
        DWORD before;
        if (!VirtualProtect(call, 4, PAGE_EXECUTE_READWRITE, &before)) return;
        volatile LONGLONG* whole = (volatile LONGLONG*)((size_t)call & ~(size_t)7);
        LONGLONG was, now;
        do
        {
            now = was = *whole;
            *(int*)((BYTE*)&now + ((size_t)call & 7)) = (int)((BYTE*)function - call - 4);
        }
        while (_InterlockedCompareExchange64(whole, now, was) != was);
        VirtualProtect(call, 4, before, &before);
        FlushInstructionCache(GetCurrentProcess(), call, 4);
    }

    void setMark(BYTE value)
    {
        DWORD before;
        if (!VirtualProtect(mark, 1, PAGE_EXECUTE_READWRITE, &before)) return;
        *(volatile BYTE*)mark = value;
        VirtualProtect(mark, 1, before, &before);
        FlushInstructionCache(GetCurrentProcess(), mark, 1);
    }

    bool orderCells(BYTE* image)
    {
        const IMAGE_NT_HEADERS* nt = (const IMAGE_NT_HEADERS*)(image + ((const IMAGE_DOS_HEADER*)image)->e_lfanew);
        BYTE* line = search(image + nt->OptionalHeader.BaseOfCode, nt->OptionalHeader.SizeOfCode, LINE);
        BYTE* single = line ? search(line, 0x400, SINGLE) : NULL;
        if (!single) return false;
        calls[0] = line + 9;
        calls[1] = single + 4;
        BYTE* const add = target(calls[0]);
        if (target(calls[1]) != add || ((size_t)calls[0] & 7) > 4 || ((size_t)calls[1] & 7) > 4) return false;
        BYTE* const at = search(add, 0x100, MARK);
        if (!at) return false;
        find = (Find)add;
        mark = at + 4;
        // From here to the last line a cell may be marked twice, never too few times.
        aim(calls[0], (void*)&findCell);
        aim(calls[1], (void*)&findCell);
        if (target(calls[0]) != (BYTE*)&findCell || target(calls[1]) != (BYTE*)&findCell)
        {
            aim(calls[0], add);
            aim(calls[1], add);
            mark = NULL;
            return false;
        }
        setMark(1);
        return true;
    }

    void restoreCells()
    {
        if (!mark) return;
        setMark(0);
        aim(calls[0], (void*)find);
        aim(calls[1], (void*)find);
        mark = NULL;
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

    template <class Call> void hook(void**& where, Call& original, Call replacement)
    {
        if (!where) return;
        original = (Call)*where;
        if (!store(where, (void*)replacement)) where = NULL;
    }

    template <class Call> void unhook(void**& where, Call original, Call replacement)
    {
        // Leave a hook that another program has added since then.
        if (where && *where == (void*)replacement) store(where, (void*)original);
        where = NULL;
    }

    bool installed = false, ordered = false, told = false;

    void guard(BYTE* image)
    {
        // The match server's program draws no text and imports none of these calls.
        outlineSlot = slot(image, "GetCharABCWidthsI");
        plainSlot = slot(image, "GetCharWidthI");
        const HMODULE gdi = GetModuleHandleW(L"gdi32.dll");
        metrics = gdi ? (Metrics)GetProcAddress(gdi, "GetTextMetricsW") : NULL;
        if (!outlineSlot || !plainSlot || !metrics)
        {
            outlineSlot = plainSlot = NULL;
            return;
        }
        drawSlot = slot(image, "ExtTextOutW");
        placeSlot = slot(image, "GetCharacterPlacementW");
        InitializeCriticalSection(&drawing);
        installed = true;
        hook(outlineSlot, outline, &outlineWidth);
        hook(plainSlot, plain, &plainWidth);
        hook(drawSlot, draw, &drawText);
        hook(placeSlot, place, &placeText);
        ordered = orderCells(image);
    }
}

void FontGuard::install() { guard((BYTE*)GetModuleHandleW(NULL)); }

void FontGuard::remove()
{
    if (!installed) return;
    restoreCells();
    unhook(outlineSlot, outline, &outlineWidth);
    unhook(plainSlot, plain, &plainWidth);
    unhook(drawSlot, draw, &drawText);
    unhook(placeSlot, place, &placeText);
    // Wait for a character that is being added.
    { const Turn turn; }
    DeleteCriticalSection(&drawing);
    installed = ordered = false;
}

void FontGuard::update()
{
    const LONG total = retried + failed + tooWide;
    if (total == reported && told) return;
    FILogFile* log = LOGFILEMGR.GetLog("CHMFont.log", 0);
    if (log && !told) log->Msg("New characters are drawn only when complete: %s", ordered ? "yes" : "NO, this program is not known");
    told = true;
    if (total == reported) return;
    reported = total;
    if (log)
        log->Msg("Character widths: %d needed another try, %d could not be measured, %d were too wide. "
                 "Last glyph %d, width %d, error %d, GDI objects %d",
                 (int)retried, (int)failed, (int)tooWide, (int)lastGlyph, (int)lastWidth, (int)lastError,
                 (int)GetGuiResources(GetCurrentProcess(), GR_GDIOBJECTS));
}
