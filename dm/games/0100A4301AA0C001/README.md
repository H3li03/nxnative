# MGS2 gameplay program

## Build and evidence

Program `0100A4301AA0C001` belongs to the
[collection menu](../0100A4301AA0C000/README.md). Version 2.1.0 (v720896)
has main build `96fd1d180978c2ffedfbb7183ad38809`. Only that build receives
the graphics stubs. The rewriter validates every replaced instruction before
writing a branch; a different instruction fails the rewrite.

The user supplied `MGS2-ARM64.asm` and `MGS2-Render-Trace.txt` in the same
investigation. They are analysis inputs, not repository assets. The trace shows
1280x720 swapchain images, MSAA2 color/depth attachments and single-sample
color/depth attachments in the same guest pool. It also shows effect targets
at 640x360, 320x180 and smaller sizes. The diagnostic caps attachment/viewport
logging, so it does not establish every scene's target use.

## Internal resolution (experimental)

The launcher offers original 1280x720 and experimental 1920x1080,
2560x1440 and 3840x2160. The setting is `DM_MGS2_RESOLUTION=720|1080|1440|2160`.
Original 720p is the default and preserves the original mode records.

The constructor at main+0x9bc30 copies the selected mode record over its
defaults. Changing only constants at main+0x99800 therefore does not establish
an internal-resolution change. The graphics stubs operate after that copy:

| Hook | Role |
|---|---|
| `main+0x9bdac` | Set both physical and internal dimensions of the mode records before window and target allocation. |
| `main+0x4a3d8` | Keep the framebuffer crop consistent with the selected dimensions. |
| `main+0x15270`, `main+0x152ac` | Update the width normalization in the PS2 draw bridge. |
| `main+0x152d8` | Update its height normalization. |

The allocation loop at main+0xa868 reads the mode record's width/height,
divides them by each effect's size factors and passes the result to the texture
constructor at main+0x9e4a0. This preserves the engine's responsibility for
texture sizes, pool offsets and color/depth allocation. The backend does not
silently enlarge textures after the guest has allocated their storage.

Coordinate normalization uses the larger base only for an active color target
in the dimension-dependent allocation set (indices 0-6, 8-16, 25 and 27-32).
The guard compares full 64-bit target pointers. Fixed-size, unknown and null
targets keep the original mapping; changing their denominator globally would
scale their contents incorrectly. The existing viewport builder already derives
its rectangles from the current target dimensions, so it needs no extra scale.

The signed stubs read width/height from the existing writable state page,
at offsets 0x100 and 0x104. The host writes those fields after the launcher
and before guest initialization. The fixups capability `MGS2_GRAPHICS` and
exact main build are both required. This works with the iOS signed-code model;
no executable page is rewritten after app loading. Missing/invalid state and
the stock pair take the original instruction path. No frame-step target is
enabled by the graphics capability.

The movie-specific helpers at main+0x11140 and main+0x11380 are preserved.
The shared persisted-config constant at main+0x858 is also preserved. These
are not interchangeable with the mode-record dimensions.

**Remaining validation:** a device playtest must confirm rendered geometry,
HUD alignment, movies, post-processing, transitions and texture-copy regions
at each higher resolution. The available files support static analysis and
stub execution, not a claim that complete 4K gameplay has been verified.
Higher resolutions increase render-target memory and GPU work; 2160p has nine
times the pixels of 720p. This does not imply a ninefold total-memory increase.

## Texture detail and presentation

`DM_MGS2_ANISOTROPY=original|1|2|4|8|16` selects a separately cached Metal
sampler variant for known, eligible mipmapped color-texture bindings. The
default keeps the game's sampler. Point filtering, comparison/reduction,
depth/stencil, integer textures, MSAA, single-level views, border-emulation
twins and unproven sampler/texture pairings retain their original state.
Re-registering a sampler invalidates its variant.

Only six of the trace's 3,480 texture initialization records report multiple
mip levels. Filtering can affect those eligible bindings, but it does not
create missing mipmaps, new texture detail or a high-resolution texture pack.
The log distinguishes selecting the policy from applying it to an eligible
binding.

On Mac, `DM_MGS2_VSYNC=1|0` controls the layer's display synchronization.
It does not replace the game's cadence with an arbitrary frame cap. Existing
MetalFX, frame-buffering, pipeline-prebuild, encode-thread and performance-HUD
settings remain separate controls in the launcher. MSAA remains the game's
original setting.

## Frame rate (experimental)

`DM_MGS2_RENDER_FPS=original|30|60` defaults to the engine's per-scene choice.
The override uses the existing native rendering modes; the 60 fps option
preserves sequences that request a 30 Hz simulation mode. It is an experimental
gameplay render-rate selection, not a guarantee of 60 fps in every scene or at
every resolution. Rates above 60 and unlocked timing are not implemented.

The selector at main+0xa3c0 calls main+0x36450 with two rate arguments. The
setter chooses the following modes; its first argument remains untouched:

| First argument (`w0`) | Render argument (`w1`) | Mode | Present interval | Actor loops per normal presentation |
|---|---|---|---|---|
| 60 | 60 | 2 | 1 | 1 |
| 60 | 30 | 3 | 2 | 2 |
| 30 | Either | 4 | 2 | 1 |

The frame-begin function at main+0x35f90 sets interval 2 for modes 3/4 and
interval 1 otherwise. In mode 3 it alternates the loop counter at render
state+0x2c. Main+0x36370 uses that counter to skip alternate presentations via
the flag at state+0x40. The main loop at main+0x90d0 calls the actor dispatcher
at main+0x1213b0 on every iteration; main+0x4a820 checks the presentation flag
before main+0x360e0 submits a frame. Thus the mode 2/3 switch preserves the
normal 60 Hz actor cadence while selecting 60/30 Hz rendering. The fixed-step
getter at main+0x9e70, frame-skip requests and idle timer remain unchanged.

The signed stub at main+0x36450 reads a separate field at writable state+0x108:
0 means original, and 30/60 replace only `w1`. It then replays the original
comparison. `MGS2_FRAME_RATE` and the exact main build gate that field; this
capability is separate from `MGS2_GRAPHICS`. The generic host FPS target stays
zero so the host does not add an independent cap or rewrite simulation time.

**Remaining validation:** synthetic ARM64 tests check the argument override,
original fallback, native mode selection and preserved registers. The supplied
trace confirms original interval 1/2 transitions, but does not show patched
gameplay. Movement, animation, cutscenes, audio sync and effects must still be
tested on the device at both override rates, including scene transitions.

## Validation and build

The focused tests exercise the production settings parser, build/module/program
guards, state writes and launcher capability propagation for both platforms.
The ARM64 stub tests execute the emitted instructions using synthetic state
and mode records; they do not contain a game executable or assets. The branch's
`MGS2 graphics build` workflow additionally compiles the Mac host and launcher
and compiles/links the unsigned iOS app with synthetic modules, when the
supported Apple runner is available.

For packing instructions see [the collection note](../0100A4301AA0C000/README.md#build).
The game-specific runtime regression target is `0100A4301AA0C001`; include the
collection program `0100A4301AA0C000` to check launching and inherited settings.
Actual gameplay regression needs the owner's local extraction and Apple GPU.

Local verification of this change: 17 focused MGS2 tests and 40 launcher/packer
tests completed (56 passed, one existing Apple-tool skip). An independent
assembler matched all 42 guarded original instructions against the supplied
disassembly. The six hooks emit 1,532 bytes of code. Focused Ruff and Pyright
checks found no new findings in the changed Python modules compared with the
repository baseline. These results do not replace the Apple compile/link gate
or a gameplay test.

The inherited branch also has unrelated validation issues: the general patch
registry rejects an older Resident Evil patch's `purpose=timing` metadata, and
the generated patch-index tool does not classify an existing host build check.
Those pre-existing game changes are outside this MGS2 patch. The Mac regression
harness and Mac packaging tests need macOS; they cannot validate gameplay in a
Linux workspace.
