#!/usr/bin/env python3
"""Patch a disposable copy of the pinned original GPL source."""
from pathlib import Path
import shutil
root=Path(__file__).resolve().parents[1]
src=root/"out"/"source"
if src.exists(): shutil.rmtree(src)
shutil.copytree(root/"upstream"/"src",src)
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
