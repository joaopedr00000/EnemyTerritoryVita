/* Restore only the player's Legacy controller bindings. */
#include <stdio.h>
#include <string.h>
#include "client/client.h"
#include "client/keys.h"
#include "vita_paths.h"
extern void WetBootLog(const char *);
extern int Key_StringToKeynum(char *);
static int WetControllerKey(const char *name){
    static const struct {const char *name;int key;} alias[]={
        {"CROSS",K_MOUSE1},{"CIRCLE",K_AUX2},{"SQUARE",K_AUX3},
        {"TRIANGLE",K_AUX4},{"LTRIGGER",K_AUX5},{"RTRIGGER",K_AUX6},
        {"LANALOG_LEFT",K_AUX7},{"LANALOG_RIGHT",K_AUX8},
        {"LANALOG_UP",K_AUX9},{"LANALOG_DOWN",K_AUX10}
    };
    for(unsigned i=0;i<sizeof(alias)/sizeof(alias[0]);++i)
        if(!Q_stricmp(name,alias[i].name))return alias[i].key;
    int k=Key_StringToKeynum((char*)name);
    if(k==K_AUX1)return K_MOUSE1;
    if((k>=K_AUX2&&k<=K_AUX10)||k==K_MOUSE1||k==K_MOUSE2||
       k==K_ENTER||k==K_UPARROW||k==K_DOWNARROW||
       k==K_LEFTARROW||k==K_RIGHTARROW||k==K_ESCAPE)return k;
    return -1;
}
static int ImportFile(const char *path){
    FILE *fp=fopen(path,"r");
    if(!fp)return 0;
    char line[2048], binding[1024];
    int count=0;
    while(fgets(line,sizeof(line),fp)){
        if(!strchr(line,'\n')&&!feof(fp)){
            int ch;while((ch=fgetc(fp))!='\n'&&ch!=EOF){}
            continue;
        }
        Cmd_TokenizeString(line);
        if(Cmd_Argc()!=3||Q_stricmp(Cmd_Argv(0),"bind"))continue;
        int k=WetControllerKey(Cmd_Argv(1));
        if(k<0)continue;
        Q_strncpyz(binding,Cmd_Argv(2),sizeof(binding));
        Key_SetBinding(k,binding);
        ++count;
    }
    fclose(fp);
    if(count){char msg[96];Com_sprintf(msg,sizeof(msg),"VITA: imported %d Legacy controller bindings",count);WetBootLog(msg);}
    return count;
}
static qboolean SafeProfile(const char *s){
    return s&&*s&&strlen(s)<64&&!strstr(s,"..")&&!strchr(s,'/')&&!strchr(s,'\\')&&!strchr(s,':');
}
void WetImportLegacyControls(void){
    char path[MAX_OSPATH];
    // Explicit file takes precedence, including if a player has multiple profiles.
    Cvar_Get("vita_legacy_bindings_imported","0",CVAR_ARCHIVE);
    if(Cvar_VariableIntegerValue("vita_legacy_bindings_imported"))return;
    int count=ImportFile(WET_DATA_ROOT "/legacy-controls.cfg");
    if(count){Cvar_Set("vita_legacy_bindings_imported","1");return;}
    char selected[64];
    Q_strncpyz(selected,Cvar_VariableString("cl_profile"),sizeof(selected));
    const char *roots[]={"ux0:data/ETLegacy/legacy","ux0:data/ETLegacy/etmain"};
    for(unsigned i=0;i<sizeof(roots)/sizeof(roots[0])&&!count;++i){
        if(SafeProfile(selected)){
            Com_sprintf(path,sizeof(path),"%s/profiles/%s/etconfig.cfg",roots[i],selected);
            count=ImportFile(path);
        }
        if(!count){
            char line[256];
            Com_sprintf(path,sizeof(path),"%s/profiles/defaultprofile.dat",roots[i]);
            FILE *fp=fopen(path,"r");
            if(!fp)continue;
            char *got=fgets(line,sizeof(line),fp);fclose(fp);
            if(!got)continue;
            Cmd_TokenizeString(line);
            if(Cmd_Argc()!=1||!SafeProfile(Cmd_Argv(0)))continue;
            char profile[64];Q_strncpyz(profile,Cmd_Argv(0),sizeof(profile));
            Com_sprintf(path,sizeof(path),"%s/profiles/%s/etconfig.cfg",roots[i],profile);
            count=ImportFile(path);
        }
    }
    if(count)Cvar_Set("vita_legacy_bindings_imported","1");
    else WetBootLog("VITA: no matching Legacy bindings found; use legacy-controls.cfg");
}
