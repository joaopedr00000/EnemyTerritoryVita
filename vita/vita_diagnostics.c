/* Original ET Vita diagnostic and one-shot local laboratory fixture. */
#include <psp2/io/fcntl.h>
#include <psp2/io/stat.h>
#include "game/q_shared.h"
#include "qcommon/qcommon.h"
#include "vita_paths.h"
void WetBootLog(const char *msg)
{
    SceUID fd = sceIoOpen(WET_DATA_ROOT "/boot.log", SCE_O_WRONLY|SCE_O_CREAT|SCE_O_APPEND, 0666);
    if (fd >= 0) {
        char line[512];
        int n = snprintf(line, sizeof(line), "%d %s\n", Sys_Milliseconds(), msg);
        if (n > 0) sceIoWrite(fd, line, n < (int)sizeof(line) ? n : (int)sizeof(line)-1);
        sceIoClose(fd);
    }
}
void WetStartFixture(void)
{
    SceUID fd = sceIoOpen(WET_DATA_ROOT "/vita3k-match.test", SCE_O_RDONLY, 0);
    if (fd < 0) return;
    sceIoClose(fd);
    if (sceIoRemove(WET_DATA_ROOT "/vita3k-match.test") < 0) return;
    WetBootLog("ORIGINAL: local battery requested");
    Cbuf_AddText("set sv_pure 0\nset g_gametype 2\nset g_warmup 0\nset g_doWarmup 0\nset g_teamForceBalance 0\nset sv_maxclients 4\nset activeAction \"team b 1 0 0\"\nmap battery\n");
}
