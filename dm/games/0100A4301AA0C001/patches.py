"""MGS2 2.1.0 (program 1): experimental native graphics selections.

The supplied ARM64 disassembly establishes this path:
  0xed74 builds the display-mode table; 0x9bd94 copies its first record over
  the defaults from 0x997c4. 0x9bdac selects the physical dimensions for the
  swapchain. The 33-target allocation loop at 0xa868 selects the same record,
  uses its render dimensions (+0xc/+0x14 when the selector at +0x74 is 1),
  divides by each target's factors, and calls 0x9e4a0. Thus the game itself
  computes texture storage, pool offsets, reduced targets and viewports.

Patch that record after the copy, the window crop and the three normalization
constants in the PS2 draw bridge. The latter divides the actual target size by
1280/720: it must use the chosen base size to keep the same logical coordinates.
Only targets actually created from the mode dimensions qualify: indices 0-16
except 7, 25 and 27-32 in the table addressed by GOT 0xa30c78. Fixed, null and
unrecognized targets keep the original normalization. The bridge's saved active
color target is at guest sp+8; the target table stores the constructor result at
0xa8bc, and the explicit viewport path at 0xaf20 already uses actual dimensions.
Movie buffers/coordinates (0x11380/0x11140), assets and saved options (0x858)
are deliberately unchanged. No general NVN texture scaling.

0x36450 selects native modes from (logic rate, render rate): (60,60) -> mode 2,
(60,30) -> mode 3, (30,any) -> mode 4. Mode 3 alternates the draw gate at
0x36370; 0x35f90 gives modes 3/4 a two-vsync present interval, mode 2 one.
The actor dispatcher remains in every main-loop iteration (0x90d0). Override
only the second argument when the first is 60; native 30-Hz scenes stay intact.

The host writes u32 width/height at state +0x100/+0x104 only for this build and
MGS2_GRAPHICS; u32 native render-rate preference at +0x108 additionally requires
MGS2_FRAME_RATE (0 original, 30 or 60). FRAME_STEP only reserves the state page;
the loader keeps its variable-timestep target-fps field at zero. Only the three
exact larger 16:9 pairs enable the resolution hooks. Stock, zero or malformed
state replays the originals.
All borrowed registers and NZCV are preserved; signed iOS code is never edited
at runtime. Higher resolutions still require gameplay and memory validation.
"""

from nso_asm import ADRP, B, CBNZW, LDP_POST, LDRX, STP_PRE, STRX


class _Stub:
    """Small local-label assembler using the rewriter's instruction encoders."""

    def __init__(self, ctx):
        self.ctx = ctx
        self.start = ctx.here()
        self.words = []
        self.labels = {}
        self.branches = []

    def emit(self, word):
        self.words.append(word)

    def label(self, name):
        self.labels[name] = self.start + 4 * len(self.words)

    def branch(self, label, register=None, nonzero=False, wide=False):
        self.branches.append((len(self.words), label, register, nonzero, wide))
        self.emit(0)

    def save(self, vector=False):
        self.emit(STP_PRE(15, 16, 31, -48))
        self.emit(STRX(17, 31, 2))
        if vector:
            self.emit(0x3D800BF0)  # str q16,[sp,#32]

    def restore(self, vector=False):
        if vector:
            self.emit(0x3DC00BF0)  # ldr q16,[sp,#32]
        self.emit(LDRX(17, 31, 2))
        self.emit(LDP_POST(15, 16, 31, 48))

    def dimensions(self, accepted, unchanged):
        self.emit(ADRP(16, self.start + 4 * len(self.words), self.ctx.state))
        self.emit(0xB9410611)  # ldr w17,[x16,#0x104] (height before replacing base)
        self.emit(0xB9410210)  # ldr w16,[x16,#0x100]
        for width, height in ((1920, 1080), (2560, 1440), (3840, 2160)):
            next_pair = f'next_{height}'
            self.emit(0x5100000F | (width << 10) | (16 << 5))  # sub w15,w16,#width
            self.branch(next_pair, 15, nonzero=True)
            self.emit(0x5100000F | (height << 10) | (17 << 5))  # sub w15,w17,#height
            self.branch(accepted, 15)
            self.label(next_pair)
        self.branch(unchanged)

    def finish(self, site, resume, reason):
        self.emit(B(self.start + 4 * len(self.words), resume))
        for index, label, register, nonzero, wide in self.branches:
            pc = self.start + 4 * index
            target = self.labels[label]
            self.words[index] = (B(pc, target) if register is None else
                                 (CBNZW(register, pc, target) | (0x80000000 if wide else 0))
                                 ^ (0 if nonzero else 0x01000000))
        for word in self.words:
            self.ctx.emit(word)
        self.ctx.put(site, [B(site, self.start)], reason)


def _mode_record(ctx):
    code = _Stub(ctx)
    code.save()
    code.dimensions('apply', 'restore')
    code.label('apply')
    # Both mode records: output width, render width, output height, render height.
    # Aspect ratio, flags, selector and every other field retain the game's value.
    for offset in (0x4C, 0x50, 0x64, 0x68):
        code.emit(0xB9000000 | ((offset // 4) << 10) | (19 << 5) | 16)
    for offset in (0x54, 0x58, 0x6C, 0x70):
        code.emit(0xB9000000 | ((offset // 4) << 10) | (19 << 5) | 17)
    code.label('restore')
    code.restore()
    code.emit(0x39410268)  # original: ldrb w8,[x19,#0x40]
    code.finish(0x9BDAC, 0x9BDB0, 'MGS2 experimental render dimensions: engine mode records before allocation')


def _window_crop(ctx):
    code = _Stub(ctx)
    code.save()
    code.dimensions('apply', 'original')
    code.label('apply')
    code.emit(0x2A1003E3)  # mov w3,w16
    code.emit(0x2A1103E4)  # mov w4,w17
    code.branch('restore')
    code.label('original')
    code.emit(0x5280A003)  # mov w3,#1280
    code.emit(0x52805A04)  # mov w4,#720
    code.label('restore')
    code.restore()
    code.finish(0x4A3D8, 0x4A3E0, 'MGS2 experimental render dimensions: window crop follows swapchain')


def _normalization(ctx, site, original, height=False):
    code = _Stub(ctx)
    code.save(vector=True)
    code.dimensions('classify', 'original')
    code.label('classify')
    code.emit(ADRP(15, code.start + 4 * len(code.words), 0xA30C78))
    code.emit(LDRX(15, 15, 0xC78 // 8))  # GOT points directly to the target array
    code.branch('original', 15, wide=True)
    code.emit(LDRX(16, 31, 56 // 8))  # guest sp+8, after the 48-byte save frame
    code.branch('original', 16, wide=True)
    for index in (*range(7), *range(8, 17), 25, *range(27, 33)):
        code.emit(LDRX(17, 15, index))
        code.emit(0xCA100231)  # eor x17,x17,x16; compare the complete 64-bit pointer
        code.branch('apply', 17, wide=True)
    code.branch('original')
    code.label('apply')
    code.emit(ADRP(16, code.start + 4 * len(code.words), ctx.state))
    code.emit(0xB9410610 if height else 0xB9410210)  # selected base height/width
    code.emit(0x1E220210)  # scvtf s16,w16
    code.emit(0x1E260208)  # fmov w8,s16
    code.branch('restore')
    code.label('original')
    code.emit(original)
    code.label('restore')
    code.restore(vector=True)
    code.finish(site, site + 4, 'MGS2 experimental render dimensions: preserve PS2 draw coordinate normalization')


def _frame_rate(ctx):
    code = _Stub(ctx)
    code.save()
    code.emit(0x5100F00F)  # sub w15,w0,#60 (keep the native logic-rate argument)
    code.branch('restore', 15, nonzero=True)
    code.emit(ADRP(16, code.start + 4 * len(code.words), ctx.state))
    code.emit(0xB9410A11)  # ldr w17,[x16,#0x108]
    code.emit(0x51007A2F)  # sub w15,w17,#30
    code.branch('apply', 15)
    code.emit(0x5100F22F)  # sub w15,w17,#60
    code.branch('restore', 15, nonzero=True)
    code.label('apply')
    code.emit(0x2A1103E1)  # mov w1,w17 (only the native rendering-rate argument)
    code.label('restore')
    code.restore()
    code.emit(0x7100F03F)  # original: cmp w1,#60, including its original NZCV result
    code.finish(0x36450, 0x36454, 'MGS2 experimental native render rate: retain original logic-rate selection')


def _temporary_heap(ctx, site, original, expanded):
    # The 1440p/4K readback/initialization scratch buffer can exceed the stock 36 MiB.
    # Increase the parent by the same amount, preserving its other capacity.
    code = _Stub(ctx)
    code.save()
    code.emit(ADRP(16, code.start + 4 * len(code.words), ctx.state))
    code.emit(0xB9410E0F)  # ldr w15,[x16,#0x10c]
    code.emit(0x514005EF)  # sub w15,w15,#1,lsl #12 (4096)
    code.branch('expand', 15)
    code.emit(0xB9410611)  # ldr w17,[x16,#0x104]
    code.emit(0xB9410210)  # ldr w16,[x16,#0x100]
    for width, height in ((1920, 1080), (2560, 1440), (3840, 2160)):
        next_pair = f'heap_next_{height}'
        code.emit(0x5100000F | (width << 10) | (16 << 5))
        code.branch(next_pair, 15, nonzero=True)
        code.emit(0x5100000F | (height << 10) | (17 << 5))
        code.branch('expand', 15)
        code.label(next_pair)
    code.branch('original')
    code.label('expand')
    code.emit(expanded)
    code.branch('restore')
    code.label('original')
    code.emit(original)
    code.label('restore')
    code.restore()
    code.finish(site, site + 4, 'MGS2 experimental 1440p/4K temporary heap capacity')


def _shadow_targets(ctx):
    # Selected shadow profile; only the three confirmed table indices.
    code = _Stub(ctx)
    code.save()
    for index, label in ((0x16, 'full'), (0x17, 'half'), (0x18, 'full')):
        code.emit(0xD100000F | (index << 10) | (19 << 5))  # sub x15,x19,#index
        code.branch(label, 15, wide=True)
    code.branch('restore')
    code.label('full')
    code.emit(ADRP(16, code.start + 4 * len(code.words), ctx.state))
    code.emit(0xB9410E10)  # ldr w16,[x16,#0x10c]
    code.branch('restore', 16)
    code.emit(0x2A1003E0)  # mov w0,w16
    code.branch('height')
    code.label('half')
    code.emit(ADRP(16, code.start + 4 * len(code.words), ctx.state))
    code.emit(0xB9410E10)
    code.branch('restore', 16)
    code.emit(0x5108020F)  # sub w15,w16,#512
    code.branch('restore', 15)
    code.emit(0x53017E00)  # lsr w0,w16,#1
    code.label('height')
    code.emit(0x2A0003E1)  # mov w1,w0
    code.label('restore')
    code.restore()
    code.emit(0x294012E3)  # original ldp w3,w4,[x23]
    code.finish(0xA8AC, 0xA8B0, 'MGS2 selectable shadow targets')


def _antialiasing(ctx):
    code = _Stub(ctx)
    code.emit(0x29411AE5)  # original ldp w5,w6,[x23,#8]
    code.save()
    code.emit(0x510004AF)  # sub w15,w5,#1
    code.branch('eligible', 15)
    code.emit(0x510008AF)  # sub w15,w5,#2
    code.branch('restore', 15, nonzero=True)
    code.label('eligible')
    code.emit(ADRP(16, code.start + 4 * len(code.words), ctx.state))
    code.emit(0xB9411211)  # ldr w17,[x16,#0x110]
    code.emit(0x5100062F)  # sub w15,w17,#1 (off)
    code.branch('apply', 15)
    code.emit(0x51000E2F)  # sub w15,w17,#3 (4x)
    code.branch('restore', 15, nonzero=True)
    code.label('apply')
    code.emit(0x51000625)  # sub w5,w17,#1
    code.label('restore')
    code.restore()
    code.finish(0xA8B4, 0xA8B8, 'MGS2 experimental native MSAA selection')


def _motion_trails(ctx):
    # Hide only the two identified geometric effects, not framebuffer blur.
    # Preserve the original flag operations unless the host explicitly selects Off.
    sites = (
        (0x3CEBD0, 0x12127529, 0x32140529),  # Afterimage: set 0x3000
        (0x58FBB4, 0x1213794A, 0x3214014A),  # Stage Blur: retain hidden buffer
        (0x58FDFC, 0x12137929, 0x32140129),  # Stage Blur: hide active primitive
    )
    for site, original, hidden in sites:
        ctx.site(site, original.to_bytes(4, 'little').hex())
    for site, original, hidden in sites:
        code = _Stub(ctx)
        code.save()
        code.emit(ADRP(16, code.start + 4 * len(code.words), ctx.state))
        code.emit(0xB9411611)  # ldr w17,[x16,#0x114]
        code.emit(0x5100062F)  # sub w15,w17,#1
        code.branch('original', 15, nonzero=True)
        code.emit(hidden)
        code.branch('restore')
        code.label('original')
        code.emit(original)
        code.label('restore')
        code.restore()
        code.finish(site, site + 4, 'MGS2 experimental geometric motion trails visibility')


def graphics(ctx):
    # Check every hook and the allocation consumer before emitting any change.
    # A same-ID executable with different instructions fails the build explicitly.
    for site, original in (
        (0x35630, '15f0aa52'),  # parent heap: 1400 MiB
        (0x35650, '1548a052'),  # temporary heap: 36 MiB
        (0x9BDAC, '68024139'),
        (0x4A3D8, '03a08052045a8052'),
        (0x15270, '0894a852'),
        (0x152AC, '0894a852'),
        (0x152D8, '8886a852'),
        (0x151CC, '0c3041f9'),  # current color target captured before the bridge
        (0x151E8, 'ecaf00a9'),  # saved at guest sp+8
        (0xA818, '943e46f9'),  # GOT -> target array
        (0xA820, 'f68340b2f3031faa3640bff2'),  # dimension-dependent allocation mask
        (0xA848, 'c826d39ae8000037'),  # use the mask bit for this target index
        (0xA89C, 'e70a40f97f1e00f1ff0000b980fcff54'),  # skip index 7
        (0xA8BC, '807a33f8'),  # constructor result -> target array[index]
        (0x36450, '3ff00071480080520805881a1ff00071890080520801891a'
                   '094a0ad0290540f9283d00b9c0035fd6'),
        (0xA868, 'a80240f90a710191090141390b110191087540b93f01007169018a9a'
                  'ea2e7f292809088b090940b9081140b9200dca1a010dcb1a'),
    ):
        ctx.site(site, original)
    # HD shadow targets need extra capacity even at stock display resolution.
    # Keep a conservative baseline for HD shadows; select the tested Extreme
    # budgets automatically for higher internal resolutions.
    ctx.site(0x3EEF8, '0400a652')
    _temporary_heap(ctx, 0x35630, 0x52ABA815, 0x52b2c015)
    _temporary_heap(ctx, 0x35650, 0x52A10015, 0x52a20015)
    _temporary_heap(ctx, 0x3EEF8, 0x52A80004, 0x52ac0004)
    ctx.site(0xA8AC, 'e3124029')
    _shadow_targets(ctx)
    ctx.site(0xA8B4, 'e51a4129')
    _antialiasing(ctx)
    _motion_trails(ctx)
    _mode_record(ctx)
    _window_crop(ctx)
    _normalization(ctx, 0x15270, 0x52A89408)
    _normalization(ctx, 0x152AC, 0x52A89408)
    _normalization(ctx, 0x152D8, 0x52A88688, height=True)
    _frame_rate(ctx)
    ctx.capabilities.add('MGS2_GRAPHICS')
    ctx.capabilities.add('MGS2_FRAME_RATE')


FRAME_STEP = {'96fd1d180978c2ffedfbb7183ad38809': graphics}

BINDING = [{
    'what': 'MGS2 experimental engine render dimensions and draw normalization',
    'now': 'build',
    'goal': 'unreviewed',
    'purpose': 'rendering',
    'why': 'The game owns its mode records, target allocation divisors and PS2 draw-coordinate conversion; their layout is specific to this executable.',
    'checked': 'MGS2 2.1.0 supplied ARM64 disassembly and 720p allocation trace; generated hooks checked with AArch64 emulation, larger resolutions not gameplay-validated.',
}, {
    'what': 'MGS2 native render-rate preference with unchanged logic-rate argument',
    'now': 'build',
    'goal': 'unreviewed',
    'purpose': 'frame rate',
    'why': 'The native 60/30 logic/render selector, alternating draw gate and present intervals are specific to this executable; no variable timestep is introduced.',
    'checked': 'MGS2 2.1.0 disassembly: 0xa3c0 -> 0x36450, 0x35f90, 0x36370 and actor dispatch 0x90d0; original selector/counter/draw gate executed in AArch64 emulation, gameplay validation still required.',
}]
