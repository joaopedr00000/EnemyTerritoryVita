# Vita 2.86.2 native migration (experimental)

Authoritative base: ET: Legacy v2.86.2, commit fdb40f8706b4e5081bf721cdc5726b2791a6e1f9.
Previous Vita port preserved at 0b1f9fc601154c8f668c44b070823d8baeecbc85.
The migration imports console platform files and only context-matching Vita adaptations.
Weapon IO, animation logic, JSON HUD, movement and the wire protocol remain upstream.
Generated version metadata is unique to this downstream build, never an official client ID.
Unresolved hunks and compiler diagnostics must be resolved before packaging or claiming compatibility.
Server-side policy, authentication and pure checks are not bypassed.
Validation gates: build all native modules, host controlled 2.86.2 server, validate real handshake and userinfo, pure checks, map load, player spawn and snapshots, reconnect twice, benchmark hardware. No public release.

CI does not publish the imported upstream history: the Actions token lacks workflow-write permission. The exact adapted commit is saved as an incremental Git bundle, based on the pinned upstream commit. Compiler logs are collected independently of branch publication.

## B034 game-only build
The in-game laboratory and its automated runner have been removed. The VPK contains the regular game menu, local matches, online play and normal diagnostic logs. Engine heap 144 MiB; extended RAM request remains enabled. The build performs compile and package integrity checks, not automated gameplay. Install original assets in `ux0:/data/ETLegacy/etmain/`.

## B035 60 FPS game profile
Targets 960x544, 60 FPS cap, 500/222 MHz manually configured, nominal 381 MiB MAIN via optional DMR (+16 MiB request on the existing extended-memory profile), 16 MiB CDRAM reserve, 144 MiB engine heap. Native VitaGL renderer; persistent texture workers on user CPU1 and CPU2, existing audio CPU3 capability probe, MD3 position and mono PCM NEON paths. Audio hardware block is 512 samples. Normal logs record sampled memory minima, frame intervals, swap wait, audio paint duration; GPU execution and per-core utilization require external hardware profiling. No embedded laboratory, no official release. DMR/CapUnlocker are external plugins and no system files or clocks are modified.
VitaGL is built at `a226645aa83088ec6824b3e2c695c9bdf5b51217`, the revision in the VitaSDK package recipe, rather than from a floating package.
