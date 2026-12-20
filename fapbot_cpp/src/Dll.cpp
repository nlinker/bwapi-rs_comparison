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
    return new DumpModule();
}
