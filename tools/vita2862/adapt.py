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
p=pathlib.Path("tools/vita2862/build-version.py")
p.write_text(r'''import datetime, hashlib, pathlib, subprocess
sha=subprocess.check_output(["git","rev-parse","HEAD"],text=True).strip()
uid=hashlib.sha256(("EnemyTerritoryVita:"+sha).encode()).hexdigest()
header=pathlib.Path("include/version_generated.h")
header.parent.mkdir(exist_ok=True)
header.write_text("#ifndef INCLUDE_VERSION_GENERATED_H\\n#define INCLUDE_VERSION_GENERATED_H\\n"
  '#define ETL_BUILD_VERSION "2.86.2-vita-'+sha[:12]+'"\\n'
  '#define ETL_BUILD_VERSION_SHORT "2.86.2-vita"\\n'
  '#define ETL_BUILD_VERSION_INT 286020001\\n'
  '#define ETL_BUILD_PRODUCT_VERSION 2,86,2,1\\n'
  '#define ETL_BUILD_PRODUCT_VERSION_STR "2.86.2.1"\\n'
  '#define ETL_BUILD_TIME "'+datetime.datetime.now(datetime.timezone.utc).isoformat()+'"\\n'
  '#define ETL_BUILD_FEATURES "vita, experimental"\\n'
  '#define ETL_BUILD_VERSION_ID "'+uid+'"\\n#endif\\n')
''')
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
import py_compile
py_compile.compile("tools/vita2862/build-version.py", cfile="/tmp/vita-build-version.pyc", doraise=True)
print("Imported",len(applied),"Vita hunks; pending",len(rejected),"reconciliation; skipped",len(skipped),"nonplatform hunks.")
