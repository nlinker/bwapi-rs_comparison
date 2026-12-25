#define WIN32_LEAN_AND_MEAN
#include <windows.h>

#include <BWAPI.h>
#include <cstdio>

// Minimal AI module for the mingw/BWAPI vtable-ABI test: no BWEM, no
// BWEB, no game reads. The marker files prove which dispatcher slots ran.
class MinimalModule : public BWAPI::AIModule
{
    int frames = 0;

    void touch(const char* name)
    {
        FILE* f = std::fopen(name, "a");
        if (f) { std::fputs(name, f); std::fputc('\n', f); std::fclose(f); }
    }

public:
    void onStart() override { touch("bwapi-data/minimal.onstart.txt"); }
    void onFrame() override { if (++frames % 60 == 1) touch("bwapi-data/minimal.onframe.txt"); }
};

extern "C" __declspec(dllexport) void gameInit(BWAPI::Game* game) { BWAPI::BroodwarPtr = game; }

BOOL APIENTRY DllMain(HMODULE, DWORD, LPVOID) { return TRUE; }

extern "C" __declspec(dllexport) BWAPI::AIModule* newAIModule()
{
    MinimalModule* m = new MinimalModule();
    // Local patch: MSVC vtables carry one destructor slot, GCC two
    // (complete + deleting), so every server-side call lands one slot
    // off: BWAPI's onStart dispatch (+4) hits the GCC deleting dtor and
    // the module destroys itself on the first event. Advancing the vptr
    // by one slot re-aligns the layout: slot 0 (the server's delete)
    // becomes the GCC deleting dtor, onStart (+4) the real onStart.
    // *reinterpret_cast<void***>(m) += 1;
    return m;
}
