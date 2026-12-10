#!/usr/bin/env python3
"""Patch a disposable copy of the pinned original GPL source."""
from pathlib import Path
import shutil
root=Path(__file__).resolve().parents[1]
src=root/"out"/"source"
if src.exists(): shutil.rmtree(src)
shutil.copytree(root/"upstream"/"src",src)
# Several GPL source files include ../../etmain/ui/menudef.h.
shutil.copytree(root/"upstream"/"etmain",src.parent/"etmain",dirs_exist_ok=True)
def change(name,old,new):
    p=src/name
    s=p.read_bytes()
    a=old.encode(); b=new.encode()
    if s.count(a)!=1: raise RuntimeError(f"Unexpected source anchor: {name}: {old}")
    p.write_bytes(s.replace(a,b))
# Original desktop package names remain for compile inventory only.
# Native pure-server integration is not yet implemented.
change("qcommon/qcommon.h", "#elif defined( __linux__ )\n\n// qagame.mp.i386.so", "#elif defined( __linux__ ) || defined(__PSP2__)\n\n// qagame.mp.i386.so")
change("qcommon/common.c", "#ifdef __linux__\n#include <netinet/in.h>", "#ifdef __PSP2__\n#include <psp2/net/net.h>\n#include <psp2/kernel/processmgr.h>\n#elif defined(__linux__)\n#include <netinet/in.h>")
change("qcommon/common.c", "#elif __linux__\n\tpid = getpid();", "#elif defined(__PSP2__)\n\tpid = sceKernelGetProcessId();\n#elif __linux__\n\tpid = getpid();")
change("qcommon/dl_main_curl.c", "#ifdef __MACOS__\n#include <curl/curl.h>", "#if defined(__PSP2__) || defined(__MACOS__)\n#include <curl/curl.h>")

# Native ARM VM calls must not use x86 stack-layout assumptions.
# Convert all variadic words explicitly and zero-pad the call frame.
shutil.copyfile(root/"vita"/"vita_vm_abi.h",src/"game"/"vita_vm_abi.h")
change("qcommon/qcommon.h", "int QDECL VM_Call( vm_t *vm, int callNum, ... );", """int QDECL VM_Call( vm_t *vm, int callNum, ... );
#ifdef __PSP2__
#include "../game/vita_vm_abi.h"
int VM_CallVita(vm_t *vm, int args[16]);
#define VM_Call(vm, ...) VM_CallVita((vm), WET_ARGS(__VA_ARGS__))
#endif""")
change("qcommon/vm.c", "#if ( ( defined __linux__ ) && ( defined __powerpc__ ) ) //|| (defined MACOS_X)", "#if defined(__PSP2__) || ( ( defined __linux__ ) && ( defined __powerpc__ ) )")
change("qcommon/vm.c", "int QDECL VM_Call( vm_t *vm, int callnum, ... ) {", """#ifdef __PSP2__
#undef VM_Call
int VM_CallVita(vm_t *vm, int args[16]) {
    vm_t *oldVM;
    int r;
    if (!vm) { Com_Error(ERR_FATAL, "VM_CallVita with NULL vm"); return 0; }
    oldVM = currentVM;
    currentVM = lastVM = vm;
    if (vm->entryPoint) r = WetInvoke(vm->entryPoint, args);
    else if (vm->compiled) { Com_Error(ERR_FATAL, "ARM compiled QVM unavailable"); r = 0; }
    else r = VM_CallInterpreted(vm, args);
    if (oldVM) currentVM = oldVM;
    return r;
}
#else
int QDECL VM_Call( vm_t *vm, int callnum, ... ) {""")
change("qcommon/vm.c", "//=================================================================\n\nstatic int QDECL VM_ProfileSort", "#endif\n\n//=================================================================\n\nstatic int QDECL VM_ProfileSort")
for file in ("cgame/cg_syscalls.c","game/g_syscalls.c","ui/ui_syscalls.c"):
    change(file, "#pragma GCC visibility pop\n#endif", """#pragma GCC visibility pop
#endif
#ifdef __PSP2__
#include "../game/vita_vm_abi.h"
#define syscall(...) WetInvoke(syscall, WET_ARGS(__VA_ARGS__))
#endif""")

# Original client instrumentation: prove that CG_INIT returned and actual player
# snapshots progressed while the normal renderer completed active draw calls.
change("client/cl_cgame.c", '#include "client.h"', '''#include "client.h"
#ifdef __PSP2__
#include "../game/bg_public.h"
extern void WetBootLog(const char *msg);
static int wetStart, wetLastSnapshot, wetSnapshots, wetFrames;
static qboolean wetActive;
#endif''')
change("client/cl_cgame.c", "VM_Call( cgvm, CG_INIT, clc.serverMessageSequence, clc.lastExecutedServerCommand, clc.clientNum, clc.demoplaying );", """VM_Call( cgvm, CG_INIT, clc.serverMessageSequence, clc.lastExecutedServerCommand, clc.clientNum, clc.demoplaying );
#ifdef __PSP2__
    wetActive = qfalse;
    wetStart = wetLastSnapshot = wetSnapshots = wetFrames = 0;
    WetBootLog("ORIGINAL: CG_INIT returned");
#endif""")
change("client/cl_cgame.c", "VM_Call( cgvm, CG_DRAW_ACTIVE_FRAME, cl.serverTime, stereo, clc.demoplaying );", """VM_Call( cgvm, CG_DRAW_ACTIVE_FRAME, cl.serverTime, stereo, clc.demoplaying );
#ifdef __PSP2__
    if (cls.state == CA_ACTIVE && !clc.demoplaying && cl.snap.valid &&
        cl.snap.ps.pm_type == PM_NORMAL && cl.snap.ps.stats[STAT_HEALTH] > 0) {
        int now = Sys_Milliseconds();
        if (!wetActive || cl.snap.serverTime < wetLastSnapshot) {
            wetActive = qtrue;
            wetStart = now;
            wetLastSnapshot = cl.snap.serverTime;
            wetFrames = wetSnapshots = 0;
        }
        ++wetFrames;
        if (cl.snap.serverTime > wetLastSnapshot) {
            wetLastSnapshot = cl.snap.serverTime;
            ++wetSnapshots;
        }
        if (now - wetStart >= 10000 && wetSnapshots >= 20 && wetFrames >= 20) {
            WetBootLog("ORIGINAL: active player and advancing snapshots for 10 seconds");
            wetStart = now;
            wetFrames = wetSnapshots = 0;
        }
    } else {
        wetActive = qfalse;
    }
#endif""")
