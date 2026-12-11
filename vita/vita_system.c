/* Original ET native Vita system backend. */
#include <vitasdk.h>
#include <pthread.h>
#include <dirent.h>
#include <sys/stat.h>
#include "client/client.h"
#include "ui/keycodes.h"
#include "vita_paths.h"

unsigned int _newlib_heap_size_user=144*1024*1024;
extern void WetBootLog(const char *);
extern void WetStartFixture(void);
extern qboolean Sys_GetPacket(netadr_t *,msg_t *);
static uint64_t bootTime;
int Sys_Milliseconds(void) {
    uint64_t now=sceKernelGetProcessTimeWide();
    if (!bootTime) bootTime=now;
    return (int)((now-bootTime)/1000);
}
/* Keep the engine log open instead of opening/closing the SD file for
 * every Com_Printf. Writes stay immediate for hang diagnostics. */
static SceUID wetEngineLog=-1;
void Sys_Print(const char *msg) {
    if(wetEngineLog<0)
        wetEngineLog=sceIoOpen(WET_DATA_ROOT "/engine.log",SCE_O_WRONLY|SCE_O_CREAT|SCE_O_APPEND,0666);
    if(wetEngineLog>=0 && sceIoWrite(wetEngineLog,msg,strlen(msg))<0){
        sceIoClose(wetEngineLog);wetEngineLog=-1;
    }
}
void Sys_Error(const char *fmt,...) {
    char s[2048];va_list ap;va_start(ap,fmt);Q_vsnprintf(s,sizeof(s),fmt,ap);va_end(ap);
    WetBootLog(s); Sys_Print(s); Sys_Print("\n");
    sceKernelExitProcess(1);
    for(;;) sceKernelDelayThread(100000);
}
void Sys_Quit(void){sceKernelExitProcess(0);}
void Sys_ShowConsole(int level,qboolean close){(void)level;(void)close;}
void Sys_DisplaySystemConsole(qboolean show){(void)show;}
void Sys_SetErrorText(const char *s){WetBootLog(s);}
char *Sys_Cwd(void){return Sys_DefaultBasePath();}
char *Sys_GetCurrentUser(void){return "Player";}
char *Sys_GetClipboardData(void){return NULL;}
qboolean Sys_IsNumLockDown(void){return qfalse;}
qboolean Sys_CheckCD(void){return qtrue;}
qboolean Sys_LowPhysicalMemory(void){return qtrue;}
int Sys_GetProcessorId(void){return CPUID_GENERIC;}
int Sys_GetHighQualityCPU(void){return 1;}
unsigned int Sys_ProcessorCount(void){return 3;}
float Sys_GetCPUSpeed(void){return (float)scePowerGetArmClockFrequency();}
void Sys_SnapVector(float *v){v[0]=roundf(v[0]);v[1]=roundf(v[1]);v[2]=roundf(v[2]);}
void Sys_BeginProfiling(void){}
void Sys_EndProfiling(void){}
void Sys_StartProcess(char *cmd,qboolean quit){(void)cmd;(void)quit;Com_Printf("Process launch unsupported on Vita\n");}
void Sys_OpenURL(const char *url,qboolean quit){(void)url;(void)quit;Com_Printf("External URL launch unsupported on Vita\n");}
void *Sys_InitializeCriticalSection(void){pthread_mutex_t *m=malloc(sizeof(*m));if(!m)Sys_Error("Mutex allocation failed");pthread_mutexattr_t a;pthread_mutexattr_init(&a);pthread_mutexattr_settype(&a,PTHREAD_MUTEX_RECURSIVE);pthread_mutex_init(m,&a);pthread_mutexattr_destroy(&a);return m;}
void Sys_EnterCriticalSection(void *p){pthread_mutex_lock(p);}
void Sys_LeaveCriticalSection(void *p){pthread_mutex_unlock(p);}
void Sys_BeginStreamedFile(fileHandle_t f,int ahead){(void)f;(void)ahead;}
void Sys_EndStreamedFile(fileHandle_t f){(void)f;}
int Sys_StreamedRead(void *buf,int size,int count,fileHandle_t f){if(size<=0||count<=0||count>0x7fffffff/size)return 0;return FS_Read(buf,size*count,f)/size;}
void Sys_StreamSeek(fileHandle_t f,int offset,int origin){FS_Seek(f,offset,origin);}
#define WET_FILES 4096
static void ListDir(const char *base,const char *relative,const char *ext,const char *filter,qboolean dirs,char **list,int *count,int depth){
    char dir[MAX_OSPATH],full[MAX_OSPATH],rel[MAX_OSPATH];DIR *d;struct dirent *de;struct stat st;
    if(depth>16||*count>=WET_FILES-1)return;
    Com_sprintf(dir,sizeof(dir),"%s%s%s",base,*relative?"/":"",relative);
    d=opendir(dir);if(!d)return;
    while((de=readdir(d))!=NULL&&*count<WET_FILES-1){
        if(!strcmp(de->d_name,".")||!strcmp(de->d_name,".."))continue;
        Com_sprintf(rel,sizeof(rel),"%s%s%s",relative,*relative?"/":"",de->d_name);
        Com_sprintf(full,sizeof(full),"%s/%s",base,rel);
        if(stat(full,&st)<0)continue;
        if(filter){
            if(S_ISDIR(st.st_mode))ListDir(base,rel,ext,filter,dirs,list,count,depth+1);
            if(*count<WET_FILES-1&&Com_FilterPath((char*)filter,rel,qfalse))list[(*count)++]=CopyString(rel);
        }else if((S_ISDIR(st.st_mode)!=0)==dirs){
            int len=strlen(de->d_name),el=strlen(ext);
            if(!el||(len>=el&&!Q_stricmp(de->d_name+len-el,ext)))list[(*count)++]=CopyString(de->d_name);
        }
    }closedir(d);
}
char **Sys_ListFiles(const char *dir,const char *extension,char *filter,int *numfiles,qboolean dirs){
    char *list[WET_FILES];int n=0;
    if(!extension)extension="";
    if(!strcmp(extension,"/")){extension="";dirs=qtrue;}
    ListDir(dir,"",extension,filter,dirs,list,&n,0);*numfiles=n;
    if(!n)return NULL;
    char **out=Z_Malloc((n+1)*sizeof(*out));memcpy(out,list,n*sizeof(*out));out[n]=NULL;return out;
}
void Sys_FreeFileList(char **list){if(!list)return;for(int i=0;list[i];++i)Z_Free(list[i]);Z_Free(list);}
#define EVENT_COUNT 256
static sysEvent_t events[EVENT_COUNT];static unsigned head,tail;
void Sys_QueEvent(int time,sysEventType_t type,int value,int value2,int len,void *ptr){
    sysEvent_t *e=&events[head&(EVENT_COUNT-1)];
    if(head-tail>=EVENT_COUNT){if(e->evPtr)Z_Free(e->evPtr);++tail;}
    ++head;e->evTime=time?time:Sys_Milliseconds();e->evType=type;e->evValue=value;e->evValue2=value2;e->evPtrLength=len;e->evPtr=ptr;
}
static unsigned char held[256];
static int lastInputTime;
static void PollInput(void){
    int now=Sys_Milliseconds();if(now==lastInputTime)return;lastInputTime=now;
    SceCtrlData pad;memset(&pad,0,sizeof(pad));if(sceCtrlPeekBufferPositive(0,&pad,1)<=0)return;
    unsigned char want[256]={0};qboolean ui=Key_GetCatcher()!=0;
    #define BTN(b,k) do{if(pad.buttons&(b))want[(k)]=1;}while(0)
    BTN(SCE_CTRL_UP,K_UPARROW);BTN(SCE_CTRL_DOWN,K_DOWNARROW);
    BTN(SCE_CTRL_LEFT,K_LEFTARROW);BTN(SCE_CTRL_RIGHT,K_RIGHTARROW);
    BTN(SCE_CTRL_CROSS,ui?K_ENTER:K_SPACE);BTN(SCE_CTRL_CIRCLE,ui?K_ESCAPE:'c');
    BTN(SCE_CTRL_SQUARE,'r');BTN(SCE_CTRL_TRIANGLE,'f');
    BTN(SCE_CTRL_START,K_ESCAPE);BTN(SCE_CTRL_SELECT,K_TAB);
    BTN(SCE_CTRL_RTRIGGER,K_MOUSE1);BTN(SCE_CTRL_LTRIGGER,K_MOUSE2);
    #undef BTN
    if(!ui){if(pad.ly<90)want['w']=1;if(pad.ly>166)want['s']=1;if(pad.lx<90)want['a']=1;if(pad.lx>166)want['d']=1;}
    for(int i=0;i<256;++i)if(held[i]!=want[i]){held[i]=want[i];Sys_QueEvent(now,SE_KEY,i,want[i],0,NULL);}
    int x=(int)pad.rx-128,y=(int)pad.ry-128;
    if(abs(x)<18)x=0;if(abs(y)<18)y=0;
    if(x||y)Sys_QueEvent(now,SE_MOUSE,x/12,y/12,0,NULL);
}
void IN_Init(void){sceCtrlSetSamplingMode(SCE_CTRL_MODE_ANALOG_WIDE);}
void IN_Shutdown(void){}
void IN_Frame(void){PollInput();}
void IN_Activate(void){}
void Sys_SendKeyEvents(void){PollInput();}
static byte packetData[MAX_MSGLEN];
sysEvent_t Sys_GetEvent(void){
    sysEvent_t ev;netadr_t from;msg_t msg;
    if(head!=tail)return events[tail++&(EVENT_COUNT-1)];
    PollInput();
    MSG_Init(&msg,packetData,sizeof(packetData));
    if(Sys_GetPacket(&from,&msg)){int len=sizeof(from)+msg.cursize;netadr_t *p=Z_Malloc(len);*p=from;memcpy(p+1,msg.data,msg.cursize);Sys_QueEvent(0,SE_PACKET,0,0,len,p);}
    if(head!=tail)return events[tail++&(EVENT_COUNT-1)];
    memset(&ev,0,sizeof(ev));ev.evTime=Sys_Milliseconds();return ev;
}
void Sys_Init(void){Cvar_Set("arch","PS Vita ARM");IN_Init();}
static int EngineThread(SceSize argc,void *arg){
    (void)argc;(void)arg;
    Sys_DefaultInstallPath();
    sceIoRemove(WET_DATA_ROOT "/boot.log");sceIoRemove(WET_DATA_ROOT "/engine.log");
    WetBootLog("ORIGINAL: starting engine");
    WetBootLog("ORIGINAL: build O019");
    char cmd[]="+set com_hunkMegs 64 +set com_zoneMegs 24 +set com_soundMegs 8 +set r_cache 1 +set r_cacheShaders 1 +set r_cacheModels 0 +set r_mode 3 +set r_smp 0 +set r_fullscreen 1 +set r_picmip 1 +set r_texturebits 32 +set r_ext_compressed_textures 0 +set r_clampToEdge 1 +set vm_cgame 0 +set vm_game 0 +set vm_ui 0";
    Com_Init(cmd);NET_Init();
    WetBootLog("ORIGINAL: engine initialized");
    WetStartFixture();
    while(1)Com_Frame();
    return 0;
}
int main(void){
    SceUID th=sceKernelCreateThread("OriginalET",EngineThread,0x40,0x200000,0,0,NULL);
    if(th<0)return 1;
    if(sceKernelStartThread(th,0,NULL)<0)return 1;
    sceKernelWaitThreadEnd(th,NULL,NULL);return 0;
}

/* Vita files do not need executable POSIX permission bits for native modules. */
void Sys_Chmod(char *file,int mode){struct stat st;if(stat(file,&st)==0)chmod(file,st.st_mode|mode);}
