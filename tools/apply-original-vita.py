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

# Original OpenGL renderer: use vitaGL's linked fixed-function API.
change("renderer/qgl.h", "#if defined( __LINT__ )\n\n#include <GL/gl.h>", "#if defined(__PSP2__)\n#include <vitaGL.h>\n#elif defined( __LINT__ )\n\n#include <GL/gl.h>")
# vitaGL supports indexed triangles directly, not glArrayElement.
change("renderer/tr_shade.c", "primitives = r_primitives->integer;", """#ifdef __PSP2__
    qglDrawElements(GL_TRIANGLES, numIndexes, GL_INDEX_TYPE, indexes);
    return;
#else
    primitives = r_primitives->integer;""")
change("renderer/tr_shade.c", "// anything else will cause no drawing\n}", "// anything else will cause no drawing\n#endif\n}")
# Desktop debug text and front-buffer selection are not needed for gameplay.
change("renderer/tr_main.c", "qglRasterPos3fv( org );", "#ifndef __PSP2__\n    qglRasterPos3fv( org );")
change("renderer/tr_main.c", "qglPopAttrib();", "qglPopAttrib();\n#endif")
change("renderer/tr_backend.c", "qglDrawBuffer( cmd->buffer );", "#ifndef __PSP2__\n    qglDrawBuffer( cmd->buffer );\n#endif")
change("renderer/tr_image.c", "qglTexParameterfv( GL_TEXTURE_2D, GL_TEXTURE_BORDER_COLOR, borderColor );", "#ifndef __PSP2__\n    qglTexParameterfv( GL_TEXTURE_2D, GL_TEXTURE_BORDER_COLOR, borderColor );\n#endif")
# Avoid legacy numeric internal texture formats; keep actual RGBA content.
change("renderer/tr_image.c", "if ( ( scaled_width == width ) &&", "#ifdef __PSP2__\n    internalFormat = GL_RGBA;\n#endif\n\n    if ( ( scaled_width == width ) &&")

# Unsupported legacy debug/stereo features are excluded on Vita; no gameplay
# drawing is replaced. Standard constants below remain in dead desktop paths.
change("renderer/qgl.h", "#include <vitaGL.h>", """#include <vitaGL.h>
#ifndef GL_EYE_PLANE
#define GL_EYE_PLANE 0x2502
#endif
#ifndef GL_BACK_LEFT
#define GL_BACK_LEFT 0x0402
#endif
#ifndef GL_BACK_RIGHT
#define GL_BACK_RIGHT 0x0403
#endif
#ifndef GL_RGB5
#define GL_RGB5 0x8050
#endif""")
change("renderer/tr_main.c", "qglHint( GL_FOG_HINT, curfog->hint );", "#ifndef __PSP2__\n    qglHint( GL_FOG_HINT, curfog->hint );\n#endif")
change("renderer/tr_backend.c", "// counting up the number of increments that have happened\n\tif ( r_measureOverdraw->integer ) {", "// counting up the number of increments that have happened\n#ifndef __PSP2__\n\tif ( r_measureOverdraw->integer ) {")
change("renderer/tr_backend.c", "ri.Hunk_FreeTempMemory( stencilReadback );\n\t}", "ri.Hunk_FreeTempMemory( stencilReadback );\n\t}\n#endif")
change("splines/splines.cpp", "qglRasterPos3fv( v );\n\tqglCallLists( strlen( label ), GL_UNSIGNED_BYTE, label );", "#ifndef __PSP2__\n\tqglRasterPos3fv( v );\n\tqglCallLists( strlen( label ), GL_UNSIGNED_BYTE, label );\n#endif")

# GCC C99 inline semantics: this helper has no external callers.
change("renderer/tr_animation_mdm.c", "__inline void Matrix4MultiplyInto3x3AndTranslation(", "static __inline void Matrix4MultiplyInto3x3AndTranslation(")

# Static native modules each contain a private copy of the original q_shared
# byte-order function pointers. Make their ARM little-endian operations direct,
# so no module can call an uninitialized endian dispatch pointer.
for typ,kind,func in (("short","Short","Short"),("int","Long","Long"),("qint64","Long64","Long64"),("float","Float","Float")):
    for endian,suffix in (("Little","NoSwap"),("Big","Swap")):
        name=endian+kind
        impl=func+suffix
        p=src/"game/q_shared.c"
        import re
        data=p.read_bytes()
        pattern=rb"("+typ.encode()+rb"\s+"+name.encode()+rb"\( "+typ.encode()+rb" l \) \{)return _"+name.encode()+rb"\( l \);\}"
        match=re.search(pattern,data)
        if not match: raise RuntimeError("Endian helper not found: "+name)
        original=match.group(0)
        # Forward declarations precede the original wrappers.
        replacement=(typ+" "+impl+"("+typ+" l);\n"+typ+" "+name+"("+typ+" l) {\n#ifdef __PSP2__\n    return "+impl+"(l);\n#else\n    return _"+name+"(l);\n#endif\n}").encode()
        p.write_bytes(data.replace(original,replacement,1))
# Old sound scratch space assumed a resampling ratio <= 2. At 48 kHz this
# is not true for 22.05 kHz and lower-rate source assets.
change("client/snd_mem.c", "samples = Hunk_AllocateTempMemory( info.samples * sizeof( short ) * 2 );", """if (size <= 0 || info.rate <= 0 || (info.width != 1 && info.width != 2) ||
        info.samples <= 0 || info.dataofs < 0 || info.dataofs > size ||
        info.samples > (size-info.dataofs)/info.width) {
        FS_FreeFile(data);
        return qfalse;
    }
    double needed = ceil((double)info.samples * dma.speed / info.rate) + 16.0;
    if (needed <= 0 || needed > 16*1024*1024) { FS_FreeFile(data); return qfalse; }
    samples = Hunk_AllocateTempMemory((int)needed * sizeof(short));""")
# Add exact UI syscall boundaries and sound loader stages to the persistent log.
change("client/cl_ui.c", "v = VM_Call( uivm, UI_GETAPIVERSION );", """Com_Printf("VITA: UI VM created\\n");
    v = VM_Call( uivm, UI_GETAPIVERSION );
    Com_Printf("VITA: UI API %d\\n", v);""")
change("client/cl_ui.c", "VM_Call( uivm, UI_INIT, ( cls.state >= CA_AUTHORIZING && cls.state < CA_ACTIVE ) );", """Com_Printf("VITA: UI_INIT begin\\n");
    VM_Call( uivm, UI_INIT, ( cls.state >= CA_AUTHORIZING && cls.state < CA_ACTIVE ) );
    Com_Printf("VITA: UI_INIT done\\n");""")
change("client/snd_mem.c", "size = FS_ReadFile( sfx->soundName, (void **)&data );", """Com_Printf("VITA: sound read %s\\n",sfx->soundName);
    size = FS_ReadFile( sfx->soundName, (void **)&data );
    Com_Printf("VITA: sound read done %d\\n",size);""")
change("client/snd_mem.c", "info = GetWavinfo( sfx->soundName, data, size );", """info = GetWavinfo( sfx->soundName, data, size );
    Com_Printf("VITA: wav %d Hz %d samples %d width\\n",info.rate,info.samples,info.width);""")
change("client/snd_mem.c", "Hunk_FreeTempMemory( samples );\n\tFS_FreeFile( data );", """Hunk_FreeTempMemory( samples );
    FS_FreeFile( data );
    Com_Printf("VITA: sound ready %s\\n",sfx->soundName);""")

# Trace the exact missing-sound return path and UI VM call boundaries.
# Missing optional menu assets must not abort the game.
change("client/snd_mem.c", "if ( !data ) {\n\t\treturn qfalse;\n\t}", """if (size <= 0 || !data) {
        Com_Printf("VITA: sound missing, returning\\n");
        return qfalse;
    }""")
change("client/snd_dma.c", "S_memoryLoad( sfx );\n//\t}", """S_memoryLoad( sfx );
    Com_Printf("VITA: register loaded %s default=%d\\n",sfx->soundName,sfx->defaultSound);
//\t}""")
change("client/snd_dma.c", "Sys_LeaveCriticalSection( crit );\n\n\tif ( sfx->defaultSound )", """Sys_LeaveCriticalSection( crit );
    Com_Printf("VITA: register unlocked\\n");

    if ( sfx->defaultSound )""")
change("client/cl_ui.c", "return S_RegisterSound( VMA( 1 ), args[2] );", """{
        int result = S_RegisterSound( VMA(1), args[2] );
        Com_Printf("VITA: UI sound syscall result %d\\n",result);
        return result;
    }""")
change("qcommon/vm.c", "return currentVM->systemCall( args );", """#ifdef __PSP2__
    static int wetTrace = 0;
    char line[96];
    extern void WetBootLog(const char *);
    vm_t *owner = currentVM;
    if (!owner || !owner->systemCall) {
        Com_Error(ERR_FATAL,"Invalid native VM syscall %d",arg);
        return 0;
    }
    /* Limit synchronous trace I/O to startup; preserve normal execution. */
    if (wetTrace < 128 && !Q_stricmp(owner->name,"ui") && (arg == 72 || arg == 73 || arg == 74 || arg == 75) && Cvar_VariableIntegerValue("developer")) {
        Com_sprintf(line,sizeof(line),"UI syscall %d enter",arg);
        WetBootLog(line);
        ++wetTrace;
        int result=owner->systemCall(args);
        Com_sprintf(line,sizeof(line),"UI syscall %d leave",arg);
        WetBootLog(line);
        return result;
    }
#endif
    return currentVM->systemCall( args );""")

# O010 proved UI_S_REGISTERSOUND completed. The actual fault was the
# subsequent UI_R_REGISTERSHADERNOMIP call, before returning to UI.
change("client/cl_ui.c", "case UI_R_REGISTERSHADERNOMIP:\n\t\treturn re.RegisterShaderNoMip( VMA( 1 ) );", """case UI_R_REGISTERSHADERNOMIP: {
        const char *name=VMA(1);
        if (!name || !*name) {
            Com_Printf("VITA: UI requested an empty shader\\n");
            return 0;
        }
        Com_Printf("VITA: UI shader %s\\n",name);
        int result=re.RegisterShaderNoMip(name);
        Com_Printf("VITA: UI shader done %d\\n",result);
        return result;
    }""")
change("renderer/tr_shader.c", "qhandle_t RE_RegisterShaderNoMip( const char *name ) {\n\tshader_t    *sh;", """qhandle_t RE_RegisterShaderNoMip( const char *name ) {
    shader_t *sh;
    if (!name || !*name) return 0;""")
change("renderer/tr_shader.c", "if ( name[0] == 0 ) {", "if ( !name || name[0] == 0 ) {")
# Menu allocation failures are errors, not successfully parsed null strings.
change("game/bg_misc.c", "*( out ) = String_Alloc( token.string );\n\treturn qtrue;", "*( out ) = String_Alloc( token.string );\n\treturn *out != NULL;")
# Correct arena bounds before alignment; handle an exhausted string arena
# without dereferencing a null allocation.
change("ui/ui_shared.c", "if ( allocPoint + size > MEM_POOL_SIZE ) {", "if ( size < 0 || size > MEM_POOL_SIZE - allocPoint || ((size + 15) & ~15) > MEM_POOL_SIZE - allocPoint ) {")
change("ui/ui_shared.c", "str  = UI_Alloc( sizeof( stringDef_t ) );\n\t\tstr->next = NULL;", "str  = UI_Alloc( sizeof( stringDef_t ) );\n\t\tif (!str) return NULL;\n\t\tstr->next = NULL;")

# O011 isolated the actual crash to registration of ui/assets/et_clouds.
# Validate parser stage bounds and trace this shader without substituting it.
change("renderer/tr_shader.c", "static qboolean ParseStage( shaderStage_t *stage, char **text ) {", """static qboolean ParseStage( shaderStage_t *stage, char **text ) {""")
change("renderer/tr_shader.c", "stage->active = qtrue;\n\n\twhile ( 1 )\n\t{\n\t\ttoken = COM_ParseExt( text, qtrue );", """stage->active = qtrue;

    while ( 1 )
    {
        token = COM_ParseExt( text, qtrue );
        if (!Q_stricmp(shader.name,"ui/assets/et_clouds"))
            ri.Printf(PRINT_ALL,"VITA: cloud stage token %s\\n",token ? token : "(null)");""")
change("renderer/tr_shader.c", "else if ( token[0] == '{' ) {\n\t\t\tif ( !ParseStage( &stages[s], text ) ) {", """else if ( token[0] == '{' ) {
            if (s >= MAX_SHADER_STAGES) {
                ri.Printf(PRINT_WARNING,"Too many stages in shader %s\\n",shader.name);
                return qfalse;
            }
            if ( !ParseStage( &stages[s], text ) ) {""")
change("renderer/tr_shader.c", "shaderText = FindShaderInShaderText( strippedName );", """if (!Q_stricmp(strippedName,"ui/assets/et_clouds")) ri.Printf(PRINT_ALL,"VITA: clouds lookup begin\\n");
    shaderText = FindShaderInShaderText( strippedName );
    if (!Q_stricmp(strippedName,"ui/assets/et_clouds")) ri.Printf(PRINT_ALL,"VITA: clouds lookup result %d\\n",shaderText != NULL);""")
change("renderer/tr_shader.c", "if ( !ParseShader( &shaderText ) ) {", """if (!Q_stricmp(strippedName,"ui/assets/et_clouds")) ri.Printf(PRINT_ALL,"VITA: clouds parse begin\\n");
        if ( !ParseShader( &shaderText ) ) {""")
change("renderer/tr_shader.c", "if ( implicitMap[ 0 ] == '\\0' ) {\n\t\t\tsh = FinishShader();", """if ( implicitMap[ 0 ] == '\\0' ) {
            if (!Q_stricmp(strippedName,"ui/assets/et_clouds")) ri.Printf(PRINT_ALL,"VITA: clouds finish begin\\n");
            sh = FinishShader();""")
change("renderer/tr_image.c", "R_LoadImage( name, &pic, &width, &height );", """ri.Printf(PRINT_ALL,"VITA: image load %s\\n",name);
    R_LoadImage( name, &pic, &width, &height );
    ri.Printf(PRINT_ALL,"VITA: image load returned %s %d\\n",name,pic != NULL);""")
change("renderer/tr_image.c", "image = R_CreateImage( ( char * ) name, pic, width, height, mipmap, allowPicmip, glWrapClampMode );", """ri.Printf(PRINT_ALL,"VITA: image create %s %dx%d\\n",name,width,height);
    image = R_CreateImage( ( char * ) name, pic, width, height, mipmap, allowPicmip, glWrapClampMode );
    ri.Printf(PRINT_ALL,"VITA: image created %s\\n",name);""")
# The original parser accidentally checked a stale token when skipping
# unsupported animmap variants. Consume the actual token on every iteration.
p=src/"renderer/tr_shader.c"
data=p.read_bytes()
old=b"while ( token[0] )\n\t\t\t\t\tCOM_ParseExt( text, qfalse );"
if data.count(old)!=2: raise RuntimeError("Unexpected animmap anchor")
p.write_bytes(data.replace(old,b"while ( token[0] )\n\t\t\t\t\ttoken = COM_ParseExt( text, qfalse );"))

# O013 found a crash inside R_CreateImage of the 512x512 menu mask.
# Keep the original RGBA image but use vitaGL's native mipmap chain creation.
change("renderer/tr_image.c", "qglTexImage2D( GL_TEXTURE_2D, 0, internalFormat, scaled_width, scaled_height, 0, GL_RGBA, GL_UNSIGNED_BYTE, scaledBuffer );\n\n\tif ( mipmap ) {", """ri.Printf(PRINT_ALL,"VITA: base texture upload %dx%d mip=%d\\n",scaled_width,scaled_height,mipmap);
    qglTexImage2D( GL_TEXTURE_2D, 0, internalFormat, scaled_width, scaled_height, 0, GL_RGBA, GL_UNSIGNED_BYTE, scaledBuffer );
    GL_CheckErrors();
#ifdef __PSP2__
    if (mipmap) {
        glGenerateMipmap(GL_TEXTURE_2D);
        GL_CheckErrors();
    }
#else
    if ( mipmap ) {""")
change("renderer/tr_image.c", "\n\t}\ndone:\n", "\n\t}\n#endif\ndone:\n")
# Persistent scratch buffers must preserve their previous allocation on OOM.
p=src/"renderer/tr_image.c"
s=p.read_bytes()
start=s.index(b"void *R_GetImageBuffer( int size, bufferMemType_t bufferType ) {")
end=s.index(b"\nvoid R_FreeImageBuffer",start)
s=s[:start]+b"""void *R_GetImageBuffer( int size, bufferMemType_t bufferType ) {
    if (size <= 0 || bufferType < 0 || bufferType >= BUFFER_MAX_TYPES)
        ri.Error(ERR_DROP,"Invalid image buffer request %d",size);
    if (!imageBufferPtr[bufferType] || size > imageBufferSize[bufferType]) {
        int capacity = size < R_IMAGE_BUFFER_SIZE ? R_IMAGE_BUFFER_SIZE : size;
        void *next = realloc(imageBufferPtr[bufferType],capacity);
        if (!next) ri.Error(ERR_DROP,"Image scratch allocation failed: %d bytes",capacity);
        imageBufferPtr[bufferType]=next;
        imageBufferSize[bufferType]=capacity;
    }
    return imageBufferPtr[bufferType];
}
"""+s[end:]
p.write_bytes(s)
change("renderer/tr_image.c", "if ( !imageBufferPtr[bufferType] ) {\n\t\t\treturn;", "if ( !imageBufferPtr[bufferType] ) {\n\t\t\tcontinue;")
change("renderer/tr_image.c", "image = tr.images[tr.numImages] = R_CacheImageAlloc( sizeof( image_t ) );", """image = R_CacheImageAlloc(sizeof(image_t));
    if (!image) ri.Error(ERR_DROP,"Image descriptor allocation failed for %s",name);
    memset(image,0,sizeof(*image));
    tr.images[tr.numImages]=image;""")
change("renderer/tr_image.c", "qglGenTextures( 1, &image->texnum );", """qglGenTextures( 1, &image->texnum );
    if (!image->texnum) ri.Error(ERR_DROP,"Texture handle allocation failed for %s",name);""")
 
# O014 observed a low pointer immediately after a shader-stage allocation
# following a renderer restart. Keep the original zone-backed shader cache.
# Report invalid allocator results before copying a stage into unmapped memory.
change("renderer/tr_shader.c", "newShader->stages[i] = R_CacheShaderAlloc( NULL, sizeof( stages[i] ) );", """newShader->stages[i] = R_CacheShaderAlloc( NULL, sizeof( stages[i] ) );
        if ((uintptr_t)newShader->stages[i] < 0x80000000u)
            ri.Error(ERR_DROP,"Invalid shader-stage allocation: %s stage %d pointer %p",shader.name,i,newShader->stages[i]);""")
change("qcommon/common.c", "memset( buf, 0, size );\n\n#ifdef HUNK_DEBUG", """if ((uintptr_t)buf < 0x80000000u)
        Com_Error(ERR_FATAL,"Invalid Hunk_Alloc pointer %p base %p bytes %d",buf,s_hunkData,size);
    memset( buf, 0, size );

#ifdef HUNK_DEBUG""")

# O015 exact ARM disassembly: low addresses 0x2e9c1c and 0x329c1c
# are offsetof(backEndData_t,commands) and offsetof(...,commands.used).
# The selected render buffer is NULL, not a failed shader-stage allocation.
# Vita has no renderer worker: make the single command/scene buffer invariant
# independent of r_smp changes and hunk resets.
change("renderer/tr_init.c", "void R_Init( void ) {", """#ifdef __PSP2__
/* Vita uses one hunk-backed renderer command buffer. */
#endif
void R_Init( void ) {""")
change("renderer/tr_init.c", "\tbackEndData[0] = ri.Hunk_Alloc( sizeof( *backEndData[0] ) + sizeof( srfPoly_t ) * max_polys + sizeof( polyVert_t ) * max_polyverts, h_low );", """#ifdef __PSP2__
    max_polys = MAX_POLYS;
    max_polyverts = MAX_POLYVERTS;
    backEndData[0] = ri.Hunk_Alloc(sizeof(*backEndData[0]), h_low);
    backEndData[1] = NULL;
    tr.smpFrame = 0;
    ri.Printf(PRINT_ALL,"VITA: single render buffer %p size %u\\n", (void*)backEndData[0],(unsigned)sizeof(*backEndData[0]));
#else
    backEndData[0] = ri.Hunk_Alloc( sizeof( *backEndData[0] ) + sizeof( srfPoly_t ) * max_polys + sizeof( polyVert_t ) * max_polyverts, h_low );""")
change("renderer/tr_init.c", "\t\tbackEndData[1] = NULL;\n\t}\n\tR_ToggleSmpFrame();", "\t\tbackEndData[1] = NULL;\n\t}\n#endif\n\tR_ToggleSmpFrame();")
change("renderer/tr_scene.c", "void R_ToggleSmpFrame( void ) {\n\tif ( r_smp->integer ) {", """void R_ToggleSmpFrame( void ) {
#ifdef __PSP2__
    tr.smpFrame = 0;
#else
    if ( r_smp->integer ) {""")
change("renderer/tr_scene.c", "\t\ttr.smpFrame = 0;\n\t}\n\n\tbackEndData[tr.smpFrame]->commands.used = 0;", """        tr.smpFrame = 0;
    }
#endif
#ifdef __PSP2__
    if (!backEndData[0]) ri.Error(ERR_FATAL,"VITA: render buffer lost at frame toggle");
#endif
    backEndData[tr.smpFrame]->commands.used = 0;""")
change("renderer/tr_cmds.c", "glConfig.smpActive = qfalse;\n\tif ( r_smp->integer ) {", """glConfig.smpActive = qfalse;
#ifdef __PSP2__
    tr.smpFrame = 0;
    return;
#endif
    if ( r_smp->integer ) {""")
p=src/"renderer/tr_cmds.c"
s=p.read_bytes()
old=b"cmdList = &backEndData[tr.smpFrame]->commands;"
if s.count(old)!=3: raise RuntimeError("Unexpected command buffer anchors")
s=s.replace(old,b"""#ifdef __PSP2__
    if (tr.smpFrame != 0 || !backEndData[0])
        ri.Error(ERR_FATAL,"VITA: lost render buffer frame=%d ptr=%p",tr.smpFrame,(void*)backEndData[0]);
#endif
    cmdList = &backEndData[tr.smpFrame]->commands;""")
p.write_bytes(s)
# Only inspect queued commands, never stale bytes from the previous frame.
change("renderer/tr_shader.c", "renderCommandList_t *cmdList = &backEndData[tr.smpFrame]->commands;\n\n\tif ( cmdList ) {", """renderCommandList_t *cmdList;
    if (tr.smpFrame < 0 || tr.smpFrame >= SMP_FRAMES || !backEndData[tr.smpFrame]) return;
    cmdList = &backEndData[tr.smpFrame]->commands;
    if (cmdList->used < 0 || cmdList->used > MAX_RENDER_COMMANDS)
        ri.Error(ERR_DROP,"Invalid render command size %d",cmdList->used);
    if (cmdList->used > 0) {""")
change("renderer/tr_shader.c", "const void *curCmd = cmdList->cmds;\n\n\t\twhile ( 1 ) {", """const void *curCmd = cmdList->cmds;
        const byte *end = cmdList->cmds + cmdList->used;
        while ((const byte *)curCmd + sizeof(int) <= end) {""")
change("renderer/tr_shader.c", "const drawSurfsCommand_t *ds_cmd =  (const drawSurfsCommand_t *)curCmd;\n\n\t\t\t\tfor", """const drawSurfsCommand_t *ds_cmd = (const drawSurfsCommand_t *)curCmd;
                if ((const byte *)curCmd + sizeof(*ds_cmd) > end ||
                    ds_cmd->numDrawSurfs < 0 || ds_cmd->numDrawSurfs > MAX_DRAWSURFS ||
                    (ds_cmd->numDrawSurfs && !ds_cmd->drawSurfs))
                    ri.Error(ERR_DROP,"Invalid draw surface command");
                for""")

# Enforce the native loader's real destination size at compile time.
change("qcommon/vm.c", "vm->dllHandle = Sys_LoadDll( module, vm->fqpath, &vm->entryPoint, VM_DllSyscall );", """#ifdef __PSP2__
        typedef char wet_fqpath_size_check[(sizeof(vm->fqpath)==MAX_QPATH+1)?1:-1];
#endif
        vm->dllHandle = Sys_LoadDll( module, vm->fqpath, &vm->entryPoint, VM_DllSyscall );""")
# Advance even when the command contains zero draw surfaces.
change("renderer/tr_shader.c", "\t\t\t\t\tcurCmd = (const void *)( ds_cmd + 1 );\n\t\t\t\t\tbreak;\n\t\t\t\t}\n\t\t\t}", "\t\t\t\t}\n                curCmd = (const void *)( ds_cmd + 1 );\n                break;\n\t\t\t}")

# O018 physical Vita core dump: LoadScriptMemory+0x5e executes
# vst1.64 {d16,d17},[r3:64] with r3=0x88cc2d04 (not 8-byte aligned).
# The original zone allocator and botlib's 4-byte ID prefix violate ARM
# alignment requirements. Preserve the original allocator semantics.
change("qcommon/common.c", "} memblock_t;", """#ifdef __PSP2__
} __attribute__((aligned(8))) memblock_t;
#else
} memblock_t;
#endif""")
change("qcommon/common.c", "size = ( size + 3 ) & ~3;     // align to 32 bit boundary", """#ifdef __PSP2__
    size = (size + 7) & ~7;
#else
    size = ( size + 3 ) & ~3;
#endif""")
change("qcommon/common.c", "size = ( ( size + 3 ) & ~3 ) + sizeof( hunkHeader_t );", """#ifdef __PSP2__
    size = ((size + 7) & ~7) + sizeof(hunkHeader_t);
#else
    size = ( ( size + 3 ) & ~3 ) + sizeof( hunkHeader_t );
#endif""")
# Botlib's release-mode allocation header must retain alignment on both
# zone and hunk paths, and FreeMemory must subtract the identical header.
p=src/"botlib/l_memory.c"
s=p.read_bytes()
old=b"sizeof( unsigned long int )"
if s.count(old)!=5: raise RuntimeError("Unexpected botlib memory header count")
s=s.replace(old,b"WET_BOT_HEADER")
anchor=b"#define HUNK_ID     0x87654321l"
if s.count(anchor)!=1: raise RuntimeError("Unexpected botlib header anchor")
s=s.replace(anchor,anchor+b"\n#ifdef __PSP2__\n#define WET_BOT_HEADER 8u\n#else\n#define WET_BOT_HEADER sizeof(unsigned long int)\n#endif")
p.write_bytes(s)
# The original renderer reports a separate 16-byte alignment warning.
for decl in ("vec4hack_t tess_xyz[SHADER_MAX_VERTEXES]", "vec4hack_t tess_normal[SHADER_MAX_VERTEXES]", "vec2hack_t tess_texCoords0[SHADER_MAX_VERTEXES]", "vec2hack_t tess_texCoords1[SHADER_MAX_VERTEXES]", "glIndex_t tess_indexes[SHADER_MAX_INDEXES]", "color4ubhack_t tess_vertexColors[SHADER_MAX_VERTEXES]"):
    change("renderer/tr_init.c",decl+";",decl+" __attribute__((aligned(16)));")
# Check real returned addresses before a future misaligned NEON access.
change("botlib/l_script.c", "script = (script_t *) buffer;\n\tmemset( script, 0, sizeof( script_t ) );\n\tstrcpy( script->filename, name );", """script = (script_t *) buffer;
#ifdef __PSP2__
    if (!script || ((uintptr_t)script & 7u))
        Com_Error(ERR_FATAL,"VITA: misaligned script allocation %p",(void*)script);
#endif
    memset( script, 0, sizeof( script_t ) );
    strcpy( script->filename, name );""")

# O019: physical console O018 last completed sliderBar registration.
# Avoid I/O for each cvar, key binding, or image operation; keep paired
# shader and parser entry/exit markers and original UI functionality.
for file in ("renderer/tr_image.c","renderer/tr_shader.c"):
    p=src/file
    lines=p.read_bytes().splitlines(keepends=True)
    # Remove only diagnostic printf statements, not any graphics operations.
    markers=(b"VITA: image load ",b"VITA: image load returned ",b"VITA: image create ",b"VITA: image created ",b"VITA: base texture upload ")
    p.write_bytes(b"".join(line for line in lines if not (b"ri.Printf(PRINT_ALL," in line and any(m in line for m in markers))))
change("ui/ui_main.c", "\tAssetCache();", """#ifdef __PSP2__
    trap_Print("VITA: AssetCache begin\\n");
#endif
    AssetCache();
#ifdef __PSP2__
    trap_Print("VITA: AssetCache done\\n");
#endif""")
change("ui/ui_main.c", "uiInfo.uiDC.Assets.sliderThumb = trap_R_RegisterShaderNoMip( ASSET_SLIDER_THUMB );", """#ifdef __PSP2__
    trap_Print("VITA: sliderThumb begin\\n");
#endif
    uiInfo.uiDC.Assets.sliderThumb = trap_R_RegisterShaderNoMip( ASSET_SLIDER_THUMB );
#ifdef __PSP2__
    trap_Print("VITA: sliderThumb done\\n");
#endif""")
change("ui/ui_main.c", "UI_LoadMenus( \"ui/menus.txt\", qfalse );", """#ifdef __PSP2__
    trap_Print("VITA: original menus begin\\n");
#endif
    UI_LoadMenus( "ui/menus.txt", qfalse );
#ifdef __PSP2__
    trap_Print("VITA: original menus done\\n");
#endif""")

# O020: reuse Legacy hardware input/IME bridge while keeping original game UI.
change("client/cl_input.c", "void CL_MouseEvent( int dx, int dy, int time ) {", """void CL_MouseEvent( int dx, int dy, int time ) {
#ifdef __PSP2__
    if (dx <= -10000 && dx >= -20000 && dy >= 0 && dy <= 10000) {
        if ((cls.keyCatchers & KEYCATCH_UI) && uivm)
            VM_Call(uivm, UI_MOUSE_EVENT, dx, dy);
        return;
    }
#endif""")
change("ui/ui_main.c", "void _UI_MouseEvent( int dx, int dy ) {", """void _UI_MouseEvent( int dx, int dy ) {
#ifdef __PSP2__
    if (dx <= -10000 && dx >= -20000 && dy >= 0 && dy <= 10000) {
        uiInfo.uiDC.cursorx = SCREEN_WIDTH * (-10000-dx) / 10000;
        uiInfo.uiDC.cursory = SCREEN_HEIGHT * dy / 10000;
        if (Menu_Count() > 0) Display_MouseMove(NULL,uiInfo.uiDC.cursorx,uiInfo.uiDC.cursory);
        return;
    }
#endif""")
# Native keyboard is launched only for the existing edit-field activation
# paths. Leave original UI editing available when the dialog cannot open.
change("ui/ui_shared.c", "void Script_Abort( itemDef_t *item, qboolean *bAbort, char **args ) {", """void Script_Abort( itemDef_t *item, qboolean *bAbort, char **args ) {""")
p=src/"ui/ui_shared.c"
s=p.read_bytes()
anchor=b"g_editingField = qtrue;"
if s.count(anchor)!=3: raise RuntimeError("Unexpected original edit-field activation count")
# Bridge defined before first use, with the original field's byte limit.
first=s.index(b"void Script_")
helper=b"""#ifdef __PSP2__
extern int VitaIMEOpen(const char *,const char *,int,int);
static qboolean WetOpenEditField(itemDef_t *field) {
    char initial[1024];
    editFieldDef_t *edit;
    if (!field || !field->cvar || !*field->cvar) return qfalse;
    edit=(editFieldDef_t*)field->typeData;
    DC->getCVarString(field->cvar,initial,sizeof(initial));
    return VitaIMEOpen(field->cvar,initial,edit ? edit->maxChars : 0,field->type==ITEM_TYPE_NUMERICFIELD) ? qtrue : qfalse;
}
#endif
"""
# Place helper after DC declaration, before script functions.
s=s[:first]+helper+s[first:]
for field in (b"editItem",b"item"):
    a=b"g_editingField = qtrue;\n"+(b"\t\t\t" if field==b"editItem" else b"\t\t\t\t")+b"g_editItem = "+field+b";"
    # whitespace differs between pointer and Enter paths; use regex.
import re
s,n=re.subn(rb"g_editingField = qtrue;\s+g_editItem = (editItem|item);",lambda m: b"""#ifdef __PSP2__
                    if (WetOpenEditField("""+m.group(1)+b""")) { g_editingField=qfalse; g_editItem=NULL; return; }
#endif
                    """+m.group(0),s)
if n!=3: raise RuntimeError("Unexpected edit field activation anchors")
p.write_bytes(s)
# Keep startup timing checkpoints but disable per-resource diagnostics
# except the narrowly targeted slider trace.
p=src/"client/cl_ui.c"
s=p.read_bytes()
s=s.replace(b'Com_Printf("VITA: UI shader %s\\n",name);',b'if (Cvar_VariableIntegerValue("developer")) Com_Printf("VITA: UI shader %s\\n",name);')
s=s.replace(b'Com_Printf("VITA: UI shader done %d\\n",result);',b'if (Cvar_VariableIntegerValue("developer")) Com_Printf("VITA: UI shader done %d\\n",result);')
p.write_bytes(s)

# O021: expose real Vita key labels from the Legacy port. Preserve AUX aliases
# for existing original configs; names precede AUX names in the lookup table.
p=src/"client/cl_keys.c"
s=p.read_bytes()
anchor=b'{"AUX1", K_AUX1},'
if s.count(anchor)<1: raise RuntimeError("Missing original AUX key names")
labels=b"""{"CROSS", K_MOUSE1},
    {"CIRCLE", K_AUX2},
    {"SQUARE", K_AUX3},
    {"TRIANGLE", K_AUX4},
    {"LTRIGGER", K_AUX5},
    {"RTRIGGER", K_AUX6},
    {"LANALOG_LEFT", K_AUX7},
    {"LANALOG_RIGHT", K_AUX8},
    {"LANALOG_UP", K_AUX9},
    {"LANALOG_DOWN", K_AUX10},
    """
p.write_bytes(s.replace(anchor,labels+anchor))
# A protocol-84 master list is shared by original and Legacy engines.
# Record eligibility from the actual infoResponse. Never spoof PB or versions.
change("client/client.h", "char gameName[MAX_NAME_LENGTH];         // Arnout", """char gameName[MAX_NAME_LENGTH];         // Arnout
#ifdef __PSP2__
    qboolean vitaOriginalVerified;
#endif""")
change("client/cl_main.c", "static void CL_SetServerInfo( serverInfo_t *server, const char *info, int ping ) {", """#ifdef __PSP2__
static qboolean WetOriginalServerInfo(const char *info) {
    const char *v;
    if (!info || atoi(Info_ValueForKey(info,"protocol")) != PROTOCOL_VERSION) return qfalse;
    if (Q_stricmp(Info_ValueForKey(info,"gamename"),GAMENAME_STRING)) return qfalse;
    v=Info_ValueForKey(info,"game");
    // Native static modules currently implement only original etmain.
    if (*v && Q_stricmp(v,"etmain")) return qfalse;
    v=Info_ValueForKey(info,"version");
    // Original retail getinfo normally omits version; Legacy advertises it.
    if (*v && Q_stricmpn(v,"ET 2.60",7)) return qfalse;
    if (atoi(Info_ValueForKey(info,"punkbuster"))) return qfalse;
    return qtrue;
}
#endif
static void CL_SetServerInfo( serverInfo_t *server, const char *info, int ping ) {""")
change("client/cl_main.c", "server->clients = atoi( Info_ValueForKey( info, \"clients\" ) );", """#ifdef __PSP2__
            server->vitaOriginalVerified = WetOriginalServerInfo(info);
#endif
            server->clients = atoi( Info_ValueForKey( info, "clients" ) );""")
# Local responses must populate the same fields instead of relying on a
# subsequent ping. Preserve original protocol/game checks and ping handling.
change("client/cl_main.c", "cls.localServers[i].gameName[0] = '\\0';           // Arnout", """cls.localServers[i].gameName[0] = '\\0';           // Arnout
#ifdef __PSP2__
    CL_SetServerInfo(&cls.localServers[i], infoString, -1);
#endif""")
change("client/cl_ui.c", 'Info_SetValueForKey( info, "gamename", server->gameName );', """#ifdef __PSP2__
        Info_SetValueForKey(info,"vitaOriginalVerified",server->vitaOriginalVerified ? "1" : "0");
#endif
        Info_SetValueForKey( info, "gamename", server->gameName );""")
# Reject even cached favorites until a new response verifies their identity.
change("client/cl_ui.c", "FS_Read( &cls.favoriteServers, sizeof( cls.favoriteServers ), fileIn );", """FS_Read( &cls.favoriteServers, sizeof( cls.favoriteServers ), fileIn );
#ifdef __PSP2__
            for(int i=0;i<MAX_GLOBAL_SERVERS;++i) cls.globalServers[i].vitaOriginalVerified=qfalse;
            for(int i=0;i<MAX_OTHER_SERVERS;++i) cls.favoriteServers[i].vitaOriginalVerified=qfalse;
#endif""")
change("ui/ui_main.c", "trap_LAN_GetServerInfo( ui_netSource.integer, i, info, MAX_STRING_CHARS );\n\n\t\t\tclients =", """trap_LAN_GetServerInfo( ui_netSource.integer, i, info, MAX_STRING_CHARS );
#ifdef __PSP2__
            if (!atoi(Info_ValueForKey(info,"vitaOriginalVerified"))) {
                // Keep pending favorites visible to the ping scheduler.
                if (ping > 0) trap_LAN_MarkServerVisible(ui_netSource.integer,i,qfalse);
                continue;
            }
#endif
            clients =""")
# Original GPL PB syscalls are no-ops. Explicitly report unavailability rather
# than claiming PB protection or participating in its authentication.
change("client/cl_ui.c", "case UI_SET_PBCLSTATUS:\n\t\treturn 0;", """case UI_SET_PBCLSTATUS:
#ifdef __PSP2__
        Cvar_Set("cl_punkbuster","0");
        Com_Printf("PunkBuster is unavailable on PS Vita. Use servers without PunkBuster.\\n");
#endif
        return 0;""")
change("client/cl_ui.c", "case UI_SET_PBSVSTATUS:\n\t\treturn 0;", """case UI_SET_PBSVSTATUS:
#ifdef __PSP2__
        Cvar_Set("sv_punkbuster","0");
#endif
        return 0;""")

# X physically emits K_MOUSE1 in gameplay (same as B017). Show CROSS in
# the binding UI and accept old names without leaving a dead AUX1 binding.
change("client/cl_keys.c", "static char tinystr[5];\n\tint i, j;", """static char tinystr[5];
    int i, j;
#ifdef __PSP2__
    if(keynum==K_MOUSE1) return "CROSS";
#endif""")
