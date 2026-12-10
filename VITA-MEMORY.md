# Vita extended memory (B010)
Adapted from the CelestiaVita vita-port branch's B12 memory approach.

- The final VPK must contain integer ATTRIBUTE2=12. This requests the +109 MiB memory expansion mode. It is not an allocation guarantee or a way to increase physical VRAM.
- B008 already contained this field; B010 verifies it after packaging and raises the newlib heap reservation from 128 to 160 MiB.
- The UI-only built-in VM architecture and B008's 48 MiB hunk, 16 MiB zone, 4 MiB sound cache and transient texture-buffer reclamation remain unchanged.
- Boot logs report kernel free user, CDRAM and physically contiguous pools at startup, around renderer/sound/UI initialization, after the first frame and periodically. The configured heap is not the same as free heap; kernel free-pool figures do not include already reserved heap space.
- Keep native resolution/MSAA 2x. Gameplay VM loading remains experimental. Verify the menu, input and actual memory readings on retail hardware before increasing other budgets. Expanded memory may prevent some other applications from remaining open.
