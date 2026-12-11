#!/usr/bin/env bash
set -euo pipefail
VPK="$(realpath "$1")"
ROOT="$(realpath lab)"
mkdir -p "$ROOT/evidence" "$ROOT/download" "$ROOT/home"
E="$ROOT/evidence"
export HOME="$ROOT/home"
export XDG_DATA_HOME="$HOME/.local/share" XDG_CONFIG_HOME="$HOME/.config" XDG_CACHE_HOME="$HOME/.cache"
export LIBGL_ALWAYS_SOFTWARE=1 QT_X11_NO_MITSHM=1 SDL_AUDIODRIVER=dummy
export GALLIUM_DRIVER=llvmpipe
export __GLX_VENDOR_LIBRARY_NAME=mesa
if [[ -d /usr/lib/x86_64-linux-gnu/dri ]]; then export LIBGL_DRIVERS_PATH=/usr/lib/x86_64-linux-gnu/dri; elif [[ -d /usr/lib/dri ]]; then export LIBGL_DRIVERS_PATH=/usr/lib/dri; fi
LVP="$(find /usr/share/vulkan/icd.d -name "lvp_icd*.json" -print -quit)"
if [[ -n "$LVP" ]]; then export VK_ICD_FILENAMES="$LVP"; fi
export DISPLAY=:98
Xvfb "$DISPLAY" -screen 0 1280x800x24 +extension GLX -ac -nolisten tcp -noreset > "$E/xvfb.log" 2>&1 &
XVFB_PID=$!
EMU_PID=""
cleanup() {
  if [[ -n "$EMU_PID" ]]; then kill "$EMU_PID" 2>/dev/null || true; fi
  if [[ -n "${FS:-}" && -d "$FS/ux0/data/ETLegacy" ]]; then
    find "$FS/ux0/data/ETLegacy" -maxdepth 1 -type f -name '*.log' -exec cp {} "$E/" \;
  fi
  find "$HOME" "$ROOT/download" -type f -iname '*vita3k*.log' -exec cp {} "$E/" \; 2>/dev/null || true
  kill "$XVFB_PID" 2>/dev/null || true
  for f in "$E/firmware.log" "$E/emulator-glx.log" "$E/emulator-console.log" "$E/boot-b026.log" "$E/engine-b026.log" "$E/result.txt"; do
    if [[ -f "$f" ]]; then echo "=== $(basename "$f") ==="; tail -100 "$f"; fi
  done
}
trap cleanup EXIT
for i in $(seq 1 30); do
  if xdpyinfo >/dev/null 2>&1; then break; fi
  kill -0 "$XVFB_PID" || { cat "$E/xvfb.log"; exit 1; }
  sleep 1
done
xdpyinfo > "$E/xdpyinfo.txt"
glxinfo -B | tee "$E/glxinfo.txt"
vulkaninfo --summary > "$E/vulkaninfo.txt" 2>&1 || true
cd "$ROOT/download"
curl -fL --retry 3 https://github.com/Vita3K/Vita3K/releases/download/continuous/ubuntu-latest.zip -o native.zip
sha256sum native.zip > "$E/emulator.sha256"
unzip -qo native.zip -d native
find native -maxdepth 3 -type f > "$E/native-layout.txt"
EMU="$(find "$ROOT/download/native" -type f \( -name Vita3K -o -name vita3k \) -print -quit)"
test -n "$EMU"
chmod +x "$EMU"
ldd "$EMU" | tee "$E/ldd.txt"

"$EMU" --version > "$E/version.txt" 2>&1
curl -fL --retry 3 'http://dmx01.psv.update.playstation.net/update/psv/image/2022_0209/rel_f2c7b12fe85496ec88a0391b514d6e3b/PSVUPDAT.PUP' -o PSVUPDAT.PUP
echo '6ef6dc8da6db026f28647713e473486d770087a605c52a8d751bfca7478386cf  PSVUPDAT.PUP' | sha256sum -c -
timeout 180 "$EMU" --firmware "$ROOT/download/PSVUPDAT.PUP" > "$E/firmware.log" 2>&1
FS="$(find "$HOME" "$ROOT/download/native" -type d -name vs0 -print -quit)"
test -n "$FS"
FS="$(dirname "$FS")"
printf '%s\n' "$FS" > "$E/vita-fs-path.txt"
mkdir -p "$FS/ux0/app/WETLEGACY" "$FS/ux0/data/ETLegacy/etmain" "$FS/ur0/data/external"
unzip -qo "$VPK" -d "$FS/ux0/app/WETLEGACY"
# Runtime compiler: test environment only, not part of build or evidence artifact.
curl -fL --retry 3 https://raw.githubusercontent.com/AnimMouse/SceShaccCg/main/libshacccg.suprx -o libshacccg.suprx
echo '188adb8c34c3983d63244c32d981fd7b518a8dcfd200f5886233fface6b5fa40  libshacccg.suprx' | sha256sum -c -
cp libshacccg.suprx "$FS/ur0/data/libshacccg.suprx"
cp libshacccg.suprx "$FS/ur0/data/external/libshacccg.suprx"
curl -fL --retry 3 'https://cdn.splashdamage.com/downloads/games/wet/et260b.x86_full.zip' -o et.zip
mkdir -p et
unzip -qo et.zip -d et
if ! find et -name pak0.pk3 -print -quit | grep -q .; then
  installer="$(find et -name '*.run' -print -quit)"
  test -n "$installer"
  mkdir -p "$ROOT/download/et/extracted"
  sh "$installer" --noexec --target "$ROOT/download/et/extracted"
fi
for pak in pak0.pk3 pak1.pk3 pak2.pk3; do
  src="$(find et -type f -name "$pak" -print -quit)"
  test -n "$src"
  cp "$src" "$FS/ux0/data/ETLegacy/etmain/$pak"
done
# Optional test fixture: reproduce the normal startup of an existing profile.
if [[ "${ET_LAB_PROFILE:-0}" == 1 ]]; then
  PROFILE="$FS/ux0/data/ETLegacy/home/legacyvita/profiles/VitaLab"
  mkdir -p "$PROFILE"
  printf '"VitaLab"\n' > "$PROFILE/profile.dat"
  printf '"VitaLab"\n' > "$PROFILE/../defaultprofile.dat"
  printf 'seta name "VitaLab"\nseta r_mode "3"\nseta r_fullscreen "1"\nseta com_hunkMegs "64"\nseta r_picmip "0"\nseta r_textureMode "GL_LINEAR_MIPMAP_LINEAR"\n' > "$PROFILE/etconfig.cfg"
fi
DATA="$FS/ux0/data/ETLegacy"
printf 'old build\n' > "$DATA/boot-b001.log"
printf 'previous boot\n' > "$DATA/boot-b025.log"
printf 'previous engine\n' > "$DATA/engine-b025.log"
printf 'obsolete UI\n' > "$DATA/etmain/ui.mp.arm.suprx"
printf 'keep custom log\n' > "$DATA/custom.log"
mkdir -p "$DATA/jaymod"
printf 'keep download\n' > "$DATA/jaymod/test.pk3"
sha256sum "$DATA/etmain/pak0.pk3" "$DATA/etmain/pak1.pk3" "$DATA/etmain/pak2.pk3" "$DATA/custom.log" "$DATA/jaymod/test.pk3" > "$E/protected-files.sha256"
# One-shot local match via normal engine commands in the exact candidate VPK.
case "${ET_LAB_CASE:-battery}" in
  battery) touch "$DATA/vita3k-match.test"; EXPECTED='LAB: local battery match requested';;
  radar-local) printf 'radar-local' > "$DATA/vita3k-match.test"; EXPECTED='LAB: local radar non-pure match requested';;
  *) exit 2;;
esac
sha256sum "$VPK" > "$E/candidate.sha256"
# Launch installed application, without changing its executable or bypassing checks.
"$EMU" --frontend sdl -r WETLEGACY -B OpenGL -l 1 > "$E/emulator-console.log" 2>&1 &
EMU_PID=$!
sleep 4
if ! kill -0 "$EMU_PID" 2>/dev/null; then
  mv "$E/emulator-console.log" "$E/emulator-glx.log"
  SDL_VIDEO_X11_FORCE_EGL=1 "$EMU" --frontend sdl -r WETLEGACY -B OpenGL -l 1 > "$E/emulator-console.log" 2>&1 &
  EMU_PID=$!
fi
BOOT="$FS/ux0/data/ETLegacy/boot-b026.log"
for sec in $(seq 1 420); do
  if (( sec % 30 == 0 )); then
    import -window root "$E/screen-$sec.png" || true
  fi
  if [[ -f "$DATA/engine-b026.log" ]] && grep -q 'ERROR: Failed to locate cgame.mp.arm.suprx' "$DATA/engine-b026.log"; then
    echo 'FAIL: cgame packaging regression' | tee "$E/result.txt"
    exit 1
  fi
  if ! kill -0 "$EMU_PID" 2>/dev/null; then
    echo "FAIL: emulator exited before gameplay verification" | tee "$E/result.txt"
    exit 1
  fi
  if [[ -f "$BOOT" ]] && grep -q 'CG_INIT returned' "$BOOT" &&
     grep -q "$EXPECTED" "$BOOT" &&
     [[ "$(grep -c 'GAMEPLAY: spawned player, advancing snapshots and active draws for 10 seconds' "$BOOT" || true)" -ge 2 ]]; then
    grep -q 'cleanup complete' "$BOOT"
    test ! -e "$DATA/boot-b001.log"
    test ! -e "$DATA/etmain/ui.mp.arm.suprx"
    grep -qx 'previous boot' "$DATA/boot-b026-prev.log"
    grep -qx 'previous engine' "$DATA/engine-b026-prev.log"
    sha256sum -c "$E/protected-files.sha256" | tee "$E/cleanup-result.txt"
    import -window root "$E/gameplay-first.png"
    sleep 10
    kill -0 "$EMU_PID"
    import -window root "$E/gameplay-second.png"
    [[ "$(grep -c 'GAMEPLAY: spawned player, advancing snapshots and active draws for 10 seconds' "$BOOT" || true)" -ge 3 ]]
    # Detect a blank/uniform framebuffer; screenshots also require human review.
    for shot in "$E/gameplay-first.png" "$E/gameplay-second.png"; do
      colors="$(magick "$shot" -resize 320x200 -format '%k' info:)"
      test "$colors" -gt 100
    done
    echo "PASS: local ${ET_LAB_CASE:-battery}, spawned player, advancing snapshots and completed active draws for 30 seconds; screenshot review required before delivery." | tee "$E/result.txt"
    exit 0
  fi
  sleep 1
done
echo "FAIL: local match not validated within test window" | tee "$E/result.txt"
exit 1
