#!/usr/bin/env python3
"""Compile original GPL sources to ARM objects; deliberately no VPK publication."""
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import os, re, subprocess, sys
root=Path(__file__).resolve().parents[1]
up=root/"upstream"
src=root/"out"/"source"
out=root/"out"
rev="40342a9e3690cb5b627a433d4d5cbf30e3c57698"
assert subprocess.check_output(["git","-C",str(up),"rev-parse","HEAD"],text=True).strip()==rev
assert not subprocess.check_output(["git","-C",str(up),"status","--porcelain"],text=True).strip()
(out/"logs").mkdir(parents=True,exist_ok=True)
subprocess.run([sys.executable,str(root/"tools/apply-original-vita.py")],check=True)
def project_sources(project):
    p=src/project
    content=p.read_text(encoding="cp1252")
    files=[]
    for name in re.findall(r'RelativePath="([^"]+\.c)"',content,re.I):
        f=(p.parent/name.replace(chr(92),"/")).resolve()
        if f.name=="bg_lib.c" and not f.exists(): continue # QVM-only file absent from GPL release
        if not f.is_file(): raise FileNotFoundError(f)
        if f not in files: files.append(f)
    if not files: raise RuntimeError(project)
    return files
groups={
 "cgame":(project_sources("cgame/cgame.vcproj"),["-DCGAMEDLL"]),
 "qagame":(project_sources("game/game.vcproj"),["-DGAMEDLL"]),
 "ui":(project_sources("ui/ui.vcproj"),[]),
 "engine-core":(sorted((src/"client").glob("*.c"))+sorted((src/"server").glob("*.c"))+
                [p for p in sorted((src/"qcommon").glob("*.c")) if p.name not in {"vm_x86.c","dl_main.c","dl_main_stubs.c"}]+
                [src/"game/q_math.c",src/"game/q_shared.c"],["-DDLL_ONLY"]),
 "renderer":([p for p in project_sources("renderer/renderer.vcproj") if p.parent.name in {"renderer","jpeg-6"}],[]),
 "botlib":([p for p in sorted((src/"botlib").glob("*.c")) if p.name!="botlib_stub.c"],["-DBOTLIB"]),
 "splines":(sorted((src/"splines").glob("*.cpp")),[]),
 "platform":(sorted((root/"vita").glob("*.c")),[])
}
cc=os.environ.get("CC","arm-vita-eabi-gcc")
flags=["-std=gnu99","-D__PSP2__","-DNDEBUG","-mcpu=cortex-a9","-mfpu=neon",
       "-mfloat-abi=hard","-O2","-fcommon","-fno-short-enums","-fsigned-char",
       "-ffunction-sections","-fdata-sections","-Wno-error=implicit-function-declaration",
       "-Wno-error=incompatible-pointer-types","-include",str(root/"vita/arm_config.h"),"-I"+str(src)]
def run(task):
    group,p,extra=task
    relative=p.relative_to(root)
    obj=out/group/relative.with_suffix(".o")
    obj.parent.mkdir(parents=True,exist_ok=True)
    compiler=cc if p.suffix==".c" else "arm-vita-eabi-g++"
    unitflags=flags if p.suffix==".c" else [a for a in flags if a!="-std=gnu99"]+["-std=gnu++11","-fpermissive","-fno-exceptions"]
    cmd=[compiler,*unitflags,*extra,"-c",str(p),"-o",str(obj)]
    proc=subprocess.run(cmd,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True,errors="replace")
    log=out/"logs"/(group+"-"+str(relative).replace("/","_")+".log")
    log.write_text(" ".join(cmd)+"\n"+proc.stdout)
    print(f"{group}: {relative}: {'OK' if proc.returncode==0 else 'FAIL'}",flush=True)
    if proc.returncode: print(proc.stdout[-6000:],flush=True)
    return group,obj,proc.returncode
tasks=[(group,p,extra) for group,(paths,extra) in groups.items() for p in paths]
with ThreadPoolExecutor(max_workers=4) as pool: results=list(pool.map(run,tasks))
failed=sum(code!=0 for _,_,code in results)
for group in groups:
    objs=[str(obj) for g,obj,code in results if g==group and code==0]
    if objs:
        with (out/"logs"/(group+"-size.txt")).open("w") as f:
            subprocess.run(["arm-vita-eabi-size",*objs],stdout=f,check=True)
print(f"Original ARM compile inventory: {len(results)-failed}/{len(results)} units compiled.")
if failed: sys.exit(1)
def checked(cmd):
    print(" ".join(map(str,cmd)),flush=True)
    subprocess.run([str(x) for x in cmd],check=True)
native=[]
for group in ("ui","cgame","qagame"):
    objs=[obj for g,obj,code in results if g==group]
    raw=out/(group+".raw.o")
    namespaced=out/(group+".native.o")
    checked(["arm-vita-eabi-ld","-r","-o",raw,*objs])
    symbols=subprocess.check_output(["arm-vita-eabi-nm","-g","--defined-only",str(raw)],text=True)
    mapping=out/(group+".map")
    mapping.write_text("".join(f"{p[-1]} wet_{group}_{p[-1]}\n" for line in symbols.splitlines() if len(p:=line.split())==3))
    checked(["arm-vita-eabi-objcopy","--redefine-syms="+str(mapping),raw,namespaced])
    native.append(namespaced)
engine=[obj for g,obj,code in results if g not in ("ui","cgame","qagame")]
elf=out/"Original-ET.elf"
checked(["arm-vita-eabi-g++","-mcpu=cortex-a9","-mfpu=neon","-mfloat-abi=hard","-Wl,-q","-o",elf,*engine,*native,
         "-Wl,--start-group","-lvitaGL","-lvitashark","-lSceShaccCgExt","-lcurl","-lssl","-lcrypto","-lzstd","-lz","-lmathneon","-lm","-lc","-lstdc++","-lpthread",
         "-lSceDisplay_stub","-lSceGxm_stub","-lSceCtrl_stub","-lSceTouch_stub","-lSceAudio_stub","-lSceSysmodule_stub","-lSceNet_stub","-lSceNetCtl_stub","-lScePower_stub","-lSceAppMgr_stub","-lSceAppUtil_stub","-lSceLibKernel_stub","-lSceIofilemgr_stub","-lSceSysmem_stub","-lSceCommonDialog_stub","-lSceShaccCg_stub","-lSceKernelDmacMgr_stub","-ltaihen_stub","-Wl,--end-group"])
checked(["arm-vita-eabi-size",elf])
with (out/"logs"/"elf-symbols.txt").open("w") as sym:
    subprocess.run(["arm-vita-eabi-nm","-n","-S",str(elf)],stdout=sym,check=True)
checked(["vita-elf-create",elf,out/"Original-ET.velf"])
checked(["vita-make-fself","-s",out/"Original-ET.velf",out/"eboot.bin"])
checked(["vita-mksfoex","-s","TITLE_ID=WFET00001","-s","APP_VER=00.21","-d","ATTRIBUTE2=12","Wolfenstein Enemy Territory",out/"param.sfo"])
checked(["vita-pack-vpk","-s",out/"param.sfo","-b",out/"eboot.bin",out/"Original-ET.vpk"])
checked(["unzip","-t",out/"Original-ET.vpk"])
print("INTERNAL CANDIDATE ONLY: gameplay not yet validated.")

