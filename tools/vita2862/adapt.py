#!/usr/bin/env python3
"""Keep the 2.86.2 sources authoritative; import narrowly scoped Vita changes."""
import hashlib, pathlib, re, subprocess, sys, datetime
old, port, report = sys.argv[1:]
report = pathlib.Path(report)
def git(*args, **kwargs):
    return subprocess.run(["git", *args], text=True, capture_output=True, **kwargs)
def edit(path, f):
    p=pathlib.Path(path)
    p.write_text(f(p.read_text()))
def replace(s,a,b):
    if a not in s:
        raise RuntimeError("missing upstream anchor: "+a)
    return s.replace(a,b,1)
# Explicit, small platform definitions, without replacing modern headers.
edit("src/qcommon/q_platform.h",lambda s:replace(s,"//catch missing defines in above blocks",'''
#ifdef __PSP2__
#define OS_STRING "vita"
#ifndef ARCH_STRING
#define ARCH_STRING "arm"
#endif
#define ID_INLINE inline
#define PATH_SEP '/'
#define DLL_EXT ".suprx"
#define Q3_LITTLE_ENDIAN
#endif

//catch missing defines in above blocks'''))
edit("src/qcommon/q_shared.h",lambda s:replace(s,'#include "version.h"','#include "version.h"\n#ifdef __PSP2__\n#define CPUSTRING "vita-arm"\n#ifndef QDECL\n#define QDECL\n#endif\n#endif'))
# Restrict imported hunks to explicit Vita conditions/identifiers. No 2.76
# gameplay, animation, weapon, HUD or network-protocol replacement.
paths=["src/qcommon/common.c","src/qcommon/files.c","src/qcommon/vm.c","src/qcommon/qcommon.h","src/client/cl_main.c","src/client/cl_parse.c","src/client/cl_cgame.c","src/client/cl_ui.c","src/client/cl_scrn.c","src/client/snd_mem.c","src/client/snd_dma.c","src/client/snd_local.h","src/rendererGLES/tr_image.c","src/rendererGLES/tr_init.c","src/rendererGLES/tr_local.h","src/rendererGLES/tr_backend.c","src/rendererGLES/tr_bsp.c","src/rendererGLES/tr_main.c","src/rendererGLES/tr_mesh.c","src/rendererGLES/tr_shade.c","src/rendererGLES/tr_shader.c","src/rendererGLES/tr_shadows.c","src/rendererGLES/tr_sky.c","src/rendererGLES/tr_surface.c","src/renderercommon/qgl.h","src/renderercommon/tr_common.c","src/renderercommon/tr_font.c","src/renderercommon/tr_public.h","src/ui/ui_main.c","src/ui/ui_loadpanel.c","src/ui/ui_local.h"]
applied=[]; rejected=[]; skipped=[]
for path in paths:
    if not pathlib.Path(path).exists(): continue
    diff=git("diff","--no-renames","--no-ext-diff",old,port,"--",path,check=True).stdout
    chunks=re.split(r"(?m)(?=^@@ )",diff)
    if len(chunks)<2: continue
    header=chunks[0]
    for h in chunks[1:]:
        added="\n".join(l[1:] for l in h.splitlines() if l.startswith("+"))
        if not re.search(r"__PSP2__|VITA_BUILTIN_VM|Vita[A-Z]|vita[A-Z]|sceKernel|vgl[A-Z]|SCE_KERNEL_",added):
            skipped.append(path+" "+h.splitlines()[0]); continue
        # Do not import older version/userinfo identities, downgrade network
        # fields, or rewrite remote pure verification.
        if re.search(r"etl_bUUID|ETLEGACY_VERSION_ID|FS_ReferencedPakPureChecksums|SV_VerifyPaks|Info_SetValueForKey\(info,|MSG_ReadDelta|MSG_WriteDelta",added):
            rejected.append((path,h,"requires explicit protocol/purity review")); continue
        patch=header+h
        result=git("apply","--check","--recount","-",input=patch)
        if result.returncode:
            rejected.append((path,h,result.stderr)); continue
        result=git("apply","--recount","-",input=patch)
        if result.returncode: rejected.append((path,h,result.stderr))
        else: applied.append(path+" "+h.splitlines()[0])
(report/"applied-hunks.txt").write_text("\n".join(applied))
(report/"skipped-nonplatform-hunks.txt").write_text("\n".join(skipped))
(report/"rejected-hunks.patch").write_text("\n".join("### "+p+"\n"+why+"\n"+h for p,h,why in rejected))
# Preserve upstream's version.c and use a unique, truthful downstream build ID.
# Do not reuse any official binary's identifier, or disable server validation.
# A generated header is produced at compile time, not committed.
# Upstream CMake uses canonical shared sources, not duplicated 2.76 copies.
# Compile shared files into separate objects per VM to preserve preprocessor ABI.
for kind in ["cgame","game","ui"]:
    path=pathlib.Path("src")/kind/"Makefile"
    s=path.read_text()
    s=s.replace("$(foreach dir,$(SOURCES), $(wildcard $(dir)/*.c)) $(SOURCE_EXTRA)",
                "$(foreach dir,$(SOURCES), $(wildcard $(dir)/*.c)) $(SOURCE_EXTRA)")
    shared=["../qcommon/q_math.c","../qcommon/q_shared.c","../qcommon/version.c"]
    if kind in ("cgame","ui"): shared+=["../qcommon/q_unicode.c"]
    if kind=="cgame": shared+=["$(wildcard ../game/bg_*.c)"]
    if kind=="ui": shared+=["../game/bg_classes.c","../game/bg_misc.c","$(wildcard lib/*.c)"]
    if kind in ("cgame","game"): shared+=["../qcommon/json/json.c"]
    s=s.replace("SOURCE_EXTRA := ../psp2/psp2_dll_hacks.c","SOURCE_EXTRA := ../psp2/psp2_dll_hacks.c\nSHARED_SRC := "+" ".join(shared))
    s=s.replace("$(CPPFILES:.cpp=.o)","$(CPPFILES:.cpp=.o) $(addprefix .vita-shared/,$(notdir $(SHARED_SRC:.c=.o)))")
    s=s.replace("$(INCLUDE) -D__PSP2__", "$(INCLUDE) -I../../include -I../qcommon/json -DMODLIB=1 -D__PSP2__")
    s=re.sub(r'-DPRODUCT_VERSION=\S+\s*', "", s)
    if kind=="ui": s=s.replace("-DUI -DUSE_CODEC_VORBIS","-DUI -DUIDLL=1 -DUSE_CODEC_VORBIS")
    if kind in ("game","cgame"): s=s.replace("LIBS = -lc -lm","LIBS = -lc -lm -lcjson")
    s+="\n# Shared upstream translation units compiled in this VM's own object directory.\nvpath %.c ../qcommon ../qcommon/json ../game lib\n.vita-shared/%.o: %.c\n\t@mkdir -p .vita-shared\n\t$(CC) $(CFLAGS) -c $< -o $@\n"
    path.write_text(s)
s=pathlib.Path("Makefile").read_text()
s=s.replace("CPPSOURCES := code/splines","CPPSOURCES :=")
s=s.replace("SOURCES  := src/rendererGLES src/qcommon src/botlib src/client src/server src/psp2 src/sys src/renderercommon","SOURCES  := src/rendererGLES src/qcommon src/botlib src/client src/server src/psp2 src/renderercommon src/qcommon/json")
s=s.replace("$(filter-out src/psp2/psp2_dll_hacks.c,","$(filter-out src/psp2/psp2_dll_hacks.c src/qcommon/dl_main_android.c src/qcommon/dl_main_stubs.c src/qcommon/auth.c src/qcommon/i18n.c $(wildcard src/qcommon/i18n_*.c) src/renderercommon/tr_common_vulkan.c,")
s=s.replace("$(INCLUDE) -D__PSP2__", "$(INCLUDE) -Iinclude -Isrc/sys -Isrc/qcommon/json -D__PSP2__")
s=s.replace("-DPRODUCT_VERSION=\\\"1.36_GIT_ba68b99c-2018-01-23\\\" ", "")
s=s.replace("LIBS = -lvitaGL","LIBS = -lcjson -lvitaGL")
pathlib.Path("Makefile").write_text(s)

# Second pass: explicit adaptations for the actual ARM compiler diagnostics.
# Keep the modern shared headers and wire protocol, adapt the console boundary.
def change(path, old, new):
    edit(path, lambda s: replace(s,old,new))
def source_from_port(path):
    subprocess.run(["git","checkout",port,"--",path],check=True)

# The version generator is a standalone source file (no nested escaping).
# Restore exact platform-only zip/GL glue from the already working port.
for path in ["src/renderercommon/qgl.h","src/qcommon/unzip.c","src/qcommon/unzip.h","src/qcommon/ioapi.c","src/qcommon/ioapi.h","src/sys/sys_loadlib.h"]:
    source_from_port(path)
change("src/rendererGLES/tr_local.h",'#include "GLES/gl.h"\n\n#include "GLES/glext.h"','#ifdef __PSP2__\n#include "../renderercommon/qgl.h"\n#else\n#include "GLES/gl.h"\n#include "GLES/glext.h"\n#endif')
# SDL platform includes must not be pulled into the native Vita platform.
change("src/sdl/sdl_defs.h","#include <SDL2/SDL.h>","#ifndef __PSP2__\n#include <SDL2/SDL.h>")
change("src/sdl/sdl_defs.h","#endif // #ifndef INCLUDE_SDLDEF_H","#endif /* !__PSP2__ */\n#endif // #ifndef INCLUDE_SDLDEF_H")
# Reconcile partial UI hunks with modern function declarations.
edit("src/ui/ui_main.c", lambda s: s.replace('#include "ui_local.h"','#include "ui_local.h"\n#ifdef __PSP2__\nextern void VitaBootLog(const char *);\nstatic qboolean UI_VitaLegacyServer(const char *info) {\n const char *mod = Info_ValueForKey(info, "game");\n return !Q_stricmp(mod,"legacy") || !Q_stricmp(mod,"legacyvita");\n}\n#endif',1) if "static qboolean UI_VitaLegacyServer(" not in s else s.replace('#include "ui_local.h"','#include "ui_local.h"\nextern void VitaBootLog(const char *);',1))
edit("src/client/cl_ui.c",lambda s:s.replace('#include "client.h"','#include "client.h"\n#ifdef __PSP2__\nextern void VitaBootLog(const char *);\n#endif',1))
# Use canonical 2.86.2 i18n implementation per VM and engine; EDV is a
# conditional upstream translation unit, not mandatory to multiplayer.
for kind in ["ui","cgame","game"]:
    path="src/"+kind+"/Makefile"
    def module(s):
        if kind in ("ui","cgame"):
            s=s.replace("SHARED_SRC := ","SHARED_SRC := ../qcommon/i18n.c ",1)
        if kind=="cgame":
            s=s.replace("SHARED_SRC := ","SHARED_SRC := ../ui/ui_shared.c ../ui/ui_parse.c ../ui/ui_script.c ../ui/ui_menu.c ../ui/ui_menuitem.c ",1)
            s=s.replace("-DCGAME ","-DCGAME -DFEATURE_EDV ",1)
            s=s.replace("vpath %.c ../qcommon ../qcommon/json ../game lib","vpath %.c ../qcommon ../qcommon/json ../game ../ui lib")
        if kind=="game":
            s=s.replace("SHARED_SRC := ","SHARED_SRC := ../../vendor/sha-1/sha1.c ",1)
            s=s.replace("vpath %.c ../qcommon ../qcommon/json ../game lib","vpath %.c ../qcommon ../qcommon/json ../game ../../vendor/sha-1 lib")
        return s
    edit(path,module)
# The native libc import macro must not expand the modern entity free callback.
for path in pathlib.Path("src/game").glob("*.[ch]"):
    s=path.read_text()
    t=re.sub(r'(?<=->)free\b','freeCallback',s)
    t=re.sub(r'(?<=\.)free\b','freeCallback',t)
    t=re.sub(r'\(\*free\)(?=\(gentity_t)', '(*freeCallback)',t)
    if t!=s: path.write_text(t)
# Use the actual modern pointer-based network ABI. Local values below retain
# the proven socket implementation, not the old engine wire protocol.
p="src/psp2/net_psp2.c"
change(p,"qboolean NET_CompareBaseAdr (netadr_t a, netadr_t b)","qboolean NET_CompareBaseAdr (const netadr_t *ap, const netadr_t *bp)")
change(p,"return NET_CompareBaseAdrMask(a, b, -1);","return NET_CompareBaseAdrMask(*ap, *bp, -1);")
change(p,"NET_AdrToString (netadr_t a)\n{","NET_AdrToString (const netadr_t *ap)\n{\n netadr_t a = *ap;")
change(p,"NET_CompareAdr (netadr_t a, netadr_t b)\n{","NET_CompareAdr (const netadr_t *ap, const netadr_t *bp)\n{\n netadr_t a=*ap, b=*bp;")
change(p,"NET_CompareBaseAdr(a, b)","NET_CompareBaseAdr(ap, bp)")
change(p,"NET_IsLocalAddress( netadr_t adr ) {\n\treturn adr.type","NET_IsLocalAddress( const netadr_t *adr ) {\n\treturn adr->type")
change(p,"NET_AdrToString (*net_from)","NET_AdrToString (net_from)")
change(p,"Sys_SendPacket( int length, const void *data, netadr_t to ) {","Sys_SendPacket( int length, const void *data, const netadr_t *addrTo ) {\n netadr_t to=*addrTo;")
change(p,"Sys_IsLANAddress( netadr_t adr ) {","Sys_IsLANAddress( const netadr_t *address ) {\n netadr_t adr=*address;")
change(p,"CL_PacketEvent(from, &netmsg);","CL_PacketEvent(&from, &netmsg);")
change(p,"void NET_Sleep(int msec)","void NET_Sleep(int64_t usec)")
change(p,"if(msec < 0)\n\t\tmsec = 0;","if(usec < 0)\n\t\tusec = 0;")
change(p,"timeout.tv_sec = msec/1000;\n\ttimeout.tv_usec = (msec%1000)*1000;","timeout.tv_sec = usec/1000000;\n\ttimeout.tv_usec = usec%1000000;")
edit(p,lambda s:s+'''
const char *NET_AdrToStringNoPort(const netadr_t *a)
{
 static char buf[NET_ADDRSTRMAXLEN];
 if (a->type != NA_IP) return NET_AdrToString(a);
 Com_sprintf(buf,sizeof(buf),"%u.%u.%u.%u",a->ip[0],a->ip[1],a->ip[2],a->ip[3]);
 return buf;
}
''')
# Keep the existing platform exit lifecycle, using the new declaration.
change("src/sys/sys_local.h","#ifdef _WIN32\nNORETURN_MSVC void Sys_PlatformExit(int code) _attribute((noreturn));","#ifdef __PSP2__\nvoid Sys_PlatformExit(int code);\n#elif defined(_WIN32)\nNORETURN_MSVC void Sys_PlatformExit(int code) _attribute((noreturn));")
change("src/psp2/sys_psp2.c","Sys_PlatformExit( void )","Sys_PlatformExit(int code)")
change("src/psp2/sys_main.c","Sys_PlatformExit( );","Sys_PlatformExit(exitCode);")
change("src/psp2/sys_psp2.c","Sys_RandomBytes(byte *string, int len)","Sys_RandomBytes(void *string, int len)")
edit("src/psp2/sys_main.c",lambda s:re.sub(r'intptr_t \(QDECL \*\*entryPoint\)\(intptr_t, \.\.\.\)',"VM_EntryPoint_t *entryPoint",s).replace("*entryPoint = vita_ui_vmMain;", "*entryPoint = (VM_EntryPoint_t)vita_ui_vmMain;"))
# The engine must not build the Unix socket backend alongside the Vita one.
edit("Makefile",lambda s:s.replace("src/qcommon/dl_main_android.c","src/qcommon/net_ip.c src/qcommon/dl_main_android.c",1).replace("src/qcommon/i18n.c $(wildcard src/qcommon/i18n_*.c) ","").replace("-DFEATURE_RENDERER_GLES","-DBUNDLED_MINIZIP -DFEATURE_RENDERER_GLES",1))


# Finish all declarations and link dependencies reported by the ARM build.
# Close partial platform hunks at the actual modern allocator boundaries.
for p, marker in [("src/qcommon/common.c","\tmainzone = calloc(s_zoneTotal, 1);"),("src/qcommon/common.c","\ts_hunkData = calloc(s_hunkTotal + 31, 1);")]:
    def close_budget(s):
        i=s.index(marker)
        if not s[:i].rstrip().endswith("#endif"):
            s=s[:i]+"#endif /* __PSP2__ budget */\n"+s[i:]
        return s
    edit(p,close_budget)
# The UI asset exception is restricted to the existing read-only whitelist;
# server-owned gameplay files still follow the official pure search paths.
edit("src/qcommon/files.c",lambda s:s if "static searchpath_t vita_ui_assets;" in s else replace(s,"static searchpath_t *fs_searchpaths;","static searchpath_t *fs_searchpaths;\n#ifdef __PSP2__\nstatic searchpath_t vita_ui_assets;\nstatic pack_t *FS_LoadZipFile(const char *zipfile,const char *basename);\nstatic void FS_FreePak(pack_t *thepak);\nextern qboolean VM_VitaUIActive(void);\n#endif"))
# Preserve the current-VM scoped UI asset check, including nested calls and
# longjmp reset, rather than treating every filesystem request as UI.
p="src/qcommon/vm.c"
def vm_scope(s):
    if "qboolean VM_VitaUIActive(void)" not in s:
        s=replace(s,"vm_t *currentVM = NULL;","vm_t *currentVM = NULL;\n#ifdef __PSP2__\nstatic qboolean vita_ui_active;\nqboolean VM_VitaUIActive(void) { return vita_ui_active; }\nvoid VM_VitaUIReset(void) { vita_ui_active=qfalse; }\n#endif")
    if "vita_ui_active = !Q_stricmp(vm->name" not in s:
        s=replace(s,"intptr_t QDECL VM_CallFunc(vm_t *vm, int callNum, ...)\n{","intptr_t QDECL VM_CallFunc(vm_t *vm, int callNum, ...)\n{\n#ifdef __PSP2__\n qboolean oldUI=vita_ui_active;\n#endif")
        s=replace(s,"lastVM    = vm;","lastVM    = vm;\n#ifdef __PSP2__\n vita_ui_active=!Q_stricmp(vm->name,\"ui\");\n#endif")
        i=s.index("intptr_t QDECL VM_CallFunc(")
        j=s.index("\treturn r;",i)
        s=s[:j]+"#ifdef __PSP2__\n vita_ui_active=oldUI;\n#endif\n"+s[j:]
    return s
edit(p,vm_scope)
# Reuse the existing download watchdog, not a rewritten wire protocol.
def old_file(path):
    return git("show",port+":"+path,check=True).stdout
p="src/client/cl_main.c"
def download_watch(s):
    if "static void VitaDownloadWatch(void)" in s: return s
    oldsrc=old_file(p)
    i=oldsrc.index("#ifdef __PSP2__\nstatic int vitaDlLastTime")
    j=oldsrc.index("void CL_Frame(int msec)",i)
    return replace(s,"void CL_Frame(int msec)",oldsrc[i:j]+"void CL_Frame(int msec)")
edit(p,download_watch)
# Match the modern renderer callback ABI; retain existing hardware setup.
change("src/psp2/psp2_glimp.c","GLimp_Init(glconfig_t *glConfig, windowContext_t *context)","GLimp_Init(glconfig_t *glConfig, const char *glConfigString)")
change("src/psp2/sys_main.c",'fprintf( stdout, Q3_VERSION " client \\n" );','fprintf(stdout, "%s client\\n", Q3_VERSION);')
# VitaGL lacks the GLES automatic mipmap parameter. Upload the base level
# then ask VitaGL to generate the actual mip chain.
edit("src/rendererGLES/tr_image.c",lambda s:s.replace("\tglTexParameteri(GL_TEXTURE_2D, GL_GENERATE_MIPMAP, (mipmap) ? GL_TRUE : GL_FALSE);","#ifndef __PSP2__\n\tglTexParameteri(GL_TEXTURE_2D, GL_GENERATE_MIPMAP, (mipmap) ? GL_TRUE : GL_FALSE);\n#endif").replace("\t*pUploadWidth  = scaled_width;","#ifdef __PSP2__\n if (mipmap) glGenerateMipmap(GL_TEXTURE_2D);\n#endif\n\t*pUploadWidth  = scaled_width;"))
edit("src/rendererGLES/tr_main.c",lambda s:s.replace("\tglHint(GL_FOG_HINT, curfog->hint);","#ifndef __PSP2__\n\tglHint(GL_FOG_HINT, curfog->hint);\n#endif"))
# The modern filesystem and server use the upstream SHA1 implementation.
edit("Makefile",lambda s:s.replace("$(CFILES:.c=.o)","$(CFILES:.c=.o) vendor/sha-1/sha1.o",1))


# Resolve final link failures from the 2026-12-11 build.
# C11 external-inline semantics do not emit a definition for this local helper.
change("src/cgame/cg_hud_editor.c","void ID_INLINE CG_HudEditorAdjustWidthSpread(","static ID_INLINE void CG_HudEditorAdjustWidthSpread(")
change("src/psp2/psp2_glimp.c","cvar_t *r_ext_multisample;","extern cvar_t *r_ext_multisample;")
# Common time origin, native 64-bit microsecond precision; milliseconds retain
# the legacy API's 32-bit return value.
p="src/psp2/sys_psp2.c"
def modern_clock(s):
    i=s.index("int Sys_Milliseconds(void) {")
    j=s.index("\n}",i)+2
    return s[:i]+'''int64_t Sys_Microseconds(void)
{
    static uint64_t base;
    uint64_t now=sceKernelGetProcessTimeWide();
    if (!base) base=now;
    return (int64_t)(now-base);
}
int Sys_Milliseconds(void)
{
    curtime=(int)(Sys_Microseconds()/1000);
    return curtime;
}'''+s[j:]
edit(p,modern_clock)
# No shell subprocess facility exists in this native console backend.
# Return unsupported to the caller rather than pretend an encoder ran.
change("src/qcommon/files.c",'#ifdef _WIN32\n\tfd->handleFiles.file.o = _popen(cmd, "wb");','#ifdef __PSP2__\n\tfd->handleFiles.file.o = NULL;\n#elif defined(_WIN32)\n\tfd->handleFiles.file.o = _popen(cmd, "wb");')
# Optional desktop-only window flash and splash hooks: explicitly unsupported.
# The normal Vita renderer and loading UI remain active.
edit("src/psp2/psp2_glimp.c",lambda s:s+'''
void GLimp_FlashWindow(int state)
{
    (void)state;
}
qboolean GLimp_SplashImage(qboolean (*load)(const char *,byte *,unsigned int,unsigned int,unsigned int,uint8_t))
{
    (void)load;
    return qfalse;
}
''')
# Application-local clipboard: ownership of returned data matches IN_GetClipboardData.
change("src/psp2/psp2_input.c","char *IN_GetClipboardData(void)\n{\n\treturn NULL;\n}",'''static char vitaClipboard[4096];
void IN_SetClipboardData(const char *text)
{
    Q_strncpyz(vitaClipboard,text ? text : "",sizeof(vitaClipboard));
}
char *IN_GetClipboardData(void)
{
    char *copy;
    size_t n;
    if (!vitaClipboard[0]) return NULL;
    n=strlen(vitaClipboard)+1;
    copy=Z_Malloc(n);
    memcpy(copy,vitaClipboard,n);
    return copy;
}''')
# Actual upstream crash-log circular buffer, populated by the Vita console.
edit("Makefile",lambda s:s.replace("vendor/sha-1/sha1.o","vendor/sha-1/sha1.o src/sys/con_log.o",1))
change("src/psp2/con_psp2.c","void CON_Print(const char *msg) {","void CON_Print(const char *msg) {\n    CON_LogWrite(msg);")


# Package the matching modern resources, and mount them only in the local
# default mod search path. The built-in UI's private whitelist remains
# available during pure remote sessions; gameplay purity is not overridden.
edit("src/psp2/sys_main.c",lambda s:s.replace("+set fs_game legacyvita","+set fs_game legacy").replace("B026","B027").replace("b026","b027"))
def mount_mod(s):
    s=s.replace("app0:/legacyvita/pak3_vita.pk3","app0:/legacy/pak3_vita.pk3")
    anchor="FS_AddGameDirectory(fs_basepath->string, subPath, qtrue);"
    return replace(s,anchor,anchor+'''
#ifdef __PSP2__
    if (!fs_numServerPaks && !Q_stricmp(subPath, DEFAULT_MODGAME))
        FS_AddGameDirectory("app0:", subPath, qtrue);
#endif''')
edit("src/qcommon/files.c",mount_mod)
# The public browser stays Legacy-only on the new base.
def filter_legacy(s):
    anchor="trap_LAN_GetServerInfo(ui_netSource.integer, i, info, MAX_STRING_CHARS);"
    return replace(s,anchor,anchor+'''
#ifdef __PSP2__
    if (ping <= 0 || !UI_VitaLegacyServer(info)) {
        UI_RemoveServerFromDisplayList(i);
        if (ping > 0) trap_LAN_MarkServerVisible(ui_netSource.integer,i,qfalse);
        continue;
    }
    trap_Cvar_Set("ui_browserModFilter","1");
#endif''')
edit("src/ui/ui_main.c",filter_legacy)
edit("etmain/ui/playonline.menu",lambda s:re.sub(r'cvarFloatList \{ "All" 0 "Legacy" 1 [^}]+\}', 'cvarFloatList { "Legacy" 1 }',s,count=1))


# B028: fix the hardware-confirmed network and menu input regressions.
p="src/psp2/net_psp2.c"
def vita_network(s):
    s=replace(s,"static SOCKET\tip_socket = INVALID_SOCKET;","static SOCKET\tip_socket = INVALID_SOCKET;\nstatic int vitaEpoll = -1;\nstatic int vitaLastNetError;\nstatic int vitaLastNetLog;")
    i=s.index("static qboolean Sys_StringToSockaddr(")
    j=s.index("\nqboolean NET_IsLocalAddressString",i)
    s=s[:i]+'''static qboolean Sys_StringToSockaddr(const char *s, struct sockaddr *sadr, int sadr_len, sa_family_t family)
{
    struct sockaddr_in *addr=(struct sockaddr_in *)sadr;
    SceNetInAddr resolved;
    int rid, rc;
    if (sadr_len < sizeof(*addr) || !s || !*s || (family != AF_INET && family != AF_UNSPEC)) return qfalse;
    memset(sadr,0,sadr_len);
    addr->sin_family=AF_INET;
    if (sceNetInetPton(SCE_NET_AF_INET,s,&resolved)==1) {
        addr->sin_addr.s_addr=resolved.s_addr;
        return qtrue;
    }
    rid=sceNetResolverCreate("ETLegacyDNS",NULL,0);
    if (rid<0) {
        Com_Printf("Vita DNS create failed: 0x%08x\\n",(unsigned)rid);
        return qfalse;
    }
    rc=sceNetResolverStartNtoa(rid,s,&resolved,2000000,1,0);
    sceNetResolverDestroy(rid);
    if (rc<0) {
        Com_Printf("Vita DNS %s failed: 0x%08x\\n",s,(unsigned)rc);
        return qfalse;
    }
    addr->sin_addr.s_addr=resolved.s_addr;
    Com_DPrintf("Vita DNS resolved %s\\n",s);
    return qtrue;
}
'''+s[j:]
    # Use explicit native socket addresses instead of assuming newlib
    # descriptors and sockaddr layouts are interchangeable with SceNet.
    s=replace(s,"if(ip_socket != INVALID_SOCKET && FD_ISSET(ip_socket, fdr))","if(ip_socket != INVALID_SOCKET)")
    s=replace(s,"ret = recvfrom( ip_socket, (void *)net_message->data, net_message->maxsize, 0, (struct sockaddr *) &from, &fromlen );",'''SceNetSockaddrIn nativeFrom={0};
        unsigned int nativeLen=sizeof(nativeFrom);
        ret=sceNetRecvfrom(ip_socket,net_message->data,net_message->maxsize,SCE_NET_MSG_DONTWAIT,(SceNetSockaddr *)&nativeFrom,&nativeLen);
        if (ret>=0) {
            struct sockaddr_in *ipv4=(struct sockaddr_in *)&from;
            ipv4->sin_family=AF_INET;
            ipv4->sin_port=nativeFrom.sin_port;
            ipv4->sin_addr.s_addr=nativeFrom.sin_addr.s_addr;
            fromlen=sizeof(*ipv4);
        }''')
    s=replace(s,'''if (ret == SOCKET_ERROR)
\t\t{
\t\t\terr = socketError;

\t\t\tif( err != EAGAIN && err != ECONNRESET )
\t\t\t\tCom_Printf( "NET_GetPacket: %s\\n", NET_ErrorString() );
\t\t}''','''if (ret < 0)
        {
            if (ret != (int)SCE_NET_ERROR_EAGAIN && ret != (int)SCE_NET_ERROR_EINTR &&
                (ret != vitaLastNetError || Sys_Milliseconds()-vitaLastNetLog>=5000)) {
                Com_Printf("Vita UDP receive error 0x%08x\\n",(unsigned)ret);
                vitaLastNetError=ret; vitaLastNetLog=Sys_Milliseconds();
            }
        }''')
    # Existing SOCKS encapsulation can still be used, but the actual UDP
    # send goes through the native socket API for both normal and relay traffic.
    helper='''static int VitaSendUDP(int sock,const void *data,int len,int flags,const struct sockaddr *sa,unsigned int addrlen)
{
    const struct sockaddr_in *ipv4=(const struct sockaddr_in *)sa;
    SceNetSockaddrIn dest={0};
    if (addrlen<sizeof(*ipv4) || ipv4->sin_family!=AF_INET) return -1;
    dest.sin_len=sizeof(dest); dest.sin_family=SCE_NET_AF_INET;
    dest.sin_port=ipv4->sin_port; dest.sin_addr.s_addr=ipv4->sin_addr.s_addr;
    return sceNetSendto(sock,data,len,flags,(const SceNetSockaddr *)&dest,sizeof(dest));
}
'''
    s=replace(s,"static char socksBuf[4096];","static char socksBuf[4096];\n"+helper)
    s=s.replace("sendto( ip_socket,","VitaSendUDP( ip_socket,")
    s=replace(s,"memcpy( &socksBuf[10], data, length );","if (length < 0 || length > sizeof(socksBuf)-10) return;\n\t\tmemcpy( &socksBuf[10], data, length );")
    i=s.index("if( ret == SOCKET_ERROR ) {",s.index("void Sys_SendPacket("))
    j=s.index("\n}\n",i)
    s=s[:i]+'''if (ret < 0 && ret != (int)SCE_NET_ERROR_EAGAIN &&
        (ret!=vitaLastNetError || Sys_Milliseconds()-vitaLastNetLog>=5000)) {
        Com_Printf("Vita UDP send error 0x%08x\\n",(unsigned)ret);
        vitaLastNetError=ret; vitaLastNetLog=Sys_Milliseconds();
    }'''+s[j:]
    i=s.index("SOCKET NET_IPSocket(")
    j=s.index("\n}\n",i)+2
    s=s[:i]+'''SOCKET NET_IPSocket(char *net_interface,int port,int *err)
{
    SceNetSockaddrIn addr={0};
    struct sockaddr_in resolved={0};
    int one=1, fd, rc;
    SceNetEpollEvent event={0};
    *err=0;
    if (net_interface && *net_interface &&
        !Sys_StringToSockaddr(net_interface,(struct sockaddr *)&resolved,sizeof(resolved),AF_INET)) return INVALID_SOCKET;
    addr.sin_len=sizeof(addr); addr.sin_family=SCE_NET_AF_INET;
    addr.sin_addr.s_addr=resolved.sin_addr.s_addr;
    addr.sin_port=port==PORT_ANY ? 0 : sceNetHtons(port);
    fd=sceNetSocket("ETLegacyUDP",SCE_NET_AF_INET,SCE_NET_SOCK_DGRAM,0);
    if (fd<0) { *err=fd; return INVALID_SOCKET; }
    rc=sceNetSetsockopt(fd,SCE_NET_SOL_SOCKET,SCE_NET_SO_NBIO,&one,sizeof(one));
    if (rc<0) goto fail;
    sceNetSetsockopt(fd,SCE_NET_SOL_SOCKET,SCE_NET_SO_BROADCAST,&one,sizeof(one));
    rc=sceNetBind(fd,(const SceNetSockaddr *)&addr,sizeof(addr));
    if (rc<0) goto fail;
    vitaEpoll=sceNetEpollCreate("ETLegacyPoll",0);
    if (vitaEpoll>=0) {
        event.events=SCE_NET_EPOLLIN;
        rc=sceNetEpollControl(vitaEpoll,SCE_NET_EPOLL_CTL_ADD,fd,&event);
        if (rc<0) { sceNetEpollDestroy(vitaEpoll); vitaEpoll=-1; }
    }
    Com_Printf("Vita UDP native fd=%d port=%d epoll=%d\\n",fd,port,vitaEpoll);
    return fd;
fail:
    *err=rc;
    Com_Printf("Vita UDP socket setup failed 0x%08x\\n",(unsigned)rc);
    sceNetSocketClose(fd);
    return INVALID_SOCKET;
}'''+s[j:]
    s=replace(s,"closesocket( ip_socket );","if (vitaEpoll>=0) { sceNetEpollDestroy(vitaEpoll); vitaEpoll=-1; }\n\t\t\tsceNetSocketClose(ip_socket);")
    # Limit each packet drain so input cannot starve on a busy socket.
    i=s.index("void NET_Event(fd_set *fdr)")
    j=s.index("void NET_Sleep(int64_t usec)",i)
    s=s[:i]+s[i:j].replace("while(1)","for (int packets=0; packets<64; ++packets)",1)+s[j:]
    i=s.index("void NET_Sleep(int64_t usec)")
    j=s.index("\n}\n",i)+2
    s=s[:i]+'''void NET_Sleep(int64_t usec)
{
    SceNetEpollEvent event={0};
    int rc;
    int delay=(int)(usec<=0 ? 0 : usec>100000 ? 100000 : usec);
    if (ip_socket==INVALID_SOCKET) {
        if (delay) sceKernelDelayThread(delay);
        return;
    }
    if (vitaEpoll>=0) {
        rc=sceNetEpollWait(vitaEpoll,&event,1,delay);
        if (rc>0) { NET_Event(NULL); return; }
        if (rc==0) return;
        if (rc!=(int)SCE_NET_ERROR_EINTR) {
            Com_Printf("Vita epoll failed 0x%08x; using nonblocking UDP polling\\n",(unsigned)rc);
            sceNetEpollDestroy(vitaEpoll); vitaEpoll=-1;
        } else return;
    }
    NET_Event(NULL);
    if (delay) sceKernelDelayThread(delay>1000 ? 1000 : delay);
}'''+s[j:]
    return s
edit(p,vita_network)
# 2.86.2 initializes NET_Init inside Com_Init. Do not initialize it twice.
edit("src/psp2/sys_main.c",lambda s:s.replace("\tNET_Init( );\n","").replace("app0:/legacyvita/pak3_vita.pk3","app0:/legacy/pak3_vita.pk3").replace("B027","B028").replace("b027","b028"))
# Keep the native display geometry valid for modern UI mouse scaling.
edit("src/psp2/psp2_glimp.c",lambda s:replace(s,"\tint i;\n\tif (!indices)","\tglConfig->windowWidth=glConfig->vidWidth;\n\tglConfig->windowHeight=glConfig->vidHeight;\n\tint i;\n\tif (!indices)"))
# Touch coordinates are normalized by the platform input code. Preserve the
# reserved absolute event until the UI handles it; do not scale it as a delta.
edit("src/client/cl_input.c",lambda s:replace(s,"void CL_MouseEvent(int dx, int dy, int time)\n{","""void CL_MouseEvent(int dx, int dy, int time)
{
#ifdef __PSP2__
    if ((cls.keyCatchers & KEYCATCH_UI) && dx <= -10000 && dx >= -20000) {
        if (uivm) VM_Call(uivm,UI_MOUSE_EVENT,dx,dy);
        return;
    }
#endif"""))
edit("src/ui/ui_main.c",lambda s:replace(s,"void UI_MouseEvent(int dx, int dy)\n{","""void UI_MouseEvent(int dx, int dy)
{
#ifdef __PSP2__
    if (dx <= -10000 && dx >= -20000) {
        uiInfo.uiDC.cursorx=(int)((-10000-dx)*Cui_WideX(SCREEN_WIDTH)/10000.0f);
        uiInfo.uiDC.cursory=(int)(Com_Clamp(0,10000,dy)*SCREEN_HEIGHT/10000.0f);
        if (Menu_Count()>0) Display_MouseMove(NULL,uiInfo.uiDC.cursorx,uiInfo.uiDC.cursory);
        return;
    }
#endif"""))
# Select retains Enter for keyboard-focused controls. Cross clicks the
# actual cursor target; Circle closes/back; right stick moves the cursor.
edit("src/psp2/psp2_input.c",lambda s:s.replace("cross_key = menu_mode ? K_ENTER : K_MOUSE1;","cross_key = K_MOUSE1;"))
# Initialize the modern ARM variadic syscall trampoline like the proven Vita
# port, not the original x86 stack-layout shortcut.
edit("src/qcommon/vm.c",lambda s:s.replace("#if defined(__loongarch64) || defined(__x86_64__)","#if defined(__PSP2__) || defined(__loongarch64) || defined(__x86_64__)",1))
# Menu preprocessing cannot expand the C version constant automatically.
# Keep valid modern menu definitions without introducing an unknown keyword.
for name in ["main.menu","ingame_main.menu"]:
    edit("etmain/ui/"+name,lambda s:s.replace('"^y"ETLEGACY_VERSION','"^y2.86.2-vita"').replace('"^1"ETLEGACY_VERSION','"^12.86.2-vita"'))
# Native scalable font support for the bundled modern TTF resources.
edit("Makefile",lambda s:s.replace("-DBUNDLED_MINIZIP","-DFEATURE_FREETYPE -I$(VITASDK)/arm-vita-eabi/include/freetype2 -DBUNDLED_MINIZIP",1).replace("LIBS = -lcjson","LIBS = -lfreetype -lbz2 -lcjson",1))


# B029: Gold Rush reached class registration but the hardware core dump
# shows a data abort with R0=0, R1 pointing to pixel-like data and R2=0x2ffc0.
# The current vitaGL mipmap fallback can copy to an unchecked allocation.
# This is a conservative experiment, not a symbol-confirmed root cause.
def texture_budget(s):
    s=replace(s,"#include \"tr_local.h\"","#include \"tr_local.h\"\n#ifdef __PSP2__\n#include <vitaGL.h>\nextern void VitaBootLog(const char *stage);\nstatic const char *vitaUploadName;\nstatic size_t VitaTexturePool(void) {\n    size_t best=vglMemFree(VGL_MEM_VRAM), n=vglMemFree(VGL_MEM_RAM);\n    if(n>best) best=n;\n    n=vglMemFree(VGL_MEM_PHYCONT); if(n>best) best=n;\n    return best;\n}\n#endif")
    # Suppress the full mip chain allocation and use linear minification.
    # Keep the independent allowPicmip policy intact.
    s=s.replace("if (mipmap) glGenerateMipmap(GL_TEXTURE_2D);","/* B029: native full-chain allocation disabled pending crash validation. */")
    s=replace(s,"image->mipmap      = mipmap;","image->mipmap      = mipmap;\n#ifdef __PSP2__\n\timage->mipmap = qfalse;\n#endif")
    s=replace(s,"\tscaledBuffer = ri.Hunk_AllocateTempMemory(sizeof(unsigned) * scaled_width * scaled_height);",'''
#ifdef __PSP2__
    /* Account for aligned rows and the largest available native pool.
     * Only ordinary picmip-eligible art is downscaled further. HUD, fonts
     * and lightmaps retain their intended resolution. Pool totals are not
     * a contiguous allocation guarantee, so report the remaining risk. */
    size_t pool = VitaTexturePool();
    size_t need = (size_t)((scaled_width+7)&~7) * scaled_height * 4;
    if (picmip && !lightMap) {
        while (need + 512*1024 > pool && (scaled_width>32 || scaled_height>32)) {
            scaled_width=MAX(1,scaled_width>>1);
            scaled_height=MAX(1,scaled_height>>1);
            need=(size_t)((scaled_width+7)&~7)*scaled_height*4;
        }
    }
    if (pool < 4*1024*1024 || need+512*1024>pool) {
        char log[256];
        Com_sprintf(log,sizeof(log),"texture budget: %s %dx%d need<=%u largest pool=%u",
            vitaUploadName?vitaUploadName:"unknown",scaled_width,scaled_height,(unsigned)need,(unsigned)pool);
        VitaBootLog(log);
    }
    if (need > pool) {
        if (resampledBuffer) ri.Hunk_FreeTempMemory(resampledBuffer);
        Ren_Drop("Vita texture memory exhausted: %s (%dx%d, pool %u)",vitaUploadName?vitaUploadName:"unknown",scaled_width,scaled_height,(unsigned)pool);
        return;
    }
#endif
    scaledBuffer = ri.Hunk_AllocateTempMemory(sizeof(unsigned) * scaled_width * scaled_height);''')
    # The classic Vita port already used a single base texture. Preserve
    # original UI/atlas precision; use 16-bit for picmip-eligible game art
    # when the user has not selected a specific texture format.
    s=s.replace("else if (r_textureBits->integer == 16)","else if (r_textureBits->integer == 16\n#ifdef __PSP2__\n                     || (r_textureBits->integer == 0 && picmip && !lightMap)\n#endif\n                     )")
    s=replace(s,"\tUpload32((unsigned *)pic, image->width, image->height,","#ifdef __PSP2__\n\tvitaUploadName=name;\n#endif\n\tUpload32((unsigned *)pic, image->width, image->height,")
    return s
edit("src/rendererGLES/tr_image.c",texture_budget)
# Preserve stable base-level filtering also on a later texturemode change.
edit("src/rendererGLES/tr_image.c",lambda s:s.replace("gl_filter_min = modes[i].minimize;","gl_filter_min = modes[i].minimize;\n#ifdef __PSP2__\n\tgl_filter_min=GL_LINEAR;\n#endif"))
# Keep version-specific log files and all B028 network/input fixes.
edit("src/psp2/sys_main.c",lambda s:s.replace("B028","B029").replace("b028","b029"))
edit("src/cgame/cg_main.c",lambda s:replace(s,'\tCG_RegisterPlayerClasses();','\tCG_RegisterPlayerClasses();\n\tCG_Printf("Vita: class registration returned\\n");'))


# B030 laboratory: restore the native text-edit bridge lost when UI was split
# into ui_menu/ui_script/ui_menuitem in upstream 2.86.2.
edit("src/ui/ui_main.c",lambda s:replace(s,"void UI_KeyEvent(int key, qboolean down)\n{",'''#if defined(__PSP2__) && defined(VITA_BUILTIN_VM)
extern int VitaIMEOpen(const char *,const char *,int,int);
int UI_VitaOpenField(itemDef_t *field)
{
    char initial[MAX_STRING_CHARS];
    editFieldDef_t *edit;
    if (!field || !field->cvar || !TEXTFIELD(field->type)) return 0;
    edit=(editFieldDef_t *)field->typeData;
    trap_Cvar_VariableStringBuffer(field->cvar,initial,sizeof(initial));
    if (!VitaIMEOpen(field->cvar,initial,edit?edit->maxChars:255,
                     field->type==ITEM_TYPE_NUMERICFIELD)) return 0;
    CLEAR_EDITITEM();
    return 1;
}
#endif
void UI_KeyEvent(int key, qboolean down)
{'''))
edit("src/ui/ui_main.c",lambda s:replace(s,"\t\t\tMenu_HandleKey(menu, key, down);",'''#if defined(__PSP2__) && defined(VITA_BUILTIN_VM)
            if (down && g_editingField && g_editItem &&
                (key==K_ENTER || (key==K_MOUSE1 &&
                 Rect_ContainsPoint(&g_editItem->window.rect,uiInfo.uiDC.cursorx,uiInfo.uiDC.cursory))) &&
                UI_VitaOpenField(g_editItem)) return;
#endif
            Menu_HandleKey(menu,key,down);
#if defined(__PSP2__) && defined(VITA_BUILTIN_VM)
            if (down && (key==K_ENTER || key==K_MOUSE1) && g_editingField && g_editItem)
                UI_VitaOpenField(g_editItem);
#endif'''))
edit("src/ui/ui_script.c",lambda s:replace(s,"\t\t\tg_editItem          = editItem;",'''\t\t\tg_editItem          = editItem;
#if defined(__PSP2__) && defined(VITA_BUILTIN_VM)
            if (editItem->cvar && !Q_stricmp(editItem->cvar,"ui_connectToIPAddress")) {
                extern int UI_VitaOpenField(itemDef_t *);
                UI_VitaOpenField(editItem);
            }
#endif'''))
# Fix the renderer alignment warning on the actual vector member, not just
# the enclosing allocation. Explicitly retain aligned ARM storage.
edit("src/rendererGLES/tr_local.h",lambda s:replace(s,"\tvec4_t xyz[SHADER_MAX_INDEXES];","\tvec4_t xyz[SHADER_MAX_INDEXES] __attribute__((aligned(16)));"))
edit("src/psp2/sys_main.c",lambda s:s.replace("B029","B030").replace("b029","b030"))
edit("src/psp2/vita_cleanup.c",lambda s:s.replace("#define BUILD 26u","#define BUILD 30u").replace("app0:/legacyvita/pak3_vita.pk3","app0:/legacy/pak3_vita.pk3"))

# B030 laboratory repair: all six map cases reached CG_Init, then Z_Malloc
# terminated the process. The old port fixed the main zone at 16 MiB.
# Reserve more zone space within the existing 160 MiB newlib heap, without
# expanding the system heap, changing GPU pools, or touching pure checks.
def vita_zone_budget(s):
    s=replace(s,"\tsmallzone        = calloc(s_smallZoneTotal, 1);",'''#ifdef __PSP2__
    s_smallZoneTotal = 2 * 1024 * 1024;
#endif
\tsmallzone        = calloc(s_smallZoneTotal, 1);''')
    # The import may already have carried the old conditional budget.
    # Override only at the allocation boundary, after that conditional.
    s=replace(s,"\tmainzone = calloc(s_zoneTotal, 1);",'''#ifdef __PSP2__
    s_zoneTotal = 40 * 1024 * 1024;
    Cvar_SetValue("com_zoneMegs", 40);
    Com_Printf("Vita main zone budget: 40 MiB; small zone: 2 MiB\\n");
#endif
\tmainzone = calloc(s_zoneTotal, 1);''')
    # The Vita formatter does not consume %zu correctly. Report the actual
    # padded request, tag and pool usage, including the largest free block,
    # before aborting. Keep normal fatal semantics and desktop formatting.
    s=replace(s,'#ifdef ZONE_DEBUG\n\t\t\tZ_LogHeap();\n\n\t\t\tCom_Error(ERR_FATAL, "Z_Malloc: failed on allocation of %zu', '''#ifdef __PSP2__
            {
                memblock_t *b;
                unsigned largest=0;
                for (b=zone->blocklist.next; b!=&zone->blocklist; b=b->next) {
                    if (!b->tag && b->size>largest) largest=(unsigned)b->size;
                }
                Com_Error(ERR_FATAL, "Z_Malloc: failed request=%u zone=%s tag=%d used=%u total=%u largest_free=%u",
                          (unsigned)size, zoneName, tag, (unsigned)zone->used,
                          (unsigned)zone->size, largest);
            }
#elif defined(ZONE_DEBUG)
\t\t\tZ_LogHeap();

\t\t\tCom_Error(ERR_FATAL, "Z_Malloc: failed on allocation of %zu''')
    return s
edit("src/qcommon/common.c",vita_zone_budget)

# B030 second runtime repair. Bound transient texture buffers to the actual
# request and release decoded image storage after synchronous texture upload.
# This avoids retaining the high-water CPU allocations during class loading.
def vita_image_buffers(s):
    begin=s.index("void *R_GetImageBuffer(int size, bufferMemType_t bufferType, const char *filename)\n{")
    end=s.index("\n}\n",begin)+2
    s=s[:begin]+'''void *R_GetImageBuffer(int size, bufferMemType_t bufferType, const char *filename)
{
    if (size <= 0 || (unsigned)bufferType >= BUFFER_MAX_TYPES) {
        Ren_Drop("R_GetImageBuffer: invalid request %d for %s",size,filename);
        return NULL;
    }
    if (!imageBufferPtr[bufferType] || imageBufferSize[bufferType] < size) {
        if (imageBufferPtr[bufferType]) Com_Dealloc(imageBufferPtr[bufferType]);
        imageBufferPtr[bufferType]=NULL;
        imageBufferSize[bufferType]=0;
        imageBufferPtr[bufferType]=Com_Allocate(size);
        if (!imageBufferPtr[bufferType]) {
            Ren_Drop("R_GetImageBuffer: unable to allocate %d bytes for %s",size,filename);
            return NULL;
        }
        imageBufferSize[bufferType]=size;
    }
    return imageBufferPtr[bufferType];
}'''+s[end:]
    # The upstream resample buffer was sized at 16 bytes per RGBA pixel.
    s=s.replace("sizeof(unsigned) * scaled_width * scaled_height * 4","sizeof(unsigned) * scaled_width * scaled_height")
    anchor="image = R_CreateImage(name, pic, width, height, mipmap, allowPicmip, glWrapClampMode);"
    if not re.search(re.escape(anchor)+r"\s*#ifdef __PSP2__\s*(?://[^\n]*\n\s*)?R_FreeImageBuffer\(\);",s):
        s=replace(s,anchor,anchor+"\n#ifdef __PSP2__\n    R_FreeImageBuffer();\n#endif")
    s=replace(s,'Ren_Drop("Image loader failed\\n");','Ren_Drop("Image loader failed: %s\\n", localName);')
    return s
edit("src/rendererGLES/tr_image.c",vita_image_buffers)
# In a JPEG failure report the filename and original dimensions before the
# library frees its decoder state. Never turn a failed decode into success.
edit("src/renderercommon/tr_image_jpg.c",lambda s:replace(s,"\t\t// There was an error in jpeg decompression. Abort.\n\t\treturn qfalse;","\t\tRen_Warning(\"JPEG decode failed: %s\\n\", data->name);\n\t\treturn qfalse;"))
# MD3 surface offsets in external assets need not be naturally aligned.
# ARM code must not assume word alignment when traversing disk structs.
# Mark the serialized MD3 records packed on Vita only, preserving their
# exact disk sizes. Do not byte-swap counts heuristically or bypass limits.
def vita_md3_layout(s):
    types={"md3Frame_t":56,"md3Tag_t":112,"md3Surface_t":108,"md3Shader_t":68,
           "md3Triangle_t":12,"md3St_t":8,"md3XyzNormal_t":8,"md3Header_t":108}
    for typ,n in types.items():
        pat=r"} "+typ+r";"
        replacement="#ifdef __PSP2__\n} __attribute__((packed)) "+typ+";\n#else\n} "+typ+";\n#endif"
        s=replace(s,"} "+typ+";",replacement)
    return s
edit("src/qcommon/qfiles.h",vita_md3_layout)
edit("Makefile",lambda s:replace(s,"-mfpu=neon -mcpu=cortex-a9","-mfpu=neon -mcpu=cortex-a9 -mno-unaligned-access"))
# Record alignment and the real model filename when a surface count fails;
# protect against integer overflow without weakening existing triangle limits.
def vita_md3_diagnostics(s):
    anchor="if (surf->numTriangles * 3 > SHADER_MAX_INDEXES)"
    i=s.index("static qboolean R_LoadMD3(model_t *mod, int lod, void *buffer, const char *name)\n{")
    j=s.index("\n/**",i)
    part=s[i:j]
    part=replace(part,anchor,"if (surf->numTriangles < 0 || surf->numTriangles > SHADER_MAX_INDEXES / 3)")
    part=replace(part,'Ren_Drop("R_LoadMD3: %s has more than %i triangles on a surface (%i)",','''#ifdef __PSP2__
            Ren_Warning("MD3 surface %d alignment=%u offset=%u end=%d verts=%d triangles=%d\\n",
                i,(unsigned)((uintptr_t)surf & 3u),
                (unsigned)((byte *)surf-(byte *)mod->model.md3[lod]),
                surf->ofsEnd,surf->numVerts,surf->numTriangles);
#endif
            Ren_Drop("R_LoadMD3: %s has more than %i triangles on a surface (%i)",''')
    return s[:i]+part+s[j:]
edit("src/rendererGLES/tr_model.c",vita_md3_diagnostics)

# B030 third runtime repair: the six map cases now reach class textures,
# but newlib fails on 2-4 MiB allocations despite free system USER memory.
# Give transient decoder buffers independently owned kernel memory blocks.
# Do not enlarge the reserved newlib heap or consume GPU CDRAM.
def vita_decoder_memblocks(s):
    s=replace(s,'#include <vitaGL.h>','#include <vitaGL.h>\n#include <psp2/kernel/sysmem.h>')
    anchor="void *R_GetImageBuffer(int size, bufferMemType_t bufferType, const char *filename)\n{"
    s=replace(s,anchor,'''static SceUID vitaImageBlocks[BUFFER_MAX_TYPES];
static void VitaFreeImageSlot(int slot)
{
    if (!imageBufferPtr[slot]) return;
    if (vitaImageBlocks[slot] >= 0)
        sceKernelFreeMemBlock(vitaImageBlocks[slot]);
    else
        Com_Dealloc(imageBufferPtr[slot]);
    vitaImageBlocks[slot]=-1;
    imageBufferPtr[slot]=NULL;
    imageBufferSize[slot]=0;
}

void *R_GetImageBuffer(int size, bufferMemType_t bufferType, const char *filename)
{''')
    s=replace(s,'''        if (imageBufferPtr[bufferType]) Com_Dealloc(imageBufferPtr[bufferType]);
        imageBufferPtr[bufferType]=NULL;
        imageBufferSize[bufferType]=0;
        imageBufferPtr[bufferType]=Com_Allocate(size);''','''        VitaFreeImageSlot(bufferType);
        vitaImageBlocks[bufferType]=-1;
        if (size >= 256*1024 && size <= 16*1024*1024) {
            SceKernelFreeMemorySizeInfo info={0};
            unsigned rounded=((unsigned)size+4095u)&~4095u;
            info.size=sizeof(info);
            /* Reserve at least 32 MiB outside the heap for modules and system. */
            if (sceKernelGetFreeMemorySize(&info)>=0 &&
                info.size_user >= rounded+32u*1024u*1024u) {
                SceUID uid=sceKernelAllocMemBlock("ETLImage",SCE_KERNEL_MEMBLOCK_TYPE_USER_RW,rounded,NULL);
                if (uid>=0) {
                    void *base=NULL;
                    if (sceKernelGetMemBlockBase(uid,&base)>=0 && base) {
                        imageBufferPtr[bufferType]=base;
                        vitaImageBlocks[bufferType]=uid;
                    } else sceKernelFreeMemBlock(uid);
                }
            }
        }
        if (!imageBufferPtr[bufferType])
            imageBufferPtr[bufferType]=Com_Allocate(size);''')
    start=s.index("void R_FreeImageBuffer(void)\n{")
    end=s.index("\n}\n",start)+2
    s=s[:start]+'''void R_FreeImageBuffer(void)
{
    int slot;
    for (slot=0;slot<BUFFER_MAX_TYPES;slot++) VitaFreeImageSlot(slot);
}'''+s[end:]
    return s
edit("src/rendererGLES/tr_image.c",vita_decoder_memblocks)
# Decode large character JPEGs directly at half resolution using libjpeg's
# scaled IDCT. A 1024x1024 RGBA image becomes a 512x512 1 MiB buffer.
# UI, fonts, map lightmaps, and smaller character images remain unchanged.
edit("src/renderercommon/tr_image_jpg.c",lambda s:replace(s,"\tcinfo.out_color_space = JCS_RGB;",'''\tcinfo.out_color_space = JCS_RGB;
#ifdef __PSP2__
    if (!Q_stricmpn(data->name,"models/players/",15) &&
        (cinfo.image_width>512 || cinfo.image_height>512)) {
        cinfo.scale_num=1;
        cinfo.scale_denom=2;
    }
#endif'''))
# Limit live texture conversion allocations for picmip-eligible world/character
# art while preserving the existing no-compress and lightmap exceptions.
edit("src/rendererGLES/tr_image.c",lambda s:s.replace("(r_textureBits->integer == 0 && picmip && !lightMap)","(picmip && !lightMap && !noCompress)"))

# B030 fourth runtime repair: intentional disconnect is ERR_DISCONNECT,
# not a crash. Preserve the normal server shutdown, cleanup and longjmp,
# but avoid reinitializing the built-in UI before clearing the old hunk.
# The lab's real disconnect command can now continue to the next map.
def vita_disconnect_cleanup(s):
    anchor="\tif (uivm && cls.state > CA_DISCONNECTED)"
    s=replace(s,anchor,"\tif (uivm && cls.state > CA_DISCONNECTED\n#ifdef __PSP2__\n        && !vitaDisconnectForFlush\n#endif\n        )")
    s=replace(s,"void CL_Disconnect(qboolean showMainMenu)\n{",'''#ifdef __PSP2__
static qboolean vitaDisconnectForFlush;
#endif
void CL_Disconnect(qboolean showMainMenu)
{''')
    return s+'''
#ifdef __PSP2__
void CL_VitaDisconnectAndFlush(void)
{
    /* UI is still valid for the initial disconnect notification. The
     * normal CL_FlushMemory then shuts it down and restarts it once. */
    vitaDisconnectForFlush=qtrue;
    CL_Disconnect(qtrue);
    vitaDisconnectForFlush=qfalse;
    CL_FlushMemory();
}
#endif
'''
edit("src/client/cl_main.c",vita_disconnect_cleanup)
def vita_error_cleanup(s):
    start=s.index("void QDECL Com_Error(")
    end=s.index("\n}\n",start)+2
    part=s[start:end]
    pair="\t\tCL_Disconnect(qtrue);\n\t\tCL_FlushMemory();"
    if part.count(pair)<2: raise RuntimeError("missing error cleanup pairs")
    part=part.replace(pair,'''#ifdef __PSP2__
        { extern void CL_VitaDisconnectAndFlush(void);
          extern void VM_VitaUIReset(void);
          VM_VitaUIReset();
          CL_VitaDisconnectAndFlush();
          VM_VitaUIReset(); }
#else
\t\tCL_Disconnect(qtrue);
\t\tCL_FlushMemory();
#endif''')
    anchor='\t\tCom_Printf("********************\\nERROR: %s\\n********************\\n", com_errorMessage);\n\t\tSV_Shutdown(va("Server crashed: %s", com_errorMessage));'
    part=replace(part,anchor,'''#ifdef __PSP2__
        if (code==ERR_DISCONNECT) {
            Com_Printf("Vita: intentional disconnect: %s\\n",com_errorMessage);
            SV_Shutdown(com_errorMessage);
        } else
#endif
        {
\t\tCom_Printf("********************\\nERROR: %s\\n********************\\n", com_errorMessage);
\t\tSV_Shutdown(va("Server crashed: %s", com_errorMessage));
        }''')
    return s[:start]+part+s[end:]
edit("src/qcommon/common.c",vita_error_cleanup)
# A FreeType memory face retains the source bytes until FT_Done_Face.
# The upstream loader freed those bytes first and leaked the face on
# every registration, particularly hazardous during repeated UI restarts.
def vita_font_lifetime(s):
    start=s.index("if (FT_Set_Char_Size(face,")
    end=s.index("\n#endif",s.index("\treturn qtrue;",s.index("\tri.Free(out);",start)))
    part=s[start:end]
    part=part.replace("\t\tri.FS_FreeFile(faceData);","\t\tFT_Done_Face(face);\n\t\tri.FS_FreeFile(faceData);")
    part=replace(part,"\tri.Free(out);\n\n\tri.FS_FreeFile(faceData);","\tri.Free(out);\n\tFT_Done_Face(face);\n\tri.FS_FreeFile(faceData);")
    return s[:start]+part+s[end:]
edit("src/renderercommon/tr_font.c",vita_font_lifetime)
# Shared font registration must handle actual allocation failure rather
# than memset(NULL). Preserve the caller's failure path.
def vita_font_alloc(s):
    for typ in ("fontInfo_extra_t","fontInfo_t"):
        a="font->fontData = Com_Allocate(sizeof("+typ+"));"
        s=replace(s,a,a+'''
        if (!font->fontData) {
            font->GetGlyph=NULL;
            return qfalse;
        }''')
    return s
edit("src/qcommon/q_unicode.c",vita_font_alloc)
# Keep the server's pure validation unchanged. Record which real native
# modules are present, and the actual rejection, rather than inventing a
# checksum for the built-in UI. Local and remote acceptance are separate.
def vita_pure_diagnostics(s):
    a='\t\tbGood = (FS_FileIsInPAK(Sys_GetDLLName("cgame"), &nChkSum1) == 1);'
    s=replace(s,a,a+'''
#ifdef __PSP2__
        Com_Printf("Vita pure: cgame package present=%d\\n",(int)bGood);
        { int uiChecksum=0;
          Com_Printf("Vita pure: UI package present=%d\\n",
              FS_FileIsInPAK(Sys_GetDLLName("ui"), &uiChecksum)==1); }
#endif''')
    s=replace(s,'\t\t\tSV_DropClient(cl, "Unpure client detected. Invalid .PK3 files referenced!");','''#ifdef __PSP2__
            Com_Printf("Vita pure: server rejected actual package references\\n");
#endif
\t\t\tSV_DropClient(cl, "Unpure client detected. Invalid .PK3 files referenced!");''')
    return s
edit("src/server/sv_client.c",vita_pure_diagnostics)

# Build a genuine independent UI native module for local pure games. Keep
# the established built-in UI for normal menus and non-pure connections.
# The local server requires the actual module in its allowed package.
edit("src/ui/ui_main.c",lambda s:s+'''
#if defined(__PSP2__) && !defined(VITA_BUILTIN_VM)
void VitaBootLog(const char *msg)
{
    trap_Print(msg);
    trap_Print("\\n");
}
#endif
''')
def vita_local_pure_module(s):
    anchor="void *Sys_LoadGameDll(const char *name, qboolean extract,"
    s=replace(s,anchor,'''static qboolean VitaLocalPureModuleMatches(const char *name)
{
    char filename[128], path[192];
    byte packed[4096], installed[4096];
    fileHandle_t f=0;
    SceUID fd;
    long len, left;
    qboolean ok=qtrue;
    Com_sprintf(filename,sizeof(filename),"%s.mp.arm.suprx",name);
    Com_sprintf(path,sizeof(path),"app0:/modules/%s",filename);
    if (FS_FileIsInPAK(filename,NULL)!=1) return qfalse;
    len=FS_FOpenFileRead_Filtered(filename,&f,qtrue,FS_EXCLUDE_DIR);
    if (len<=0 || !f) { if(f) FS_FCloseFile(f); return qfalse; }
    fd=sceIoOpen(path,SCE_O_RDONLY,0);
    if (fd<0) { FS_FCloseFile(f); return qfalse; }
    for (left=len;left>0;) {
        int n=left>(long)sizeof(packed)?sizeof(packed):(int)left;
        if (FS_Read(packed,n,f)!=n || sceIoRead(fd,installed,n)!=n ||
            memcmp(packed,installed,n)) { ok=qfalse; break; }
        left-=n;
    }
    if (ok && sceIoRead(fd,installed,1)!=0) ok=qfalse;
    sceIoClose(fd);
    FS_FCloseFile(f);
    if(ok) Com_Printf("Vita pure: verified installed module bytes: %s\\n",filename);
    return ok;
}

'''+anchor)
    s=replace(s,'\tvoid (*dllEntry)(intptr_t (*syscallptr)(intptr_t, ...));\n#ifdef VITA_BUILTIN_VM', '''\tvoid (*dllEntry)(intptr_t (*syscallptr)(intptr_t, ...));
    qboolean localPure=cl_connectedToPureServer && Cvar_VariableIntegerValue("sv_running");
    if (localPure && (!strcmp(name,"ui") || !strcmp(name,"cgame")) &&
        !VitaLocalPureModuleMatches(name)) {
        Com_Printf("Vita pure: installed module does not match allowed package: %s\\n",name);
        return NULL;
    }
#ifdef VITA_BUILTIN_VM''')
    s=replace(s,'if (!strcmp(name, "ui")) {','if (!strcmp(name, "ui") && !localPure) {')
    return s
edit("src/psp2/sys_main.c",vita_local_pure_module)
# Require positive proof of server validation, not just the initial pure
# connection banner. The branch is reached only after all upstream checks.
edit("src/server/sv_client.c",lambda s:replace(s,"\t\t\tcl->pureAuthentic = 1;","\t\t\tcl->pureAuthentic = 1;\n#ifdef __PSP2__\n            Com_Printf(\"Vita pure: server accepted verified package references\\n\");\n#endif"))

# B030 reconnect repair: SV_Shutdown calls CL_Disconnect(qfalse) itself,
# before CL_VitaDisconnectAndFlush can set its guard. Never restart the
# UI from that nested call during Com_Error. Let the single full flush
# restart it after server, renderer, VM and hunk teardown.
edit("src/client/cl_main.c",lambda s:replace(s,"&& !vitaDisconnectForFlush","&& !vitaDisconnectForFlush && !com_errorEntered"))
# B030 reconnect: exact ELF symbolication (run 48949634215) puts all
# invalid-access PCs inside engine _dtoa_r. VitaSDK's _init_vita_reent
# overwrites shared thread TLS slot 0x89 with a module-local reent; unload
# then invalidates the engine's cached Bignum/stdio state.
# Native ET VM calls are synchronous on the engine thread. Give each
# module its own libc reent and allocator lock without touching shared TLS.
# Engine-imported libc calls continue using the engine's real TLS.
def vita_isolated_module_libc(s):
    s=replace(s,"#include <stdlib.h>","#include <stdlib.h>\n#include <reent.h>\n#include <string.h>")
    start=s.index("extern void _init_vita_reent( void );")
    end=s.index("void _fini( void )",start)
    s=s[:start]+'''extern void _init_vita_heap(void);
extern void _free_vita_heap(void);
extern void _init_vita_malloc(void);
extern void _free_vita_malloc(void);
extern void __libc_init_array(void);
extern void __libc_fini_array(void);

static struct _reent vitaModuleReent;
static int vitaModuleLibcReady;

/* --wrap redirects the module's libc calls only, not engine imports. */
struct _reent *__wrap___getreent(void)
{
    return &vitaModuleReent;
}

void _init_vita_newlib(void)
{
    if (vitaModuleLibcReady) return;
    memset(&vitaModuleReent,0,sizeof(vitaModuleReent));
    _REENT_INIT_PTR(&vitaModuleReent);
    _init_vita_heap();
    _init_vita_malloc();
    vitaModuleLibcReady=1;
}
void _free_vita_newlib(void)
{
    if (!vitaModuleLibcReady) return;
    _reclaim_reent(&vitaModuleReent);
    _free_vita_malloc();
    _free_vita_heap();
    vitaModuleLibcReady=0;
}

'''+s[end:]
    s=replace(s,"\t__libc_fini_array( );\n\t_free_vita_newlib( );","\tif (vitaModuleLibcReady) {\n\t\t__libc_fini_array();\n\t\t_free_vita_newlib();\n\t}")
    return s
edit("src/psp2/psp2_dll_hacks.c",vita_isolated_module_libc)
for kind in ("ui","cgame","game"):
    edit("src/"+kind+"/Makefile",lambda s:replace(s,"$(CXX) $(CXXFLAGS) $^ $(LIBS) -o $@","$(CXX) $(CXXFLAGS) $^ $(LIBS) -Wl,--wrap=__getreent -o $@"))
# Check the exact VitaSDK TLS slot across module load and unload before
# using libc again. Restore on an unexpected mutation, but log ERROR
# so that the lab cannot certify such a regression as successful.
def vita_tls_guard(s):
    s=replace(s,"#include <vitasdk.h>","#include <vitasdk.h>\n#include <reent.h>")
    anchor="    SceUID h = sceKernelLoadStartModule( fullpath, sizeof( arg ), &arg, 0, NULL, &status );"
    s=replace(s,anchor,'''    struct _reent **tls=(struct _reent **)sceKernelGetTLSAddr(0x89);
    struct _reent *saved=tls?*tls:NULL;
'''+anchor+'''
    if(tls && *tls!=saved) {
        *tls=saved;
        log2file("ERROR: module load changed engine Newlib TLS");
    } else log2file("Vita: engine Newlib TLS preserved on module load");''')
    anchor="\t\tint ret = sceKernelStopUnloadModule( d->handle, 0, NULL, 0, NULL, &status );"
    s=replace(s,anchor,'''        struct _reent **tls=(struct _reent **)sceKernelGetTLSAddr(0x89);
        struct _reent *saved=tls?*tls:NULL;
'''+anchor+'''
        if(tls && *tls!=saved) {
            *tls=saved;
            { extern void log2file(const char *, ...); log2file("ERROR: module unload changed engine Newlib TLS"); }
        } else { extern void log2file(const char *, ...); log2file("Vita: engine Newlib TLS preserved on module unload"); }''')
    return s
edit("src/psp2/dll_psp2.c",vita_tls_guard)


# B033: standard v2.86.2 network user-agent, validated protocol 84,
# direct LAN UDP, and checked downloads. Keep actual platform/build ID
# locally and do not claim a desktop executable or bypass server purity.
def vita_network_version(s):
    return replace(s,'Cvar_Get("etVersion", ET_VERSION, CVAR_USERINFO | CVAR_ROM);',
                   'Cvar_Get("etVersion", PRODUCT_LABEL " v2.86.2", CVAR_USERINFO | CVAR_ROM);')
edit("src/client/cl_cvars.c",vita_network_version)
def vita_direct_connect(s):
    s=replace(s,'\tCL_RequestMasterData(qtrue);\n','')
    s=replace(s,'\tip_port = NET_AdrToString(&clc.serverAddress);',
        '''    if (!Sys_IsLANAddress(&clc.serverAddress)) CL_RequestMasterData(qtrue);
    else Com_Printf("Vita LAN: direct UDP, no master lookup\\n");
\tip_port = NET_AdrToString(&clc.serverAddress);''')
    # Periodic MOTD/auto-update DNS should not block a live LAN handshake.
    s=replace(s,'\tint tempTime = cls.realtime - autoupdate.masterDataChecked;',
        '''\tint tempTime = cls.realtime - autoupdate.masterDataChecked;
    if (cls.state >= CA_CONNECTING && Sys_IsLANAddress(&clc.serverAddress)) return;''')
    # Ignore unrelated replies rather than treating a server-browser packet
    # as the response to our unicast getinfo. Preserve proxy challenge flow.
    s=replace(s,'\t\t\tCL_ServerInfoPacketCheck(from, msg);',
        '''            if (!NET_CompareAdr(from, &clc.serverAddress)) return;
\t\t\tCL_ServerInfoPacketCheck(from, msg);''')
    s=replace(s,'Com_Error(ERR_FATAL, "Game server uses unsupported protocol:',
                 'Com_Error(ERR_DROP, "Game server uses unsupported protocol:')
    s=replace(s,'Com_Error(ERR_FATAL, "Unsupported game server:',
                 'Com_Error(ERR_DROP, "Unsupported game server:')
    # If the direct server does not implement getinfo, allow a bounded
    # negotiation fallback to the standard protocol-bearing connect packet.
    s=replace(s,'if (cls.challengeState == CA_CHALLENGING_INFO && !connectingThroughQwfwd)',
        'if (cls.challengeState == CA_CHALLENGING_INFO && !connectingThroughQwfwd &&\n            !(Sys_IsLANAddress(&clc.serverAddress) && clc.connectPacketCount > 3))')
    if "VitaDownloadWatch();" not in s:
        s=replace(s,'\tCL_CheckTimeout();','\tCL_CheckTimeout();\n    VitaDownloadWatch();')
    return s
edit("src/client/cl_main.c",vita_direct_connect)
# Native root spelling and mkdir: report genuine errors, including an
# existing regular file masquerading as a directory.
def vita_writable_root(s):
    s=s.replace('ux0:data/ETLegacy','ux0:/data/ETLegacy')
    i=s.index('qboolean Sys_Mkdir( const char *path )')
    j=s.index('\n}',i)+2
    return s[:i]+r'''qboolean Sys_Mkdir( const char *path )
{
    SceIoStat st;
    if(sceIoMkdir(path,0777)>=0) return qtrue;
    memset(&st,0,sizeof(st));
    return sceIoGetstat(path,&st)>=0 && SCE_S_ISDIR(st.st_mode);
}'''+s[j:]
edit("src/psp2/sys_psp2.c",vita_writable_root)
edit("src/psp2/sys_main.c",lambda s:s.replace('ux0:data/ETLegacy','ux0:/data/ETLegacy').replace('B030','B034').replace('b030','b034'))
edit("src/psp2/vita_cleanup.c",lambda s:replace(s,"#define BUILD 30u","#define BUILD 34u"))
# Build the correct OS path without guessing or stripping a character
# from the end of the filename. Reject path traversal and mount prefixes.
def vita_download_files(s):
    anchor='qboolean FS_CheckDirTraversal(const char *checkdir)'
    s=replace(s,anchor,r'''
qboolean FS_VitaDownloadPath(const char *name)
{
    const char *p, *slash;
    size_t n;
    if(!name || !*name || (n=strlen(name))>=MAX_QPATH ||
       name[0]=='/' || name[n-1]=='/' || strstr(name,"..") ||
       strchr(name,':') || strchr(name,'\\') || strchr(name,'@')) return qfalse;
    slash=strchr(name,'/');
    if(!slash || slash==name || strchr(slash+1,'/')) return qfalse;
    for(p=name;*p;++p)
        if((unsigned char)*p<=32 || (unsigned char)*p>=127 ||
           *p=='"' || *p==';') return qfalse;
    return COM_CompareExtension(name,".pk3");
}
qboolean FS_VitaVerifyDownload(const char *ospath,const char *localName)
{
    int i;
    pack_t *pak;
    qboolean matched=qfalse;
    if(!FS_VitaDownloadPath(localName)) return qfalse;
    pak=FS_LoadZipFile(ospath,"");
    if(!pak) return qfalse;
    for(i=0;i<fs_numServerReferencedPaks;++i) {
        const char *name=fs_serverReferencedPakNames[i];
        char normal[MAX_OSPATH], collision[MAX_OSPATH];
        if(!name || !*name) continue;
        Com_sprintf(normal,sizeof(normal),"%s.pk3",name);
        Com_sprintf(collision,sizeof(collision),"%s.%08x.pk3",name,(unsigned)fs_serverReferencedPaks[i]);
        if((!Q_stricmp(localName,normal)||!Q_stricmp(localName,collision)) &&
           pak->checksum==fs_serverReferencedPaks[i]) {matched=qtrue;break;}
    }
    FS_FreePak(pak);
    return matched;
}
''' + anchor)
    s=replace(s,'if (FS_idPak(fs_serverReferencedPakNames[i], BASEGAME))',
        'if (!fs_serverReferencedPakNames[i] || FS_idPak(fs_serverReferencedPakNames[i], BASEGAME))')
    s=replace(s,'if (FS_CheckDirTraversal(fs_serverReferencedPakNames[i]))',
        'if (!fs_serverReferencedPakNames[i] || FS_CheckDirTraversal(fs_serverReferencedPakNames[i]) ||\n            !FS_VitaDownloadPath(va("%s.pk3",fs_serverReferencedPakNames[i])))')
    # Retain exact little-endian PK3 algorithm. Close failed ZIP handles.
    s=replace(s,'\tuf  = FS_UnzOpen(zipfile);\n\terr = unzGetGlobalInfo(uf, &gi);',
        '\tuf  = FS_UnzOpen(zipfile);\n    if (!uf) return NULL;\n\terr = unzGetGlobalInfo(uf, &gi);')
    i=s.index('static pack_t *FS_LoadZipFile(const char *zipfile, const char *basename)\n{')
    j=s.index('len = 0;',i)
    s=s[:i]+s[i:j].replace('if (err != UNZ_OK)\n\t{\n\t\treturn NULL;',
        'if (err != UNZ_OK)\n\t{\n        unzClose(uf);\n\t\treturn NULL;')+s[j:]
    return s
edit("src/qcommon/files.c",vita_download_files)
def vita_fs_mkdir_fail(s):
    return re.sub(r'Com_Error\(ERR_FATAL, "FS_CreatePath: failed to create path \\"%s\\"",\s*path\);',
                  r'{ Com_Printf("FS_CreatePath: failed to create path %s\\n",path); return qtrue; }',s)
edit("src/qcommon/files.c",vita_fs_mkdir_fail)
edit("src/qcommon/qcommon.h",lambda s:replace(s,
    '#define PROTOCOL_VERSION         84',
    '#define PROTOCOL_VERSION         84\n#ifdef __PSP2__\nqboolean FS_VitaDownloadPath(const char *name);\nqboolean FS_VitaVerifyDownload(const char *ospath,const char *localName);\n#endif'))
def vita_download_transfer(s):
    s=replace(s,'\tQ_strncpyz(dld.downloadName, localName, sizeof(dld.downloadName));',
        '''#ifndef DEDICATED
    if (!dld.systemDownload && (!FS_VitaDownloadPath(localName) || !FS_VitaDownloadPath(remoteName)))
        Com_Error(ERR_DROP,"Invalid PK3 download path");
    { extern void VitaDownloadRequested(void); VitaDownloadRequested(); }
#endif
\tQ_strncpyz(dld.downloadName, localName, sizeof(dld.downloadName));''')
    # Check the complete redirected archive before telling server "done".
    s=replace(s,'\tif (!requestResult)\n\t{\n\t\tif (dld.bWWWDlDisconnected)',
        '''    if (requestResult && !dld.systemDownload &&
        !FS_VitaVerifyDownload(dld.downloadTempName,dld.originalDownloadName)) {
        Com_Printf("Vita: redirected PK3 checksum mismatch or corrupt archive\\n");
        Sys_Remove(dld.downloadTempName);
        requestResult=REQUEST_NOK;
    }
\tif (!requestResult)
\t{
        Sys_Remove(dld.downloadTempName);
\t\tif (dld.bWWWDlDisconnected)''')
    s=replace(s,'\tif (FS_FileInPathExists(dld.downloadTempName))\n\t{',
        '''\tif (FS_FileInPathExists(dld.downloadTempName))
\t{
        if (FS_CreatePath(to_ospath)) {
            Com_AddReliableCommand("wwwdl fail");
            dld.bWWWDlAborting=qtrue;
            return;
        }''')
    # Same filesystem mount: require successful placement, do not allocate
    # a whole-map RAM buffer or acknowledge an incomplete copy.
    i=s.index('\t\tif (Sys_Rename(dld.downloadTempName, to_ospath))')
    j=s.index('\n\t}\n\telse',i)
    s=s[:i]+r'''        if (Sys_Rename(dld.downloadTempName,to_ospath)) {
            Com_Printf("Vita: could not commit temporary download %s\n",dld.downloadTempName);
            Com_AddReliableCommand("wwwdl fail");
            dld.bWWWDlAborting=qtrue;
            return;
        }'''+s[j:]
    s=replace(s,'\t\tCom_DPrintf("Downloaded file does not exist (anymore?)',
        '\t\tCom_Printf("Downloaded file does not exist (anymore?)')
    s=replace(s,'\t*dld.downloadTempName = *dld.downloadName = 0;',
        '\tif (!FS_FileInPathExists(to_ospath)) {\n        Com_AddReliableCommand("wwwdl fail");\n        dld.bWWWDlAborting=qtrue;\n        return;\n    }\n\t*dld.downloadTempName = *dld.downloadName = 0;')
    return s
edit("src/qcommon/download.c",vita_download_transfer)
def vita_udp_download(s):
    # Keep the control connection open even if the redirect offers
    # disconnected mode, so wwwdl fail can negotiate native UDP fallback.
    i=s.index('\t\t\t// Check for a disconnected download')
    j=s.index('\n\t\t\treturn;',i)
    s=s[:i]+'\t\t\t/* Stay connected for wwwdl fail / UDP fallback. */'+s[j:]
    s=replace(s,'FS_BuildOSPath(Cvar_VariableString("fs_homepath"), cls.download.downloadTempName, "")',
                 'FS_BuildOSPath(Cvar_VariableString("fs_homepath"), cls.download.downloadTempName, NULL)')
    s=replace(s,"\t\t\tcls.download.downloadTempName[strlen(cls.download.downloadTempName) - 1] = '\\0';\n","")
    # A browser-only URL must not close the game automatically.
    i=s.index('\t\t\t\tSys_OpenURL(cls.download.downloadName, qtrue);')
    j=s.index('\n\t\t\t\treturn;',i)
    s=s[:i]+r'''                cls.download.bWWWDl=qtrue;
                cls.download.bWWWDlAborting=qtrue;
                CL_AddReliableCommand("wwwdl ack");
                CL_AddReliableCommand("wwwdl fail");
                Com_Printf("Vita: browser-only redirect refused; requesting UDP fallback\n");'''+s[j:]
    # Signed short on the wire, except -1 redirect marker.
    s=replace(s,'\telse if (!block)\n\t{',
        '\telse if (!block && cls.download.downloadBlock < 65535)\n\t{')
    s=replace(s,'\tif (block == DLTYPE_WWW)\n\t{',
        '\tif (block == DLTYPE_WWW && cls.download.downloadBlock < 65535)\n\t{')
    s=replace(s,'\tif (cls.download.downloadBlock != block)',
        '\tif ((cls.download.downloadBlock & 0xffff) != (block & 0xffff))')
    s=replace(s,'if (FS_Write(data, size, cls.download.download) == 0)',
        'if (size > cls.download.downloadSize-cls.download.downloadCount ||\n            FS_Write(data, size, cls.download.download) != size)')
    s=replace(s,'\t\t\tCom_NextDownload();\n\t\t\treturn;',
        '\t\t\tCL_WritePacket();\n            Com_Error(ERR_DROP,"Unable to create map download in fs_homepath");\n\t\t\treturn;')
    s=replace(s,'\t\t\tCom_NextDownload();\n\t\t\treturn;',
        '\t\t\tCL_WritePacket();\n            Com_Error(ERR_DROP,"Map download write failed or exceeded declared length");\n\t\t\treturn;')
    s=replace(s,'\t\t\t// rename the file\n\t\t\tFS_SV_Rename(cls.download.downloadTempName, dlDestPath);',
        r'''            {
                char temp[MAX_OSPATH],dest[MAX_OSPATH];
                Q_strncpyz(temp,FS_BuildOSPath(Cvar_VariableString("fs_homepath"),cls.download.downloadTempName,NULL),sizeof(temp));
                Q_strncpyz(dest,FS_BuildOSPath(Cvar_VariableString("fs_homepath"),dlDestPath,NULL),sizeof(dest));
                if(cls.download.downloadCount!=cls.download.downloadSize ||
                   !FS_VitaVerifyDownload(temp,cls.download.downloadName)) {
                    Sys_Remove(temp);
                    CL_AddReliableCommand("stopdl");
                    CL_WritePacket();
                    Com_Error(ERR_DROP,"Downloaded PK3 failed size/checksum validation");
                }
                if(FS_CreatePath(dest) || Sys_Rename(temp,dest))
                    Com_Error(ERR_DROP,"Unable to commit downloaded PK3 to fs_homepath");
            }''')
    return s
edit("src/client/cl_parse.c",vita_udp_download)
def vita_curl_download(s):
    s=replace(s,'return fwrite(ptr, size, nmemb, request->data.fileHandle);',
        'return fwrite(ptr, 1, size*nmemb, request->data.fileHandle);')
    s=replace(s,'ETL_curl_easy_setopt(status, request->rawHandle, CURLOPT_MAXREDIRS, 5L);',
        '''ETL_curl_easy_setopt(status, request->rawHandle, CURLOPT_MAXREDIRS, 5L);
    ETL_curl_easy_setopt(status, request->rawHandle, CURLOPT_CONNECTTIMEOUT, 12L);
    ETL_curl_easy_setopt(status, request->rawHandle, CURLOPT_LOW_SPEED_LIMIT, 64L);
    ETL_curl_easy_setopt(status, request->rawHandle, CURLOPT_LOW_SPEED_TIME, 30L);
    ETL_curl_easy_setopt(status, request->rawHandle, CURLOPT_PROTOCOLS, (long)(CURLPROTO_HTTP|CURLPROTO_HTTPS));
    ETL_curl_easy_setopt(status, request->rawHandle, CURLOPT_REDIR_PROTOCOLS, (long)(CURLPROTO_HTTP|CURLPROTO_HTTPS));''')
    # Always verify certificates; HTTP fallback remains available on server.
    s=replace(s,'\tDL_InitSSL(request->rawHandle);',
        '''\tDL_InitSSL(request->rawHandle);
    ETL_curl_easy_setopt(status, request->rawHandle, CURLOPT_SSL_VERIFYHOST, 2L);
    ETL_curl_easy_setopt(status, request->rawHandle, CURLOPT_SSL_VERIFYPEER, 1L);
    if (FS_FileInPathExists("app0:/certs/ca-bundle.crt")) {
        ETL_curl_easy_setopt(status, request->rawHandle, CURLOPT_CAINFO, "app0:/certs/ca-bundle.crt");
    }''')
    return s
edit("src/qcommon/dl_main_curl.c",vita_curl_download)



# B034: retail gameplay only. Remove the old optional automation fixture
# inherited from the Vita-specific source tree, not the normal engine loop.
def vita_game_only(s):
    start=s.index("    /* Opt-in laboratory fixture:")
    end=s.index('\tVitaBootLog("entering frame loop");',start)
    s=s[:start]+s[end:]
    # B033 ran out of kernel user memory loading cgame; return 16 MiB to
    # the system pool without shrinking the 40 MiB zone or 48 MiB hunk.
    s=replace(s,"_newlib_heap_size_user = 160u * 1024u * 1024u;",
                "_newlib_heap_size_user = 144u * 1024u * 1024u;")
    return s.replace("160 MiB heap, extended memory requested",
                     "144 MiB heap, extended memory requested")
edit("src/psp2/sys_main.c",vita_game_only)
# Reserve module space before loading assets. Keep the existing GPU pools
# without changing the user's graphics settings.
edit("src/psp2/psp2_glimp.c",lambda s:replace(s,
    "96*1024*1024, reserve*1024*1024, 8*1024*1024,",
    "104*1024*1024, reserve*1024*1024, 8*1024*1024,"))
# Preserve normal logs, and never package automatic test entry points.
for path in ("src/psp2/sys_main.c","src/client/cl_main.c","src/client/cl_cgame.c",
             "src/ui/ui_main.c","src/psp2/vita_ime.c","etmain/ui/main.menu"):
    content=pathlib.Path(path).read_text()
    assert not any(x in content for x in ("vita_lab_","VitaLab","vita3k-match.test","vita_laboratory","RUN ALL TESTS")),path


# B035: game-only 60 Hz profile, optional memory growth, actual workers,
# SIMD on independent numeric data, and measured performance counters.
def vita35_start(s):
    s=replace(s,"int main(int argc, char **argv) {",r'''
extern int sceAppMgrGrowMemory(SceSize size, int killMiniApps);
static void VitaGrowBudget(void)
{
    SceKernelFreeMemorySizeInfo before={0},after={0};
    char msg[240];
    int a,b,rc;
    before.size=sizeof(before);after.size=sizeof(after);
    a=sceKernelGetFreeMemorySize(&before);
    /* Extended-memory profile requests 365 MiB nominal. Ask only for
       the remaining 16 MiB, never kill other apps or assume success. */
    rc=sceAppMgrGrowMemory(16u*1024u*1024u,0);
    b=sceKernelGetFreeMemorySize(&after);
    snprintf(msg,sizeof(msg),"[RAM-bound] growth request=16MiB rc=0x%08x free_user_before=%dKiB after=%dKiB; total budget not measured",
        (unsigned)rc,a>=0?(int)(before.size_user/1024):-1,b>=0?(int)(after.size_user/1024):-1);
    VitaBootLog(msg);
}
int main(int argc, char **argv) {''')
    s=replace(s,'int wolfet_main(SceSize argc, void *argv)', 'extern void VitaPerfFrame(void);\nint wolfet_main(SceSize argc, void *argv)')
    s=replace(s,'    VitaCleanupReport();','    VitaCleanupReport();\n    VitaGrowBudget();')
    s=replace(s,'\t\tCom_Frame( );','\t\tCom_Frame( );\n        VitaPerfFrame();')
    s=replace(s,'0, SCE_KERNEL_CPU_MASK_USER_0 | SCE_KERNEL_CPU_MASK_USER_1, NULL);',
                '0, SCE_KERNEL_CPU_MASK_USER_0, NULL);')
    s=s.replace('engine eligible for user CPUs 0 and 1','engine owner pinned to CPU0')
    return s.replace("B034","B035").replace("b034","b035")
edit("src/psp2/sys_main.c",vita35_start)
edit("src/psp2/vita_cleanup.c",lambda s:replace(s,"#define BUILD 34u","#define BUILD 35u"))
def vita35_pacing(s):
    s=replace(s,'com_maxfps = Cvar_Get("com_maxfps", "125", CVAR_ARCHIVE /*|CVAR_LATCH*/);',
      'com_maxfps = Cvar_Get("com_maxfps", "60", CVAR_ARCHIVE /*|CVAR_LATCH*/);')
    s=replace(s,'Cvar_CheckRange(com_maxfps, 20, 500, qtrue);',
      'Cvar_CheckRange(com_maxfps, 60, 60, qtrue);')
    # Keep the original event/time and simulation path. No catch-up burst
    # after a slow frame; only presentation pacing is adjusted.
    s=replace(s,'\t\t\tminUsec -= bias;',
       '\t\t\tminUsec -= bias;\n#ifdef __PSP2__\n            minUsec=16667;bias=0;\n#endif')
    return s
edit("src/qcommon/common.c",vita35_pacing)
def vita35_gl(s):
    s=replace(s,'Cvar_Get("r_vitaMSAA", "2", CVAR_ARCHIVE | CVAR_LATCH);',
      'Cvar_Get("r_vitaMSAA", "0", CVAR_ARCHIVE | CVAR_LATCH);')
    s=replace(s,'Cvar_Get("r_vitaCdramReserve", "8", CVAR_ARCHIVE | CVAR_LATCH);',
      'Cvar_Get("r_vitaCdramReserve", "16", CVAR_ARCHIVE | CVAR_LATCH);')
    s=replace(s,'if (reserve < 8) reserve = 8;','if (reserve < 16) reserve = 16;')
    s=replace(s,'\tglConfig->vidWidth = r_vidModes[r_mode->integer].width;\n\tglConfig->vidHeight = r_vidModes[r_mode->integer].height;',
      '\tr_mode->integer=3;\n\tglConfig->vidWidth=960;\n\tglConfig->vidHeight=544;')
    # Maintain 104 MiB kernel reserve, do not enlarge the fixed heap.
    s=replace(s,'\tvglSwapBuffers(VitaIMEActive() ? GL_TRUE : GL_FALSE);',
      '''    extern void VitaPerfPresent(unsigned);
    unsigned long long start=sceKernelGetProcessTimeWide();
    vglSwapBuffers(VitaIMEActive() ? GL_TRUE : GL_FALSE);
    VitaPerfPresent((unsigned)(sceKernelGetProcessTimeWide()-start));''')
    s=replace(s,'\t\tRen_Print("vitaGL initialized successfully!\\n");',
      '\t\tRen_Print("vitaGL initialized successfully!\\n");\n        {extern void VitaPerfGraphicsReady(void);VitaPerfGraphicsReady();}')
    return s
edit("src/psp2/psp2_glimp.c",vita35_gl)
# Performance logging uses measured phases, not invented GPU or per-core
# percentages. Swap latency includes queueing and display; not GPU time.
pathlib.Path("src/psp2/vita_perf.c").write_text(r'''
#include <vitasdk.h>
#include <vitaGL.h>
#include <stdio.h>
#include <string.h>
#include <stdint.h>
#include <stdatomic.h>
extern void VitaBootLog(const char *);
static unsigned graphicsReady, presentCount, presentMax;
static uint64_t presentSum;
static atomic_uint audioMax, audioTotal, audioCalls;
static unsigned hist[201], frames, slow, peak, minUser=~0u,minCdram=~0u,minVram=~0u,minRam=~0u;
static uint64_t last, sum;
void VitaPerfGraphicsReady(void){graphicsReady=1;}
void VitaPerfPresent(unsigned us){++presentCount;presentSum+=us;if(us>presentMax)presentMax=us;}
void VitaPerfAudio(unsigned us){
    unsigned old=atomic_load(&audioMax);
    while(us>old && !atomic_compare_exchange_weak(&audioMax,&old,us)){}
    atomic_fetch_add(&audioTotal,us);atomic_fetch_add(&audioCalls,1);
}
void VitaPerfFrame(void){
    uint64_t now=sceKernelGetProcessTimeWide();
    unsigned d,i,p99=0,n=0,ac,at,am;
    char msg[384];
    SceKernelFreeMemorySizeInfo m={0};
    if(!last){last=now;return;}
    d=(unsigned)(now-last);last=now;
    ++frames;sum+=d;if(d>peak)peak=d;if(d>17242)++slow;
    ++hist[d/1000<200?d/1000:200];
    if(frames%60==0){
        m.size=sizeof(m);
        if(sceKernelGetFreeMemorySize(&m)>=0){
            if(m.size_user<minUser)minUser=m.size_user;
            if(m.size_cdram<minCdram)minCdram=m.size_cdram;
        }
        if(graphicsReady){
            unsigned v=(unsigned)vglMemFree(VGL_MEM_VRAM),r=(unsigned)vglMemFree(VGL_MEM_RAM);
            if(v<minVram)minVram=v;if(r<minRam)minRam=r;
        }
    }
    if(frames<300)return;
    for(i=0;i<=200;++i){n+=hist[i];if(n>=297){p99=i;break;}}
    snprintf(msg,sizeof(msg),"[CPU/GPU/bandwidth-bound: undetermined] loop_fps=%.2f mean_us=%u p99_ms_bucket=%u max_us=%u late=%u/%u swap_mean_us=%u swap_max_us=%u; swap wait is not GPU execution time",
        sum?1000000.0*frames/sum:0.0,(unsigned)(sum/frames),p99,peak,slow,frames,
        presentCount?(unsigned)(presentSum/presentCount):0,presentMax);
    VitaBootLog(msg);
    snprintf(msg,sizeof(msg),"[RAM-bound/VMEM-bound: pressure sample] min_system_user_KiB=%d min_system_cdram_KiB=%d min_vgl_ram_KiB=%d min_vgl_vram_KiB=%d; sampled minima not allocator peak",
        minUser==~0u?-1:(int)(minUser/1024),minCdram==~0u?-1:(int)(minCdram/1024),
        minRam==~0u?-1:(int)(minRam/1024),minVram==~0u?-1:(int)(minVram/1024));
    VitaBootLog(msg);
    ac=atomic_exchange(&audioCalls,0);at=atomic_exchange(&audioTotal,0);am=atomic_exchange(&audioMax,0);
    snprintf(msg,sizeof(msg),"[CPU-bound: audio mixer measured] calls=%u mean_us=%u max_us=%u target_us=1000; excludes audio device blocking",
        ac,ac?at/ac:0,am);
    VitaBootLog(msg);
    memset(hist,0,sizeof(hist));frames=slow=peak=presentCount=presentMax=0;sum=presentSum=0;
}
''')
# Real persistent jobs on two independent user cores. Workers never call
# GL, zone, filesystem or VM functions. Semaphores provide publication.
def vita35_resample(s):
    start=s.find("static void ResampleRows(")
    if start<0:start=s.index("static void ResampleTexture(")
    end=s.index("\n/**",s.index("static void ResampleTexture(",start))
    # Keep non-Vita compilation valid; this generator targets Vita only.
    return s[:start]+r'''
#include <psp2/kernel/threadmgr.h>
#include <psp2/kernel/cpu.h>
typedef struct {
    unsigned *in,*out;
    const unsigned *p1,*p2;
    int iw,ih,ow,oh,first,last;
} VitaTexJob;
typedef struct {
    SceUID thread,go,done;
    VitaTexJob job;
} VitaTexWorker;
static VitaTexWorker texWorkers[2] __attribute__((aligned(64)));
static int texWorkerCount,texWorkersInit;
static void VitaTexRows(const VitaTexJob *j)
{
    int y,x,k;
    for(y=j->first;y<j->last;++y){
        const unsigned *a=j->in+j->iw*((4*y+1)*j->ih/(4*j->oh));
        const unsigned *b=j->in+j->iw*((4*y+3)*j->ih/(4*j->oh));
        for(x=0;x<j->ow;++x){
            const byte *p=(const byte*)a+j->p1[x],*q=(const byte*)a+j->p2[x];
            const byte *r=(const byte*)b+j->p1[x],*t=(const byte*)b+j->p2[x];
            byte *o=(byte*)(j->out+y*j->ow+x);
            for(k=0;k<4;++k)o[k]=(p[k]+q[k]+r[k]+t[k])>>2;
        }
    }
}
static int VitaTexThread(SceSize argc,void *arg)
{
    VitaTexWorker *w=*(VitaTexWorker**)arg;
    for(;;){
        if(sceKernelWaitSema(w->go,1,NULL)<0)return 0;
        VitaTexRows(&w->job);
        sceKernelSignalSema(w->done,1);
    }
}
static void VitaTexInit(void)
{
    int masks[2]={SCE_KERNEL_CPU_MASK_USER_1,SCE_KERNEL_CPU_MASK_USER_2};
    int i;
    extern void VitaBootLog(const char *);
    if(texWorkersInit)return;
    texWorkersInit=1;
    for(i=0;i<2;++i){
        VitaTexWorker *w=&texWorkers[texWorkerCount];
        w->go=sceKernelCreateSema("ETTexGo",0,0,1,NULL);
        w->done=sceKernelCreateSema("ETTexDone",0,0,1,NULL);
        w->thread=-1;
        if(w->go>=0 && w->done>=0)
            w->thread=sceKernelCreateThread("ETTexWorker",VitaTexThread,0x60,0x10000,0,masks[i],NULL);
        if(w->thread>=0 && sceKernelGetThreadCpuAffinityMask(w->thread)==masks[i] &&
           sceKernelStartThread(w->thread,sizeof(w),&w)>=0){++texWorkerCount;continue;}
        if(w->thread>=0)sceKernelDeleteThread(w->thread);
        if(w->go>=0)sceKernelDeleteSema(w->go);
        if(w->done>=0)sceKernelDeleteSema(w->done);
    }
    VitaBootLog(texWorkerCount==2?"[CPU-bound] two persistent texture workers accepted":
        texWorkerCount==1?"[CPU-bound] one persistent texture worker accepted":"[CPU-bound] texture workers unavailable; serial fallback");
}
static void ResampleTexture(unsigned *in,int iw,int ih,unsigned *out,int ow,int oh)
{
    unsigned p1[2048],p2[2048],step,frac;
    int i,n=0,start=0;
    VitaTexJob job={in,out,p1,p2,iw,ih,ow,oh,0,oh};
    if(ow>2048 || ow<1 || oh<1){Ren_Drop("ResampleTexture: invalid dimensions");return;}
    step=iw*0x10000u/ow;
    frac=step>>2;for(i=0;i<ow;++i){p1[i]=4*(frac>>16);frac+=step;}
    frac=3*(step>>2);for(i=0;i<ow;++i){p2[i]=4*(frac>>16);frac+=step;}
    if(oh>=32 && ow*oh>=128*1024 && Cvar_VariableIntegerValue("r_vitaParallelTextures")){
        VitaTexInit();n=texWorkerCount;
        for(i=0;i<n;++i){
            VitaTexWorker *w=&texWorkers[i];
            w->job=job;w->job.first=start;w->job.last=(i+1)*oh/(n+1);
            start=w->job.last;
            sceKernelSignalSema(w->go,1);
        }
    }
    job.first=start;VitaTexRows(&job);
    for(i=0;i<n;++i)sceKernelWaitSema(texWorkers[i].done,1,NULL);
}
''' +s[end:]
edit("src/rendererGLES/tr_image.c",vita35_resample)
# NEON exact per-vertex conversion for MD3 xyz only; keep normal decoding
# and scalar simulation untouched. Preserve the fourth tess lane.
def vita35_vertices(s):
    s='#include <arm_neon.h>\n'+s
    a='''\t\t\toutXyz[0] = newXyz[0] * newXyzScale;
\t\t\toutXyz[1] = newXyz[1] * newXyzScale;
\t\t\toutXyz[2] = newXyz[2] * newXyzScale;'''
    b='''            float32x4_t v=vmulq_n_f32(vcvtq_f32_s32(vmovl_s16(vld1_s16(newXyz))),newXyzScale);
            vst1_f32(outXyz,vget_low_f32(v));
            outXyz[2]=vgetq_lane_f32(v,2);'''
    s=s.replace(a,b,1)
    a='''\t\t\toutXyz[0] = oldXyz[0] * oldXyzScale + newXyz[0] * newXyzScale;
\t\t\toutXyz[1] = oldXyz[1] * oldXyzScale + newXyz[1] * newXyzScale;
\t\t\toutXyz[2] = oldXyz[2] * oldXyzScale + newXyz[2] * newXyzScale;'''
    b='''            float32x4_t o=vmulq_n_f32(vcvtq_f32_s32(vmovl_s16(vld1_s16(oldXyz))),oldXyzScale);
            float32x4_t v=vaddq_f32(o,vmulq_n_f32(vcvtq_f32_s32(vmovl_s16(vld1_s16(newXyz))),newXyzScale));
            vst1_f32(outXyz,vget_low_f32(v));
            outXyz[2]=vgetq_lane_f32(v,2);'''
    return replace(s,a,b)
edit("src/rendererGLES/tr_surface.c",vita35_vertices)
# Avoid fast-math globally: network prediction and physics must retain
# ordinary floating-point semantics.
edit("Makefile",lambda s:s.replace("-ffast-math","-fno-fast-math"))
for kind in ("ui","cgame","game"):
    edit("src/"+kind+"/Makefile",lambda s:s.replace("-ffast-math","-fno-fast-math"))
# Correct DMA position modulo the ring, submit 512 samples per hardware
# block instead of 8192, and serialize short snapshots of the mixer ring.
def vita35_audio(s):
    s=replace(s,"#define AUDIOSIZE 16384","#define AUDIOSIZE 16384\n#define VITA_AUDIO_CHUNK 512")
    s=replace(s,"static SceUID audio_tid = -1;","static SceUID audio_tid = -1, audio_lock=-1;\nstatic atomic_uint audio_pos;\nstatic short audio_block[VITA_AUDIO_CHUNK] __attribute__((aligned(64)));\nstatic unsigned long long paint_start;\nextern void VitaPerfAudio(unsigned);")
    s=replace(s,"AUDIOSIZE / 2, SAMPLE_RATE, SCE_AUDIO_OUT_MODE_MONO","VITA_AUDIO_CHUNK, SAMPLE_RATE, SCE_AUDIO_OUT_MODE_MONO")
    s=replace(s,'''		if (sceAudioOutOutput(chn, audiobuffer) < 0)
			sceKernelDelayThread(10000);''',r'''        unsigned pos=atomic_load(&audio_pos);
        if(sceKernelLockMutex(audio_lock,1,NULL)>=0){
            memcpy(audio_block,(short*)audiobuffer+pos,sizeof(audio_block));
            sceKernelUnlockMutex(audio_lock,1);
        }else memset(audio_block,0,sizeof(audio_block));
        if(sceAudioOutOutput(chn,audio_block)<0)sceKernelDelayThread(10000);
        else atomic_store(&audio_pos,(pos+VITA_AUDIO_CHUNK)&(AUDIOSIZE/2-1));''')
    s=replace(s,"\tdma.submission_chunk = 1;","\tdma.submission_chunk = VITA_AUDIO_CHUNK;")
    s=replace(s,"\tif (!audiobuffer) return qfalse;",
      "\tif (!audiobuffer) return qfalse;\n    audio_lock=sceKernelCreateMutex(\"ETAudioRing\",0,0,NULL);\n    if(audio_lock<0)goto failed;\n    atomic_store(&audio_pos,0);")
    start=s.index("\tSceRtcTick tick;",s.index("int SNDDMA_GetDMAPos"))
    end=s.index("\n}",start)
    s=s[:start]+"    return (int)atomic_load(&audio_pos);"+s[end:]
    s=replace(s,"failed:\n\tCom_Printf","failed:\n    if(audio_lock>=0){sceKernelDeleteMutex(audio_lock);audio_lock=-1;}\n\tCom_Printf")
    s=replace(s,"\t\tfree(audiobuffer);","\t\tif(audio_lock>=0){sceKernelDeleteMutex(audio_lock);audio_lock=-1;}\n\t\tfree(audiobuffer);")
    s=replace(s,"void SNDDMA_Submit(void)\n{\n}","void SNDDMA_Submit(void)\n{\n    if(audio_lock>=0){VitaPerfAudio((unsigned)(sceKernelGetProcessTimeWide()-paint_start));sceKernelUnlockMutex(audio_lock,1);}\n}")
    s=replace(s,"void SNDDMA_BeginPainting (void)\n{\n}","void SNDDMA_BeginPainting (void)\n{\n    if(audio_lock>=0){sceKernelLockMutex(audio_lock,1,NULL);paint_start=sceKernelGetProcessTimeWide();}\n}")
    return s
edit("src/psp2/psp2_snd.c",vita35_audio)
def vita35_pcm(s):
    s='#include <arm_neon.h>\n'+s
    a='\t\t\twhile (count--)\n\t\t\t{\n\t\t\t\tval = *p >> 8;'
    b='''            /* 4 stereo paint pairs -> 4 mono PCM samples, exact
               arithmetic right shift and saturating narrowing. */
            if(step==2){
                while(count>=4 && out_idx+4<=dma.samples){
                    int32x4x2_t pair=vld2q_s32(p);
                    vst1_s16(out+out_idx,vqmovn_s32(vshrq_n_s32(pair.val[0],8)));
                    p+=8;count-=4;out_idx=(out_idx+4)&out_mask;
                }
            }
\t\t\twhile (count--)
\t\t\t{
\t\t\t\tval = *p >> 8;'''
    return replace(s,a,b)
edit("src/client/snd_mix.c",vita35_pcm)
# Reject literal escaped indentation in generated C before invoking GCC.
for path in ("src/client/snd_mix.c","src/psp2/sys_main.c","src/psp2/vita_perf.c"):
    assert not re.search(r"(?m)^\s*\\t",pathlib.Path(path).read_text()),path

print("Imported",len(applied),"Vita hunks; pending",len(rejected),"reconciliation; skipped",len(skipped),"nonplatform hunks.")
