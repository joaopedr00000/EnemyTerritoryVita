# Wolfenstein: Enemy Territory — PS Vita (original)
Independent port of the original id Software GPL release. This branch does not build or include ET: Legacy. The former port remains on master at B017.
Upstream: https://github.com/id-Software/Enemy-Territory
Pinned source: 40342a9e3690cb5b627a433d4d5cbf30e3c57698 (the published GPL source identifies itself as ET 2.60d, not an exact 2.60b source snapshot).
## Game data
Use your original game installation, with pak0.pk3, pak1.pk3, pak2.pk3 in:
```
ux0:data/wfenemyterritory/etmain/
```
No Legacy PK3, home directory or mod is required. Do not delete your previous installation. No proprietary game assets are bundled.
## Build stage O005
Run `bash tools/fetch-original.sh` then `python3 tools/compile-original.py` with VitaSDK installed. The script checks the original source revision and compiles ARM objects for the original game, client game, UI and engine core. The pipeline now also attempts native linking and packaging; any resulting VPK is internal until the gameplay gate passes. Logs and size reports are generated in out/. All groups must compile for the workflow to pass.
The original sources are patched in a disposable build directory, leaving the upstream checkout pristine. The new Vita filesystem implementation provides native directory creation and the separate default base/home/install paths. It is compiled in the platform group.
Remaining before VPK: ARM-safe VM call ABI, native SUPRX loader, platform input/network/audio/timing, original OpenGL renderer adaptation to vitaGL, full engine link, packaging and Vita3K gameplay test. Never ship a VPK from this compile-only job.

## Vita3K laboratory
The independent Original ET Vita3K workflow prepares the emulator, firmware, shader compiler and original assets. Environment success is not gameplay success. The gameplay gate accepts only an original candidate VPK, requires three live player intervals and two non-uniform screenshots, and never publishes a VPK from environment-only runs. The original client has gameplay instrumentation; a fully linked executable and platform startup calling WetStartFixture are still required.

O005 implements the original renderer's VitaGL backend, native UDP, input, audio and system interfaces, and namespaces the original native game modules for initial static linking. No ET: Legacy engine or module source is included. Static module restart semantics and public multiplayer integrity are not yet validated.

## O021 original server list and controls
The original browser displays positively responding protocol-84 `etmain` servers, excluding advertised Legacy engines/mods, other mods not supported by the static modules, and PunkBuster-required servers. No anti-cheat impersonation. The first startup imports only controller bind lines from `ux0:data/wfenemyterritory/legacy-controls.cfg`, if supplied, or a matching existing ETLegacy profile in `legacy/profiles` or `etmain/profiles`. It never executes the original config or overwrites it. Existing users may set `vita_legacy_bindings_imported 0` to retry. Original PK3 data path unchanged.
