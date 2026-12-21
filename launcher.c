#define UNICODE
#include <windows.h>

static WCHAR path[32768], cmd[] = L"pythonw.exe -B start.py";
int WINAPI WinMain(HINSTANCE app, HINSTANCE previous, LPSTR args, int show) {
    DWORD n = GetModuleFileNameW(NULL, path, 32768);
    if (!n || n >= 32740) goto fail;
    while (n && path[n-1] != L'\\') --n;
    path[n] = 0;
    if (!n || !SetCurrentDirectoryW(path)) goto fail;
    lstrcatW(path, L"runtime\\pythonw.exe");
    static STARTUPINFOW si;
    static PROCESS_INFORMATION pi;
    si.cb = sizeof(si);
    if (!CreateProcessW(path, cmd, NULL, NULL, FALSE, 0, NULL, NULL, &si, &pi)) goto fail;
    CloseHandle(pi.hThread);
    CloseHandle(pi.hProcess);
    ExitProcess(0);
fail:
    MessageBoxW(NULL, L"Extrayez le dossier KotoLens complet avant de lancer l'application.", L"KotoLens", MB_ICONERROR);
    ExitProcess(1);
}
