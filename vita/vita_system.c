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
static int hires_x, hires_y;
static int cross_key = K_MOUSE1, circle_key = K_AUX2, touch_down;
static int touch_min_x = 0, touch_max_x = 1919, touch_min_y = 0, touch_max_y = 1087;
static unsigned int input_polls, button_changes, touch_polls;
static int menu_mode;
extern void WetBootLog(const char *stage);
static int IsMenu(void) { return (cls.keyCatchers & KEYCATCH_UI) && !(cls.keyCatchers & KEYCATCH_CONSOLE); }
static int NormalizeTouch(int n, int lo, int hi) {
    if (n < lo) n = lo;
    if (n > hi) n = hi;
    return (n-lo)*10000/(hi-lo);
}
/*
===============
IN_Frame
===============
*/
static uint32_t oldkeys, oldanalogs;
static void WetKeyEvent(int key, int value, int time){
	Sys_QueEvent(time, SE_KEY, key, value, 0, NULL);
    if (value && button_changes < 12) {
        char msg[96];
        snprintf(msg,sizeof(msg),"input key=%d catcher=0x%x",key,cls.keyCatchers);
        WetBootLog(msg);
    }
}

static void Sys_SetKeys(uint32_t keys, int time){
	if((keys & SCE_CTRL_START) != (oldkeys & SCE_CTRL_START))
		WetKeyEvent(K_ESCAPE, (keys & SCE_CTRL_START) == SCE_CTRL_START, time);
	if((keys & SCE_CTRL_SELECT) != (oldkeys & SCE_CTRL_SELECT))
		WetKeyEvent(K_ENTER, (keys & SCE_CTRL_SELECT) == SCE_CTRL_SELECT, time);
	if((keys & SCE_CTRL_UP) != (oldkeys & SCE_CTRL_UP))
		WetKeyEvent(K_UPARROW, (keys & SCE_CTRL_UP) == SCE_CTRL_UP, time);
	if((keys & SCE_CTRL_DOWN) != (oldkeys & SCE_CTRL_DOWN))
		WetKeyEvent(K_DOWNARROW, (keys & SCE_CTRL_DOWN) == SCE_CTRL_DOWN, time);
	if((keys & SCE_CTRL_LEFT) != (oldkeys & SCE_CTRL_LEFT))
		WetKeyEvent(K_LEFTARROW, (keys & SCE_CTRL_LEFT) == SCE_CTRL_LEFT, time);
	if((keys & SCE_CTRL_RIGHT) != (oldkeys & SCE_CTRL_RIGHT))
		WetKeyEvent(K_RIGHTARROW, (keys & SCE_CTRL_RIGHT) == SCE_CTRL_RIGHT, time);
	if((keys & SCE_CTRL_TRIANGLE) != (oldkeys & SCE_CTRL_TRIANGLE))
		WetKeyEvent(K_AUX4, (keys & SCE_CTRL_TRIANGLE) == SCE_CTRL_TRIANGLE, time);
	if((keys & SCE_CTRL_SQUARE) != (oldkeys & SCE_CTRL_SQUARE))
		WetKeyEvent(K_AUX3, (keys & SCE_CTRL_SQUARE) == SCE_CTRL_SQUARE, time);
	if ((keys & SCE_CTRL_CIRCLE) != (oldkeys & SCE_CTRL_CIRCLE)) {
        if (keys & SCE_CTRL_CIRCLE) circle_key = menu_mode ? K_ESCAPE : K_AUX2;
        WetKeyEvent(circle_key, !!(keys & SCE_CTRL_CIRCLE), time);
    }
	if ((keys & SCE_CTRL_CROSS) != (oldkeys & SCE_CTRL_CROSS)) {
        if (keys & SCE_CTRL_CROSS) cross_key = menu_mode ? K_ENTER : K_MOUSE1;
        WetKeyEvent(cross_key, !!(keys & SCE_CTRL_CROSS), time);
    }
	if((keys & SCE_CTRL_LTRIGGER) != (oldkeys & SCE_CTRL_LTRIGGER))
		WetKeyEvent(K_AUX5, (keys & SCE_CTRL_LTRIGGER) == SCE_CTRL_LTRIGGER, time);
	if((keys & SCE_CTRL_RTRIGGER) != (oldkeys & SCE_CTRL_RTRIGGER))
		WetKeyEvent(K_AUX6, (keys & SCE_CTRL_RTRIGGER) == SCE_CTRL_RTRIGGER, time);
}

static void IN_RescaleAnalog(int *x, int *y, int dead) {

	float analogX = (float) *x;
	float analogY = (float) *y;
	float deadZone = (float) dead;
	float maximum = 32768.0f;
	float magnitude = sqrt(analogX * analogX + analogY * analogY);
	if (magnitude >= deadZone)
	{
		float scalingFactor = maximum / magnitude * (magnitude - deadZone) / (maximum - deadZone);
		*x = (int) (analogX * scalingFactor);
		*y = (int) (analogY * scalingFactor);
	} else {
		*x = 0;
		*y = 0;
	}
}

// Left analog virtual values
#define LANALOG_LEFT  0x01
#define LANALOG_RIGHT 0x02
#define LANALOG_UP    0x04
#define LANALOG_DOWN  0x08

static int old_x = -1, old_y;

extern int VitaIMEActive(void);
extern void VitaIMEPoll(void);
static void PollInput(void)
{
    static int lastPoll=-8;
    int now=Sys_Milliseconds();
    if(now-lastPoll<8)return;
    lastPoll=now;
    static int suppressUntilRelease;
    if (VitaIMEActive()) {
        VitaIMEPoll();
        suppressUntilRelease = 1;
        return;
    }
    if (suppressUntilRelease) {
        SceCtrlData held = {0};
        SceTouchData finger = {0};
        if (sceCtrlPeekBufferPositive(0,&held,1) <= 0 || held.buttons ||
            sceTouchPeek(SCE_TOUCH_PORT_FRONT,&finger,1) <= 0 || finger.reportNum) return;
        oldkeys = oldanalogs = 0;
        old_x = -1; touch_down = 0; hires_x = hires_y = 0;
        Key_ClearStates();
        suppressUntilRelease = 0;
        return;
    }
	SceCtrlData keys = {0};
    int rc = sceCtrlPeekBufferPositive(0, &keys, 1);
    int time = Sys_Milliseconds();
    int old_menu = menu_mode;
    menu_mode = IsMenu();
    ++input_polls;
    if (rc <= 0) {
        if (input_polls == 1 || input_polls % 1200 == 0) {
            char msg[80]; snprintf(msg,sizeof(msg),"controller poll rc=%d",rc); WetBootLog(msg);
        }
        keys.buttons = oldkeys;
        keys.lx = keys.ly = keys.rx = keys.ry = 127;
    } else if (keys.buttons != oldkeys) {
        ++button_changes;
        Sys_SetKeys(keys.buttons, time);
        oldkeys = keys.buttons;
    }
    if (old_menu && !menu_mode && touch_down) {
        WetKeyEvent(K_MOUSE1, 0, time); touch_down = 0;
    }
    if (input_polls == 1 || input_polls % 1200 == 0) {
        char msg[160];
        snprintf(msg,sizeof(msg),"input heartbeat polls=%u changes=%u touches=%u rc=%d catcher=0x%x",input_polls,button_changes,touch_polls,rc,cls.keyCatchers);
        WetBootLog(msg);
    }
	
	// Emulating mouse with touch
	SceTouchData touch = {0};
    int trc = sceTouchPeek(SCE_TOUCH_PORT_FRONT, &touch, 1);
    if (trc > 0) {
        if (touch.reportNum > 0) {
            int x = touch.report[0].x, y = touch.report[0].y;
            if (menu_mode) {
                // Normalized absolute UI coordinates, encoded as a reserved SE_MOUSE dx.
                Sys_QueEvent(time, SE_MOUSE, -10000-NormalizeTouch(x,touch_min_x,touch_max_x), NormalizeTouch(y,touch_min_y,touch_max_y), 0, NULL);
                if (!touch_down) {
                    ++touch_polls;
                    WetKeyEvent(K_MOUSE1, 1, time);
                    touch_down = 1;
                }
            } else if (old_x != -1) {
                Sys_QueEvent(time, SE_MOUSE, x-old_x, y-old_y, 0, NULL);
            }
            old_x = x; old_y = y;
        } else {
            if (touch_down) WetKeyEvent(K_MOUSE1, 0, time);
            touch_down = 0; old_x = -1;
        }
    }
	
	// Emulating mouse with right analog
	int right_x = (keys.rx - 127) * 256;
	int right_y = (keys.ry - 127) * 256;
	IN_RescaleAnalog(&right_x, &right_y, 7680);
	hires_x += right_x;
	hires_y += right_y;
	if (hires_x != 0 || hires_y != 0) {
		// increase slowdown variable to slow down aiming, could be made user-adjustable
		int slowdown = 1024;
		Sys_QueEvent(time, SE_MOUSE, hires_x / slowdown, hires_y / slowdown, 0, NULL);
		hires_x %= slowdown;
		hires_y %= slowdown;
	}
	
	// Emulating keys with left analog (TODO: Replace this dirty hack with a serious implementation)
	uint32_t virt_buttons = 0x00;
	if (keys.lx < 80) virt_buttons += LANALOG_LEFT;
	else if (keys.lx > 160) virt_buttons += LANALOG_RIGHT;
	if (keys.ly < 80) virt_buttons += LANALOG_UP;
	else if (keys.ly > 160) virt_buttons += LANALOG_DOWN;
	if (virt_buttons != oldanalogs){
		if((virt_buttons & LANALOG_LEFT) != (oldanalogs & LANALOG_LEFT))
			WetKeyEvent(K_AUX7, (virt_buttons & LANALOG_LEFT) == LANALOG_LEFT, time);
		if((virt_buttons & LANALOG_RIGHT) != (oldanalogs & LANALOG_RIGHT))
			WetKeyEvent(K_AUX8, (virt_buttons & LANALOG_RIGHT) == LANALOG_RIGHT, time);
		if((virt_buttons & LANALOG_UP) != (oldanalogs & LANALOG_UP))
			WetKeyEvent(K_AUX9, (virt_buttons & LANALOG_UP) == LANALOG_UP, time);
		if((virt_buttons & LANALOG_DOWN) != (oldanalogs & LANALOG_DOWN))
			WetKeyEvent(K_AUX10, (virt_buttons & LANALOG_DOWN) == LANALOG_DOWN, time);
	}
	oldanalogs = virt_buttons;
	
}

/*
===============
IN_Init
===============
*/
void IN_Init()
{
	int padrc = sceCtrlSetSamplingMode(SCE_CTRL_MODE_ANALOG_WIDE);
    int touchrc = sceTouchSetSamplingState(SCE_TOUCH_PORT_FRONT, SCE_TOUCH_SAMPLING_STATE_START);
    SceTouchPanelInfo panel;
    if (sceTouchGetPanelInfo(SCE_TOUCH_PORT_FRONT,&panel) >= 0 && panel.maxAaX > panel.minAaX && panel.maxAaY > panel.minAaY) {
        touch_min_x=panel.minAaX; touch_max_x=panel.maxAaX;
        touch_min_y=panel.minAaY; touch_max_y=panel.maxAaY;
    }
    char msg[160]; snprintf(msg,sizeof(msg),"input init pad=%d touch=%d area=%d,%d..%d,%d",padrc,touchrc,touch_min_x,touch_min_y,touch_max_x,touch_max_y); WetBootLog(msg);
}

/*
===============
IN_Shutdown
===============
*/
void IN_Shutdown(void) { sceTouchSetSamplingState(SCE_TOUCH_PORT_FRONT,SCE_TOUCH_SAMPLING_STATE_STOP); }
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
    WetBootLog("ORIGINAL: build O022");
    char cmd[]="+set com_hunkMegs 64 +set com_zoneMegs 24 +set com_soundMegs 8 +set r_cache 1 +set r_cacheShaders 1 +set r_cacheModels 0 +set r_mode 3 +set r_smp 0 +set r_fullscreen 1 +set r_picmip 1 +set r_texturebits 32 +set r_ext_compressed_textures 0 +set r_clampToEdge 1 +set vm_cgame 0 +set vm_game 0 +set vm_ui 0";
    Com_Init(cmd);NET_Init();
    if(!Cvar_VariableIntegerValue("vita_controls_initialized")){
        Key_SetBinding(K_MOUSE1,"+attack");
        Key_SetBinding(K_AUX2,"+movedown");
        Key_SetBinding(K_AUX3,"+reload");
        Key_SetBinding(K_AUX4,"+activate");
        Key_SetBinding(K_AUX5,"+moveup");
        Key_SetBinding(K_AUX6,"+attack");
        Key_SetBinding(K_AUX7,"+moveleft");
        Key_SetBinding(K_AUX8,"+moveright");
        Key_SetBinding(K_AUX9,"+forward");
        Key_SetBinding(K_AUX10,"+back");
        Key_SetBinding(K_UPARROW,"weapnext");
        Key_SetBinding(K_DOWNARROW,"weapprev");
        Key_SetBinding(K_LEFTARROW,"+leanleft");
        Key_SetBinding(K_RIGHTARROW,"+leanright");
        Key_SetBinding(K_ENTER,"+scores");
        Cvar_Get("vita_controls_initialized","1",CVAR_ARCHIVE);
        Cvar_Set("vita_controls_initialized","1");
        WetBootLog("VITA: controller defaults installed");
    }
    extern void WetImportLegacyControls(void);
    WetImportLegacyControls();
    Cvar_Set("cl_punkbuster","0");
    Cvar_Set("sv_punkbuster","0");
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
