/*
===========================================================================
Copyright (C) 1999-2005 Id Software, Inc.

This file is part of Quake III Arena source code.

Quake III Arena source code is free software; you can redistribute it
and/or modify it under the terms of the GNU General Public License as
published by the Free Software Foundation; either version 2 of the License,
or (at your option) any later version.

Quake III Arena source code is distributed in the hope that it will be
useful, but WITHOUT ANY WARRANTY; without even the implied warranty of
MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
GNU General Public License for more details.

You should have received a copy of the GNU General Public License
along with Quake III Arena source code; if not, write to the Free Software
Foundation, Inc., 51 Franklin St, Fifth Floor, Boston, MA  02110-1301  USA
===========================================================================
*/

#include <signal.h>
#include <stdlib.h>
#include <limits.h>
#include <sys/types.h>
#include <stdarg.h>
#include <stdio.h>
#include <sys/stat.h>
#include <string.h>
#include <ctype.h>
#include <errno.h>

#include <vitasdk.h>
#include <psp2/kernel/sysmem.h>
#include <psp2/kernel/cpu.h>
#include <vitaGL.h>

#include "sys_local.h"
#include "sys_loadlib.h"

#include "../qcommon/q_shared.h"
#include "../qcommon/qcommon.h"

unsigned int _newlib_heap_size_user = 160u * 1024u * 1024u;

static char binaryPath[ MAX_OSPATH ] = { 0 };
static char installPath[ MAX_OSPATH ] = { 0 };

/*
=================
Sys_SetBinaryPath
=================
*/
void Sys_SetBinaryPath(const char *path)
{
	Q_strncpyz(binaryPath, path, sizeof(binaryPath));
}

/*
=================
Sys_BinaryPath
=================
*/
char *Sys_BinaryPath(void)
{
	return binaryPath;
}

/*
=================
Sys_SetDefaultInstallPath
=================
*/
void Sys_SetDefaultInstallPath(const char *path)
{
	Q_strncpyz(installPath, path, sizeof(installPath));
}

/*
=================
Sys_DefaultInstallPath
=================
*/
char *Sys_DefaultInstallPath(void)
{
	if (*installPath)
		return installPath;
	else
		return Sys_Cwd();
}

/*
=================
Sys_DefaultAppPath
=================
*/
char *Sys_DefaultAppPath(void)
{
	return Sys_BinaryPath();
}

/*
=================
Sys_In_Restart_f

Restart the input subsystem
=================
*/
void Sys_In_Restart_f( void )
{
	IN_Restart( );
}

/*
=================
Sys_ConsoleInput

Handle new console input
=================
*/
char *Sys_ConsoleInput(void)
{
	return CON_Input( );
}

/*
==================
Sys_GetClipboardData
==================
*/
char *Sys_GetClipboardData(void)
{
#ifdef DEDICATED
	return NULL;
#else
	char *data = NULL;
	char *cliptext;

	/*if ( ( cliptext = SDL_GetClipboardText() ) != NULL ) {
		if ( cliptext[0] != '\0' ) {
			size_t bufsize = strlen( cliptext ) + 1;

			data = Z_Malloc( bufsize );
			Q_strncpyz( data, cliptext, bufsize );

			// find first listed char and set to '\0'
			strtok( data, "\n\r\b" );
		}
		SDL_free( cliptext );
	}*/
	return data;
#endif
}

#ifdef DEDICATED
#	define PID_FILENAME "iowolfsp_server.pid"
#else
#	define PID_FILENAME "iowolfsp.pid"
#endif

/*
=================
Sys_RemovePIDFile
=================
*/
void Sys_RemovePIDFile(const char *gamedir) {}

/*
=================
Sys_InitPIDFile
=================
*/
void Sys_InitPIDFile(const char *gamedir) {}

/*
=================
Sys_Exit

Single exit point (regular exit or in case of error)
=================
*/
static __attribute__ ((noreturn)) void Sys_Exit( int exitCode )
{
	CON_Shutdown( );

	NET_Shutdown( );

	Sys_PlatformExit( );

	exit( exitCode );
}

/*
=================
Sys_Quit
=================
*/
void Sys_Quit( void )
{
	Sys_Exit( 0 );
}

/*
=================
Sys_Init
=================
*/
void Sys_Init(void)
{
	Cmd_AddCommand( "in_restart", Sys_In_Restart_f );
	Cvar_Set( "arch", OS_STRING " " ARCH_STRING );
	Cvar_Set( "username", Sys_GetCurrentUser( ) );
}

/*
=================
Sys_AnsiColorPrint

Transform Q3 colour codes to ANSI escape sequences
=================
*/
void Sys_AnsiColorPrint( const char *msg )
{
}

/*
=================
Sys_Print
=================
*/
void VitaLogWrite(const char *path, const char *msg)
{
    SceUID fd = sceIoOpen(path, SCE_O_WRONLY | SCE_O_CREAT | SCE_O_APPEND, 0666);
    if (fd >= 0) {
        sceIoWrite(fd, msg, strlen(msg));
        sceIoClose(fd);
    }
}
void VitaBootLog(const char *stage);
void Sys_Print( const char *msg )
{
	VitaLogWrite("ux0:/data/ETLegacy/engine-b024.log", msg);
	CON_Print( msg );
}

/*
=================
Sys_Error
=================
*/
void Sys_Error( const char *error, ... )
{
	va_list argptr;
	char    string[1024];

	va_start (argptr,error);
	Q_vsnprintf (string, sizeof(string), error, argptr);
	va_end (argptr);

	VitaBootLog(string);
	Sys_ErrorDialog( string );

	Sys_Exit( 3 );
}

/*
============
Sys_FileTime

returns -1 if not present
============
*/
int Sys_FileTime( char *path )
{
	struct stat buf;

	if (stat (path,&buf) == -1)
		return -1;

	return buf.st_mtime;
}

/*
=================
Sys_UnloadDll
=================
*/
#ifdef VITA_BUILTIN_VM
static int vita_vm_handles[1];
extern void vita_ui_dllEntry(intptr_t (*)(intptr_t, ...));
extern intptr_t vita_ui_vmMain(intptr_t, ...);
#endif

void Sys_UnloadDll( void *dllHandle )
{
#ifdef VITA_BUILTIN_VM
	for (int i = 0; i < 1; i++) if (dllHandle == &vita_vm_handles[i]) return;
#endif
	if( !dllHandle )
	{
		Com_Printf("Sys_UnloadDll(NULL)\n");
		return;
	}

	Sys_UnloadLibrary(dllHandle);
}

/*
=================
Sys_LoadDll

First try to load library name from system library path,
from executable path, then fs_basepath.
=================
*/

void *Sys_LoadDll(const char *name, qboolean useSystemLib) {
    void *dllhandle = NULL;
	
	char full_lib[128];
	sprintf(full_lib, "%s.mp.arm.suprx", name);
	
	if(!Sys_DllExtension(full_lib))
	{
		Com_Printf("Refusing to attempt to load library \"%s\": Extension not allowed.\n", full_lib);
		return NULL;
	}
	
	if(useSystemLib)
	{
		Com_Printf("Trying to load \"%s\"...\n", full_lib);
		dllhandle = Sys_LoadLibrary(full_lib);
	}

	if(!dllhandle)
	{
		const char *topDir;
		char libPath[MAX_OSPATH];
		int len;

		topDir = Sys_BinaryPath();

		if(!*topDir)
			topDir = ".";

		len = Com_sprintf(libPath, sizeof(libPath), "%s%c%s", topDir, PATH_SEP, full_lib);
		if(len < sizeof(libPath))
		{
			Com_Printf("Trying to load \"%s\" from \"%s\"...\n", full_lib, topDir);
			dllhandle = Sys_LoadLibrary(libPath);
		}
		else
		{
			Com_Printf("Skipping trying to load \"%s\" from \"%s\", file name is too long.\n", full_lib, topDir);
		}

		if(!dllhandle)
		{
			const char *basePath = Cvar_VariableString("fs_basepath");
			
			if(!basePath || !*basePath)
				basePath = ".";
			
			if(FS_FilenameCompare(topDir, basePath))
			{
				len = Com_sprintf(libPath, sizeof(libPath), "%s%c%s", basePath, PATH_SEP, full_lib);
				if(len < sizeof(libPath))
				{
					Com_Printf("Trying to load \"%s\" from \"%s\"...\n", full_lib, basePath);
					dllhandle = Sys_LoadLibrary(libPath);
				}
				else
				{
					Com_Printf("Skipping trying to load \"%s\" from \"%s\", file name is too long.\n", full_lib, basePath);
				}
			}
			
			if(!dllhandle)
				Com_Printf("Loading \"%s\" failed\n", full_lib);
		}
	}
	
	return dllhandle;
}

/*
=================
Sys_LoadGameDll

Used to load a development dll instead of a virtual machine
=================
*/
void *Sys_LoadGameDll(const char *name, qboolean extract,
	intptr_t (QDECL **entryPoint)(intptr_t, ...),
	intptr_t (*systemcalls)(intptr_t, ...))
{
	void *libHandle;
	void (*dllEntry)(intptr_t (*syscallptr)(intptr_t, ...));
#ifdef VITA_BUILTIN_VM
    if (!strcmp(name, "ui")) {
        VitaBootLog("builtin UI dllEntry");
        *entryPoint = vita_ui_vmMain; vita_ui_dllEntry(systemcalls); return &vita_vm_handles[0];
    }
#endif

	char full_lib[128];
	sprintf(full_lib, "%s.mp.arm.suprx", name);

	if(!Sys_DllExtension(full_lib))
	{
		Com_Printf("Refusing to attempt to load library \"%s\": Extension not allowed.\n", full_lib);
		return NULL;
	}

	Com_DPrintf( "Loading DLL file: %s\n", full_lib);
	VitaBootLog(full_lib);
	libHandle = Sys_LoadLibrary(full_lib);
	VitaBootLog(libHandle ? "native library loaded" : "native library load failed");

	if(!libHandle)
	{
		Com_Printf("Sys_LoadGameDll(%s) failed:\n\"%s\"\n", full_lib, Sys_LibraryError());
		return NULL;
	}

	dllEntry = Sys_LoadFunction( libHandle, "dllEntry" );
	*entryPoint = Sys_LoadFunction( libHandle, "vmMain" );

	if ( !*entryPoint || !dllEntry )
	{
		Com_Printf ( "Sys_LoadGameDll(%s) failed to find vmMain function:\n\"%s\" !\n", full_lib, Sys_LibraryError( ) );
		Sys_UnloadLibrary(libHandle);

		return NULL;
	}

	Com_DPrintf ( "Sys_LoadGameDll(%s) found vmMain function at %p\n", full_lib, *entryPoint );
	VitaBootLog("before dllEntry");
	dllEntry( systemcalls );
	VitaBootLog("after dllEntry");

	return libHandle;
}

/*
=================
Sys_ParseArgs
=================
*/
void Sys_ParseArgs( int argc, char **argv )
{
	if( argc == 2 )
	{
		if( !strcmp( argv[1], "--version" ) ||
				!strcmp( argv[1], "-v" ) )
		{
#ifdef DEDICATED
			fprintf( stdout, Q3_VERSION " dedicated server \n" );
#else
			fprintf( stdout, Q3_VERSION " client \n" );
#endif
			Sys_Exit( 0 );
		}
	}
}

/*
=================
Sys_SigHandler
=================
*/
void Sys_SigHandler( int signal )
{
	static qboolean signalcaught = qfalse;

	if( signalcaught )
	{
		fprintf( stderr, "DOUBLE SIGNAL FAULT: Received signal %d, exiting...\n",
			signal );
	}
	else
	{
		signalcaught = qtrue;
#ifndef DEDICATED
		CL_Shutdown();
#endif
		SV_Shutdown(va("Received signal %d", signal) );
	}

	if( signal == SIGTERM || signal == SIGINT )
		Sys_Exit( 1 );
	else
		Sys_Exit( 2 );
}

void Sys_SnapVector(float *v)
{
	v[0] = rint(v[0]);
	v[1] = rint(v[1]);
	v[2] = rint(v[2]);
}

/**
 * @brief Writes pid to profile or to the homepath root if running a server
 * @return qtrue  if pid file successfully created
 *         otherwise qfalse if it wasn't possible to create a new pid file
 */
qboolean Sys_WritePIDFile(void)
{
	fileHandle_t f;

	// First, check if the pid file is already there
	if (FS_FileExists(com_pidfile->string))
	{
		// TODO: check if we are hijacking live pid file
		/*
		FS_FOpenFileRead(com_pidfile->string, &f, qtrue);
		if(Sys_PIDIsRunning(pid))
		{
		    Com_Printf("WARNING: another instance of ET:L is using this path!\n");
		    return qfalse;
		}
		*/
		if (FS_Delete(com_pidfile->string) == 0) // stale pid from previous run
		{
			Com_Printf("WARNING: unable to delete old PID file!\n");
		}
	}

	f = FS_FOpenFileWrite(com_pidfile->string);
	if (f <= 0)
	{
		Com_Printf("WARNING: can't write PID file!\n");
		return qfalse;
	}
	else
	{
		Com_Printf("Creating PID file '%s'\n", com_pidfile->string);
	}

	FS_Printf(f, "%d", com_pid->integer);

	FS_FCloseFile(f);

	// track profile changes
	Com_TrackProfile(com_pidfile->string);

	return qtrue;
}

/*
=================
main
=================
*/
void VitaBootLog(const char *stage)
{
    char msg[1200];
    snprintf(msg, sizeof(msg), "B024: %s\n", stage);
    VitaLogWrite("ux0:/data/ETLegacy/boot-b024.log", msg);
}

/* Same independent memory-pool query used by CelestiaVita. The figures
 * are free system pools, not the remaining space inside the newlib heap. */
void VitaMemoryLog(const char *stage)
{
    SceKernelFreeMemorySizeInfo mem = {0};
    char msg[224];
    mem.size = sizeof(mem);
    int rc = sceKernelGetFreeMemorySize(&mem);
    if (rc >= 0) {
        snprintf(msg, sizeof(msg), "memory [%s] heap_config=%u MiB free_user=%u KiB free_cdram=%u KiB free_phycont=%u KiB",
            stage, _newlib_heap_size_user / (1024u*1024u),
            (unsigned)mem.size_user / 1024u, (unsigned)mem.size_cdram / 1024u,
            (unsigned)mem.size_phycont / 1024u);
    } else {
        snprintf(msg, sizeof(msg), "memory [%s] query failed rc=0x%08X", stage, (unsigned)rc);
    }
    VitaBootLog(msg);
}

int wolfet_main(SceSize argc, void *argv)
{
	int   i;
	char  commandLine[ MAX_STRING_CHARS ] = "+set fs_game legacyvita";

	Sys_PlatformInit( );

	// Set the initial time base
	Sys_Milliseconds( );

	sceIoMkdir("ux0:data/ETLegacy", 0777);
	Sys_SetBinaryPath( "ux0:data/ETLegacy" );
	Sys_SetDefaultInstallPath( "ux0:data/ETLegacy" );

	VitaBootLog("engine thread entered");
	CON_Init( );
	VitaBootLog("console initialized");
	VitaMemoryLog("before Com_Init");
	Com_Init( commandLine );
	VitaBootLog("engine initialized");
	VitaMemoryLog("after Com_Init");
	NET_Init( );
	VitaBootLog("network initialized");

    /* Opt-in laboratory fixture: same binary and normal engine commands.
     * No test file is packaged or installed on the user's console. */
    SceUID lab = sceIoOpen("ux0:data/ETLegacy/vita3k-match.test", SCE_O_RDONLY, 0);
    if (lab >= 0) {
        char mode[16] = {0};
        sceIoRead(lab, mode, sizeof(mode) - 1);
        sceIoClose(lab);
        sceIoRemove("ux0:data/ETLegacy/vita3k-match.test");
        if (!strcmp(mode, "radar-local")) {
            VitaBootLog("LAB: local radar non-pure match requested");
            Cbuf_AddText("set fs_game " DEFAULT_MODGAME "\nset sv_pure 0\nset g_gametype 2\nset g_warmup 0\nset g_doWarmup 0\nset g_teamForceBalance 0\nset sv_maxclients 4\nset activeAction \"team b 1 0 0\"\nmap radar\n");
        } else {
        VitaBootLog("LAB: local battery match requested");
        /* Non-pure isolated local fixture only: the remote server policy is unchanged. */
        Cbuf_AddText("set fs_game " DEFAULT_MODGAME "\nset sv_pure 0\nset g_gametype 2\nset g_warmup 0\nset g_doWarmup 0\nset g_teamForceBalance 0\nset sv_maxclients 4\nset activeAction \"team b 1 0 0\"\nmap battery\n");
        }
    }
	VitaBootLog("entering frame loop");
	unsigned int frames = 0;
	unsigned int frameTotal = 0, frameMax = 0, frameOver33 = 0;
	int previousFrame = Sys_Milliseconds();
	while( 1 )
	{
		// Prevent screen power-off
		sceKernelPowerTick(0);
		
		Com_Frame( );
		int now = Sys_Milliseconds();
		unsigned int elapsed = (unsigned int)(now - previousFrame);
		previousFrame = now;
		frameTotal += elapsed;
		if (elapsed > frameMax) frameMax = elapsed;
		if (elapsed > 33) ++frameOver33;
		if (++frames == 1) { VitaBootLog("first frame returned"); VitaMemoryLog("first frame"); }
        if (frames % 1800 == 0) VitaMemoryLog("steady state");
        if (frames % 300 == 0) {
            char msg[240];
            snprintf(msg,sizeof(msg),"frame heartbeat frames=%u ms=%d",frames,now);
            VitaBootLog(msg);
            SceKernelThreadInfo info;
            memset(&info, 0, sizeof(info));
            info.size = sizeof(info);
            if (sceKernelGetThreadInfo(sceKernelGetThreadId(), &info) >= 0)
                snprintf(msg,sizeof(msg),"workload window avg_ms=%.2f max_ms=%u over33=%u engine_last_cpu=%d affinity=0x%x migrations=%d",
                    frameTotal/300.0, frameMax, frameOver33, info.lastExecutedCpuId, info.currentCpuAffinityMask, info.changeCpuCount);
            else
                snprintf(msg,sizeof(msg),"workload window avg_ms=%.2f max_ms=%u over33=%u",frameTotal/300.0,frameMax,frameOver33);
            VitaBootLog(msg);
            frameTotal = frameMax = frameOver33 = 0;
        }
	}

	return 0;
}

extern void IN_Init();

int main(int argc, char **argv) {
	sceIoMkdir("ux0:data/ETLegacy", 0777);
    extern void VitaCleanupStartup(void);
    VitaCleanupStartup();
    VitaLogWrite("ux0:/data/ETLegacy/engine-b024.log", "B024: new session\n");
	VitaBootLog("application started (UI-only static VM, 160 MiB heap, extended memory requested)");
    extern void VitaCleanupReport(void);
    VitaCleanupReport();
    VitaMemoryLog("startup");
    {
        const char *files[] = {"app0:/legacyvita/pak3_vita.pk3"};
        for (unsigned int n = 0; n < sizeof(files)/sizeof(files[0]); n++) {
            SceIoStat st;
            char msg[256];
            int rc = sceIoGetstat(files[n], &st);
            snprintf(msg, sizeof(msg), "preflight %s rc=0x%08X size=%llu", files[n], (unsigned int)rc, rc >= 0 ? (unsigned long long)st.st_size : 0ULL);
            VitaBootLog(msg);
        }
    }
	
	// Diagnostic build: leave system clock policy unchanged.
	VitaBootLog("system clock policy preserved");
	
	// Checking for libshacccg.suprx existence
	SceIoStat st1, st2;
	if (!(sceIoGetstat("ur0:/data/libshacccg.suprx", &st1) >= 0 || sceIoGetstat("ur0:/data/external/libshacccg.suprx", &st2) >= 0)) {
		vglInit(0);
		SceMsgDialogUserMessageParam msg_param;
		sceClibMemset(&msg_param, 0, sizeof(SceMsgDialogUserMessageParam));
		msg_param.buttonType = SCE_MSG_DIALOG_BUTTON_TYPE_OK;
		msg_param.msg = (const SceChar8*)"Error: Runtime shader compiler (libshacccg.suprx) is not installed.";
		SceMsgDialogParam param;
		sceMsgDialogParamInit(&param);
		param.mode = SCE_MSG_DIALOG_MODE_USER_MSG;
		param.userMsgParam = &msg_param;
		sceMsgDialogInit(&param);
		while (sceMsgDialogGetStatus() != SCE_COMMON_DIALOG_STATUS_FINISHED) {
			vglSwapBuffers(1);
		}
		sceKernelExitProcess(0);
	}
	
	VitaBootLog("shader compiler present");
	// Starting input
	IN_Init();
	VitaBootLog("input initialized");
	
	// We need a bigger stack to run Wolf:ET, so we create a new thread with a proper stack size
	/* Engine and render calls stay on one owner thread. Allow scheduler
	 * migration across two user CPUs; audio probes the optional fourth CPU. */
	SceUID main_thread = sceKernelCreateThread("Wolf:ET", wolfet_main, 0x40, 0x200000,
	                                         0, SCE_KERNEL_CPU_MASK_USER_0 | SCE_KERNEL_CPU_MASK_USER_1, NULL);
	if (main_thread < 0) {
		VitaBootLog("CPU workload: engine affinity unavailable; using default");
		main_thread = sceKernelCreateThread("Wolf:ET", wolfet_main, 0x40, 0x200000, 0, 0, NULL);
	} else VitaBootLog("CPU workload: engine eligible for user CPUs 0 and 1");
	if (main_thread >= 0){
		int rc = sceKernelStartThread(main_thread, 0, NULL);
		if (rc < 0) { VitaBootLog("engine thread start failed"); sceKernelDeleteThread(main_thread); return 1; }
		sceKernelWaitThreadEnd(main_thread, NULL, NULL);
	}
	return 0;
	
}
