#define WIN32_LEAN_AND_MEAN
#include <windows.h>

#include <BWAPI.h>

#include "DumpModule.h"

extern "C" __declspec(dllexport) void gameInit(BWAPI::Game* game) { BWAPI::BroodwarPtr = game; }

BOOL APIENTRY DllMain(HMODULE, DWORD reason, LPVOID)
{
    return TRUE;
}

extern "C" __declspec(dllexport) BWAPI::AIModule* newAIModule()
{
    DumpModule* m = new DumpModule();
#if defined(__MINGW32__)
    // Local patch: MSVC vtables carry one destructor slot, GCC two
    // (complete + deleting), so every server-side call lands one slot
    // off: BWAPI's onStart dispatch (+4) hits the GCC deleting dtor and
    // the module destroys itself on the first event. Advancing the vptr
    // by one slot re-aligns the layout: slot 0 (the server's delete)
    // becomes the GCC deleting dtor, onStart (+4) the real onStart.
    *reinterpret_cast<void***>(m) += 1;
#endif
    return m;
}
