#!/usr/bin/env bash
set -euo pipefail
MODE="${1:-prepare}"
VPK=""
if [[ "$MODE" == gameplay ]]; then VPK="$(realpath "$2")"; test -s "$VPK"; fi
mkdir -p lab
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
  if [[ -n "${FS:-}" && -d "$FS/ux0/data/wfenemyterritory" ]]; then
    find "$FS/ux0/data/wfenemyterritory" -maxdepth 1 -type f -name '*.log' -exec cp {} "$E/" \;
  fi
  find "$HOME" "$ROOT/download" -type f -iname '*vita3k*.log' -exec cp {} "$E/" \; 2>/dev/null || true
  kill "$XVFB_PID" 2>/dev/null || true
  for f in "$E/firmware.log" "$E/emulator-glx.log" "$E/emulator-console.log" "$E/boot.log" "$E/engine.log" "$E/result.txt"; do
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

mkdir -p "$FS/ux0/data/wfenemyterritory/etmain" "$FS/ur0/data/external"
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
  cp "$src" "$FS/ux0/data/wfenemyterritory/etmain/$pak"
done

DATA="$FS/ux0/data/wfenemyterritory"
# Extract only diagnostic shader definition, never modify game assets.
for pak in "$DATA"/etmain/pak{0,1,2}.pk3; do
  while IFS= read -r shader; do
    if unzip -p "$pak" "$shader" | grep -qi 'ui/assets/et_clouds'; then
      echo "=== $(basename "$pak") $shader ===" >> "$E/cloud-shader.txt"
      unzip -p "$pak" "$shader" | grep -i -A 30 -B 2 'ui/assets/et_clouds' >> "$E/cloud-shader.txt" || true
    fi
  done < <(unzip -Z1 "$pak" | grep -Ei '^scripts/.*\.shader "$DATA"/etmain/pak{0,1,2}.pk3 > "$E/game-data.sha256"
if [[ "$MODE" == prepare ]]; then
  echo "ENVIRONMENT READY: firmware, shader compiler, original game assets, Vulkan/OpenGL software renderer. No VPK tested." | tee "$E/environment-result.txt"
  exit 0
fi
[[ "$MODE" == gameplay ]]
TITLE_ID="WFET00001"
mkdir -p "$FS/ux0/app/$TITLE_ID"
unzip -tq "$VPK"
unzip -qo "$VPK" -d "$FS/ux0/app/$TITLE_ID"
touch "$DATA/vita3k-match.test"
sha256sum "$VPK" > "$E/candidate.sha256"
"$EMU" --frontend sdl -r "$TITLE_ID" -B OpenGL -l 1 > "$E/emulator-console.log" 2>&1 &
EMU_PID=$!
sleep 4
if ! kill -0 "$EMU_PID" 2>/dev/null; then
  mv "$E/emulator-console.log" "$E/emulator-glx.log"
  SDL_VIDEO_X11_FORCE_EGL=1 "$EMU" --frontend sdl -r "$TITLE_ID" -B OpenGL -l 1 > "$E/emulator-console.log" 2>&1 &
  EMU_PID=$!
fi
BOOT="$DATA/boot.log"
for sec in $(seq 1 420); do
  if (( sec % 30 == 0 )); then import -window root "$E/screen-$sec.png" || true; fi
  if ! kill -0 "$EMU_PID" 2>/dev/null; then import -window root "$E/failure-screen.png" || true; echo 'FAIL: emulator exited' | tee "$E/result.txt"; exit 1; fi
  if [[ -f "$BOOT" ]] && grep -q 'ORIGINAL: local battery requested' "$BOOT" && grep -q 'ORIGINAL: CG_INIT returned' "$BOOT" &&
     [[ "$(grep -c 'ORIGINAL: active player and advancing snapshots for 10 seconds' "$BOOT" || true)" -ge 2 ]]; then
    import -window root "$E/gameplay-first.png"
    sleep 11
    kill -0 "$EMU_PID"
    import -window root "$E/gameplay-second.png"
    [[ "$(grep -c 'ORIGINAL: active player and advancing snapshots for 10 seconds' "$BOOT" || true)" -ge 3 ]]
    sha256sum -c "$E/game-data.sha256"
    sha256sum -c "$E/candidate.sha256"
    for shot in "$E/gameplay-first.png" "$E/gameplay-second.png"; do
      colors="$(magick "$shot" -resize 320x200 -format '%k' info:)"
      test "$colors" -gt 100
    done
    echo 'PASS: original ET local battery, 30 seconds active player and snapshots; visual review required.' | tee "$E/result.txt"
    exit 0
  fi
  sleep 1
done
echo 'FAIL: gameplay not confirmed' | tee "$E/result.txt"
exit 1
 || true)
done
if [[ -f "$E/cloud-shader.txt" ]]; then cat "$E/cloud-shader.txt"; fi
sha256sum "$DATA"/etmain/pak{0,1,2}.pk3 > "$E/game-data.sha256"
if [[ "$MODE" == prepare ]]; then
  echo "ENVIRONMENT READY: firmware, shader compiler, original game assets, Vulkan/OpenGL software renderer. No VPK tested." | tee "$E/environment-result.txt"
  exit 0
fi
[[ "$MODE" == gameplay ]]
TITLE_ID="WFET00001"
mkdir -p "$FS/ux0/app/$TITLE_ID"
unzip -tq "$VPK"
unzip -qo "$VPK" -d "$FS/ux0/app/$TITLE_ID"
touch "$DATA/vita3k-match.test"
sha256sum "$VPK" > "$E/candidate.sha256"
"$EMU" --frontend sdl -r "$TITLE_ID" -B OpenGL -l 1 > "$E/emulator-console.log" 2>&1 &
EMU_PID=$!
sleep 4
if ! kill -0 "$EMU_PID" 2>/dev/null; then
  mv "$E/emulator-console.log" "$E/emulator-glx.log"
  SDL_VIDEO_X11_FORCE_EGL=1 "$EMU" --frontend sdl -r "$TITLE_ID" -B OpenGL -l 1 > "$E/emulator-console.log" 2>&1 &
  EMU_PID=$!
fi
BOOT="$DATA/boot.log"
for sec in $(seq 1 420); do
  if (( sec % 30 == 0 )); then import -window root "$E/screen-$sec.png" || true; fi
  if ! kill -0 "$EMU_PID" 2>/dev/null; then import -window root "$E/failure-screen.png" || true; echo 'FAIL: emulator exited' | tee "$E/result.txt"; exit 1; fi
  if [[ -f "$BOOT" ]] && grep -q 'ORIGINAL: local battery requested' "$BOOT" && grep -q 'ORIGINAL: CG_INIT returned' "$BOOT" &&
     [[ "$(grep -c 'ORIGINAL: active player and advancing snapshots for 10 seconds' "$BOOT" || true)" -ge 2 ]]; then
    import -window root "$E/gameplay-first.png"
    sleep 11
    kill -0 "$EMU_PID"
    import -window root "$E/gameplay-second.png"
    [[ "$(grep -c 'ORIGINAL: active player and advancing snapshots for 10 seconds' "$BOOT" || true)" -ge 3 ]]
    sha256sum -c "$E/game-data.sha256"
    sha256sum -c "$E/candidate.sha256"
    for shot in "$E/gameplay-first.png" "$E/gameplay-second.png"; do
      colors="$(magick "$shot" -resize 320x200 -format '%k' info:)"
      test "$colors" -gt 100
    done
    echo 'PASS: original ET local battery, 30 seconds active player and snapshots; visual review required.' | tee "$E/result.txt"
    exit 0
  fi
  sleep 1
done
echo 'FAIL: gameplay not confirmed' | tee "$E/result.txt"
exit 1
