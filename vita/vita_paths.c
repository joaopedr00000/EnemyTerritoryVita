/* Original ET platform adaptation; no ET: Legacy code. */
#include <psp2/io/stat.h>
#include "game/q_shared.h"
#include "qcommon/qcommon.h"
#include "vita_paths.h"

static char dataRoot[] = WET_DATA_ROOT;
static char noCD[] = "";

static void EnsureDirectory(const char *path)
{
    SceIoStat st;
    int rc = sceIoMkdir(path, 0777);
    if (rc < 0 && (sceIoGetstat(path, &st) < 0 || !SCE_S_ISDIR(st.st_mode)))
        Sys_Error("Cannot create Vita data directory %s (0x%08x)", path, (unsigned)rc);
}

static char *DataRoot(void)
{
    EnsureDirectory(dataRoot);
    EnsureDirectory(WET_DATA_ETMAIN);
    return dataRoot;
}

void Sys_Mkdir(const char *path) { size_t n=strlen(path); if(n && path[n-1]==':') return; EnsureDirectory(path); }
char *Sys_DefaultBasePath(void) { return DataRoot(); }
char *Sys_DefaultInstallPath(void) { return DataRoot(); }
char *Sys_DefaultHomePath(void) { return DataRoot(); }
char *Sys_DefaultCDPath(void) { return noCD; }
