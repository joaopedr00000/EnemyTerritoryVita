/* Static native modules use distinct symbol namespaces. No desktop DLL execution. */
#include "game/q_shared.h"
#include "qcommon/qcommon.h"
typedef int (*WetEntry)(int,...);
typedef void (*WetInit)(int (*)(int,...));
extern int wet_cgame_vmMain(int,...),wet_qagame_vmMain(int,...),wet_ui_vmMain(int,...);
extern void wet_cgame_dllEntry(int (*)(int,...)),wet_qagame_dllEntry(int (*)(int,...)),wet_ui_dllEntry(int (*)(int,...));
static struct {const char *name;WetEntry entry;WetInit init;} mods[]={
    {"cgame",wet_cgame_vmMain,wet_cgame_dllEntry},
    {"qagame",wet_qagame_vmMain,wet_qagame_dllEntry},
    {"ui",wet_ui_vmMain,wet_ui_dllEntry}
};
char *Sys_GetDLLName(const char *name){return va("%s.mp.arm.suprx",name);}
void *Sys_LoadDll(const char *name,char *fqpath,WetEntry *entry,int (*syscalls)(int,...)){
    const char *game=Cvar_VariableString("fs_game");
    if(game&&*game&&Q_stricmp(game,"etmain")){
        Com_Printf("Native original modules do not support mod %s\n",game);return NULL;
    }
    for(unsigned i=0;i<sizeof(mods)/sizeof(mods[0]);++i)if(!strcmp(name,mods[i].name)){
        /* Original vm_t::fqpath is MAX_QPATH+1, NOT MAX_OSPATH.
         * Q_strncpyz pads its entire destination; passing 256 corrupted
         * neighboring VM entries and the renderer's backEndData pointers. */
        Q_strncpyz(fqpath,Sys_GetDLLName(name),MAX_QPATH+1);
        *entry=mods[i].entry;mods[i].init(syscalls);return &mods[i];
    }
    return NULL;
}
void Sys_UnloadDll(void *handle){(void)handle;}
