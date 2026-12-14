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
  for f in "$E/firmware.log" "$E/emulator-glx.log" "$E/emulator-console.log" "$E/boot-b033.log" "$E/engine-b033.log" "$E/result.txt"; do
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
# Fixed firmware digest from the passing B026 smoke test; independent of the build number.
sha256sum PSVUPDAT.PUP | tee "$E/firmware.sha256"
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
  PROFILE="$FS/ux0/data/ETLegacy/home/legacy/profiles/VitaLab"
  mkdir -p "$PROFILE"
  printf '"VitaLab"\n' > "$PROFILE/profile.dat"
  printf '"VitaLab"\n' > "$PROFILE/../defaultprofile.dat"
  printf 'seta name "VitaLab"\nseta r_mode "3"\nseta r_fullscreen "1"\nseta com_hunkMegs "64"\nseta r_picmip "1"\nseta r_textureMode "GL_LINEAR"\n' > "$PROFILE/etconfig.cfg"
fi
DATA="$FS/ux0/data/ETLegacy"
printf 'old build\n' > "$DATA/boot-b001.log"
printf 'previous boot\n' > "$DATA/boot-b032.log"
printf 'previous engine\n' > "$DATA/engine-b032.log"
printf 'obsolete UI\n' > "$DATA/etmain/ui.mp.arm.suprx"
printf 'keep custom log\n' > "$DATA/custom.log"
mkdir -p "$DATA/jaymod"
printf 'keep download\n' > "$DATA/jaymod/test.pk3"
sha256sum "$DATA/etmain/pak0.pk3" "$DATA/etmain/pak1.pk3" "$DATA/etmain/pak2.pk3" "$DATA/custom.log" "$DATA/jaymod/test.pk3" > "$E/protected-files.sha256"
# One-shot local match via normal engine commands in the exact candidate VPK.
CASE="${ET_LAB_CASE:-battery}"
case "$CASE" in
  boot) ;;
  menu|ime|battery|radar|goldrush|radar-pure|reconnect|all) printf '%s' "$CASE" > "$DATA/vita3k-match.test";;
  soak) printf 'soak' > "$DATA/vita3k-match.test";;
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
BOOT="$FS/ux0/data/ETLegacy/boot-b033.log"
ENGINE="$DATA/engine-b033.log"
limit=600
[[ "$CASE" != soak ]] || limit=1000
[[ "$CASE" != all ]] || limit=3000
windows=3
[[ "$CASE" != soak ]] || windows=18
[[ "$CASE" != reconnect ]] || windows=6
for sec in $(seq 1 "$limit"); do
  if (( sec % 30 == 0 )); then import -window root "$E/screen-$sec.png" || true; fi
  if ! kill -0 "$EMU_PID" 2>/dev/null; then echo 'FAIL: emulator exited' | tee "$E/result.txt"; exit 1; fi
  if [[ -f "$ENGINE" ]] && grep -Eiq 'ERROR:|Hunk_Alloc failed|invalid PK3|Failed to locate cgame|Vita texture memory exhausted' "$ENGINE"; then
    echo 'FAIL: engine error' | tee "$E/result.txt"; exit 1
  fi
  [[ -f "$BOOT" ]] || { sleep 1; continue; }
  if [[ "$CASE" == boot ]]; then
    if grep -q 'UI_INIT_OK' "$BOOT" && grep -q 'frame heartbeat frames=600 ' "$BOOT"; then
      sha256sum -c "$E/protected-files.sha256" > "$E/cleanup-result.txt"
      test ! -e "$DATA/boot-b001.log"
      test ! -e "$DATA/etmain/ui.mp.arm.suprx"
      grep -qx 'previous boot' "$DATA/boot-b033-prev.log"
      grep -qx 'previous engine' "$DATA/engine-b033-prev.log"
      import -window root "$E/menu.png"
      echo 'PASS: menu boot, 600 frames, protected files and cleanup' | tee "$E/result.txt"; exit 0
    fi
  elif [[ "$CASE" == all ]]; then
    REPORT="$DATA/laboratory-b033.log"
    if [[ -f "$REPORT" ]] && grep -q 'AUTO FAIL:' "$REPORT"; then
      cp "$REPORT" "$E/"; echo 'FAIL: sequential device suite' | tee "$E/result.txt"; exit 1
    fi
    if [[ -f "$REPORT" ]] && grep -q 'AUTO PASS: 8 passed, 0 failed, 8 total' "$REPORT"; then
      for stage in boot ime battery radar goldrush radar-pure reconnect soak; do
        grep -q "STAGE PASS: $stage (" "$REPORT"
        grep -q "METRICS stage=$stage " "$REPORT"
      done
      test "$(grep -c 'STAGE PASS:' "$REPORT")" -eq 8
      grep -q 'IME init rc=0x00000000' "$BOOT"
      grep -q 'IME term rc=0x00000000' "$BOOT"
      grep -q 'Vita pure: server accepted verified package references' "$ENGINE"
      grep -q 'LAB: disconnected frame completed; starting radar' "$BOOT"
      grep -q 'LAB: device laboratory menu opened' "$BOOT" || { sleep 1; continue; }
      sha256sum -c "$E/protected-files.sha256" > "$E/cleanup-result.txt"
      cp "$REPORT" "$E/"
      import -window root "$E/automatic-final.png"
      echo 'PASS: sequential device suite, all eight stages in one uninterrupted process' | tee "$E/result.txt"; exit 0
    fi
  elif [[ "$CASE" == menu ]]; then
    if grep -q 'LAB: device laboratory menu opened' "$BOOT" && grep -q 'frame heartbeat frames=600 ' "$BOOT"; then
      import -window root "$E/laboratory-menu.png"
      echo 'PASS: installed VPK opened the actual device laboratory menu and rendered 600 frames' | tee "$E/result.txt"; exit 0
    fi
  elif [[ "$CASE" == ime ]]; then
    if grep -q 'LAB: opening real connect-to-IP menu' "$BOOT" && grep -q 'IME init rc=0x00000000' "$BOOT"; then
      import -window root "$E/ime.png"
      echo 'PASS: native IME init returned success via actual IP menu; text entry and console keyboard appearance require device verification' | tee "$E/result.txt"; exit 0
    fi
  else
    count="$(grep -c 'GAMEPLAY: spawned player, advancing snapshots and active draws for 10 seconds' "$BOOT" || true)"
    if (( count >= windows )) && grep -q 'CG_INIT returned' "$BOOT"; then
      if [[ "$CASE" == reconnect ]]; then
        grep -q 'LAB: disconnect and second map requested' "$BOOT"
        grep -q 'LAB: disconnected frame completed; starting radar' "$BOOT"
        grep -q 'LOADING.*maps/radar.bsp' "$ENGINE"
        [[ "$(grep -c 'CG_INIT returned' "$BOOT")" -ge 2 ]]
        [[ "$(awk '/LAB: disconnected frame completed; starting radar/{seen=1} seen && /GAMEPLAY: spawned player, advancing snapshots and active draws for 10 seconds/{n++} END{print n+0}' "$BOOT")" -ge 3 ]]
      fi
      if [[ "$CASE" == radar-pure ]]; then
        grep -q 'Connected to a pure server' "$ENGINE"
        grep -q 'Vita pure: verified installed module bytes: ui.mp.arm.suprx' "$ENGINE"
        grep -q 'Vita pure: verified installed module bytes: cgame.mp.arm.suprx' "$ENGINE"
        grep -q 'Vita pure: server accepted verified package references' "$ENGINE"
      fi
      import -window root "$E/gameplay-first.png"
      sleep 3
      kill -0 "$EMU_PID"
      import -window root "$E/gameplay-second.png"
      for shot in "$E/gameplay-first.png" "$E/gameplay-second.png"; do
        test "$(magick "$shot" -resize 320x200 -format '%k' info:)" -gt 100
      done
      sha256sum -c "$E/protected-files.sha256" > "$E/cleanup-result.txt"
      echo "PASS: $CASE, $windows live snapshot/draw windows (10 simulated seconds each); hardware FPS and visual quality not certified" | tee "$E/result.txt"; exit 0
    fi
  fi
  sleep 1
done
echo "FAIL: $CASE did not reach required markers within timeout" | tee "$E/result.txt"
exit 1
