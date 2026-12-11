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

print("Imported",len(applied),"Vita hunks; pending",len(rejected),"reconciliation; skipped",len(skipped),"nonplatform hunks.")
