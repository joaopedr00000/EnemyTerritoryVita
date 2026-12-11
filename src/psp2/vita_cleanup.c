#include <vitasdk.h>
#include <stdio.h>
#include <string.h>
#include "vita_cleanup_policy.h"
#define ROOT "ux0:/data/ETLegacy/"
#define BUILD 20u
extern void VitaBootLog(const char *);
static unsigned removed,errors,migrated;
static unsigned long long reclaimed;
static int IsFile(const char *path,SceIoStat *st)
{
    memset(st,0,sizeof(*st));
    return sceIoGetstat(path,st)>=0 && SCE_S_ISREG(st->st_mode);
}
static int Exists(const char *path){SceIoStat st;return sceIoGetstat(path,&st)>=0;}
static void RemoveFile(const char *path)
{
    SceIoStat st;
    if(!IsFile(path,&st))return;
    if(sceIoRemove(path)>=0){++removed;reclaimed+=(unsigned long long)st.st_size;}
    else ++errors;
}
static int Rotate(const char *kind)
{
    char now[128],prev[128],old[128];SceIoStat st;
    snprintf(now,sizeof(now),ROOT "%s-b%03u.log",kind,BUILD);
    snprintf(prev,sizeof(prev),ROOT "%s-b%03u-prev.log",kind,BUILD);
    if(IsFile(now,&st)){
        if(Exists(prev)&&(!IsFile(prev,&st)||sceIoRemove(prev)<0)){++errors;return 0;}
        if(sceIoRename(now,prev)<0){++errors;return 0;}
        return 1;
    }
    if(Exists(now)){++errors;return 0;}
    if(IsFile(prev,&st))return 1;
    if(Exists(prev)){++errors;return 0;}
    for(unsigned n=BUILD-1;n>0;--n){
        for(unsigned p=0;p<2;++p){
            snprintf(old,sizeof(old),ROOT "%s-b%03u%s.log",kind,n,p?"-prev":"");
            if(!IsFile(old,&st))continue;
            if(sceIoRename(old,prev)<0){++errors;return 0;}
            ++migrated;return 1;
        }
    }
    return 1;
}
void VitaCleanupStartup(void)
{
    int boot=Rotate("boot"),engine=Rotate("engine");
    /* Exact known historical names; no recursion, no wildcards over user data. */
    char path[128];
    for(unsigned n=1;n<BUILD;++n)for(unsigned p=0;p<2;++p){
        if(boot){snprintf(path,sizeof(path),ROOT "boot-b%03u%s.log",n,p?"-prev":"");if(VitaOldLogName(path+sizeof(ROOT)-1,BUILD))RemoveFile(path); }
        if(engine){snprintf(path,sizeof(path),ROOT "engine-b%03u%s.log",n,p?"-prev":"");if(VitaOldLogName(path+sizeof(ROOT)-1,BUILD))RemoveFile(path); }
    }
    if(engine){
        RemoveFile(ROOT "log.txt");
        RemoveFile(ROOT "log-prev.txt");
    }
    SceIoStat st;
    /* Only remove module copies whose replacements are actually installed. */
    if(IsFile("app0:/legacyvita/pak3_vita.pk3",&st)&&st.st_size>0){
        RemoveFile(ROOT "etmain/ui.mp.arm.suprx");
        if(IsFile("app0:/modules/cgame.mp.arm.suprx",&st)&&st.st_size>0)
            RemoveFile(ROOT "etmain/cgame.mp.arm.suprx");
        if(IsFile("app0:/modules/qagame.mp.arm.suprx",&st)&&st.st_size>0)
            RemoveFile(ROOT "etmain/qagame.mp.arm.suprx");
    }
}
void VitaCleanupReport(void)
{
    char msg[160];
    snprintf(msg,sizeof(msg),"cleanup complete removed=%u migrated=%u reclaimed=%llu bytes errors=%u",removed,migrated,reclaimed,errors);
    VitaBootLog(msg);
}
