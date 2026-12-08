"""MGS2's build-gated graphics hooks, with no game image or Apple SDK.

Original instruction fixtures are reconstructed from the supplied disassembly.
Optional dependency: unicorn, to execute the generated AArch64 instructions.
The tests establish instruction/data-flow behavior, not gameplay compatibility.
"""

import importlib
import importlib.util
from pathlib import Path
import struct
import sys
from typing import Any
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
uc: Any
arm: Any
try:
    uc = importlib.import_module('unicorn')
    arm = importlib.import_module('unicorn.arm64_const')
except ImportError:
    uc = arm = None

spec = importlib.util.spec_from_file_location(
    'mgs2_patches', Path(__file__).resolve().parents[2] / 'games/0100A4301AA0C001/patches.py')
assert spec is not None and spec.loader is not None
patch = importlib.util.module_from_spec(spec)
spec.loader.exec_module(patch)

# Independent fixtures, rather than obtaining expected instructions from the stub.
ORIGINALS = {
    0x35630: bytes.fromhex('15f0aa52'),
    0x35650: bytes.fromhex('1548a052'),
    0x9BDAC: bytes.fromhex('68024139'),
    0x4A3D8: bytes.fromhex('03a08052045a8052'),
    0x15270: bytes.fromhex('0894a852'),
    0x152AC: bytes.fromhex('0894a852'),
    0x152D8: bytes.fromhex('8886a852'),
    0x151CC: bytes.fromhex('0c3041f9'),
    0x151E8: bytes.fromhex('ecaf00a9'),
    0xA818: bytes.fromhex('943e46f9'),
    0xA820: bytes.fromhex('f68340b2f3031faa3640bff2'),
    0xA848: bytes.fromhex('c826d39ae8000037'),
    0xA89C: bytes.fromhex('e70a40f97f1e00f1ff0000b980fcff54'),
    0xA8BC: bytes.fromhex('807a33f8'),
    # Native (logic, render) rate selector; only its first comparison is hooked.
    0x36450: bytes.fromhex('3ff00071480080520805881a1ff00071890080520801891a'
                          '094a0ad0290540f9283d00b9c0035fd6'),
    # Root -> selected mode -> width/height -> per-target signed integer divisors.
    0xA868: bytes.fromhex('a80240f90a710191090141390b110191087540b93f01007169018a9a'
                         'ea2e7f292809088b090940b9081140b9200dca1a010dcb1a'),
}
HOOKS = {0x35630: 0x35634, 0x35650: 0x35654,
         0x9BDAC: 0x9BDB0, 0x4A3D8: 0x4A3E0,
         0x15270: 0x15274, 0x152AC: 0x152B0, 0x152D8: 0x152DC, 0x36450: 0x36454}
NATIVE_TIMING = {
    # Select one or two presentation intervals for the requested native mode.
    0x35FC4: bytes.fromhex('480d00511f090071280080520125881a'),
    # Mode 3 alternates the loop counter 1/2; other modes hold it at 1.
    0x35FE4: bytes.fromhex('2a0080523f0d007181000054092d40b93f0500714ac5891a0a2d00b9'),
    # Original draw gate, including forced-draw counters and draw-wanted checks.
    0x36370: bytes.fromhex(
        '084a0ad0080540f90a2940b91f000071e9079f1a5f0d0071c1040054092d40b93f090071cb010054'
        '093540b949020034e9031f2a0a3540b94a0500710a0400540a3140b94a0500716b0000540a3100b9'
        'c003005409010139c0035fd640020034290080520a3540b94a0500718a020054f4ffff17093140b9'
        '3f050071abfdff546000003509e140394901003429008052092d00b90a3540b94a0500710a010054'
        'e8ffff17e9031f2a4a0080520a2d00b90a3540b94a0500714bfcff540a3500b909010139c0035fd6'
        '1fe1003909010139c0035fd6'),
}
LARGER = ((1920, 1080), (2560, 1440), (3840, 2160))
FALLBACK = ((1280, 720), (0, 0), (1920, 0), (0, 1080),
            (1920, 720), (2560, 1080), (3840, 1440), (7680, 4320), (0xFFFFFFFF, 0xFFFFFFFF))


class Context:
    state = 0x3000000

    def __init__(self):
        self.originals = dict(ORIGINALS)
        self.words = []
        self.writes = {}
        self.capabilities = set()

    def here(self):
        return 0x2000000 + len(self.words) * 4

    def emit(self, word):
        self.words.append(word)

    def site(self, offset, original):
        assert self.originals[offset] == bytes.fromhex(original), f'original mismatch at {offset:#x}'

    def put(self, offset, words, reason):
        self.writes[offset] = struct.pack('<' + 'I' * len(words), *words)


class Gate(unittest.TestCase):
    def test_only_the_gameplay_main_build_is_registered(self):
        self.assertEqual(patch.FRAME_STEP, {'96fd1d180978c2ffedfbb7183ad38809': patch.graphics})

    def test_every_original_is_checked_before_any_modification(self):
        for offset in ORIGINALS:
            with self.subTest(offset=hex(offset)):
                ctx = Context()
                bad = bytearray(ctx.originals[offset])
                bad[0] ^= 1
                ctx.originals[offset] = bytes(bad)
                with self.assertRaisesRegex(AssertionError, 'original mismatch'):
                    patch.graphics(ctx)
                self.assertEqual(ctx.words, [])
                self.assertEqual(ctx.writes, {})
                self.assertEqual(ctx.capabilities, set())

    def test_success_emits_exactly_the_eight_graphics_hooks(self):
        ctx = Context()
        patch.graphics(ctx)
        self.assertEqual(set(ctx.writes), set(HOOKS))
        self.assertEqual(ctx.capabilities, {'MGS2_GRAPHICS', 'MGS2_FRAME_RATE'})
        self.assertLess(len(ctx.words) * 4, 0x1000)


@unittest.skipIf(uc is None, 'optional ARM64 execution dependency: unicorn')
class Instructions(unittest.TestCase):
    base, obj, stack = 0x100000000, 0x200000000, 0x300000000

    def setUp(self):
        self.ctx = Context()
        patch.graphics(self.ctx)
        self.u = uc.Uc(uc.UC_ARCH_ARM64, uc.UC_MODE_ARM)
        for address, size in ((self.base, 0x100000), (self.base + 0x2000000, 0x10000),
                              (self.base + self.ctx.state, 0x1000), (self.obj, 0x1000),
                              (self.base + 0xA30000, 0x1000),
                              (self.base + 0x14978000, 0x1000),
                              (self.stack, 0x10000)):
            self.u.mem_map(address, size)
        for offset, original in ORIGINALS.items():
            self.u.mem_write(self.base + offset, original)
        for offset, original in NATIVE_TIMING.items():
            self.u.mem_write(self.base + offset, original)
        for offset, code in self.ctx.writes.items():
            self.u.mem_write(self.base + offset, code)
        self.u.mem_write(self.base + 0x2000000,
                         struct.pack('<' + 'I' * len(self.ctx.words), *self.ctx.words))
        self.x = [getattr(arm, f'UC_ARM64_REG_X{i}') for i in range(31)]
        self.q = [getattr(arm, f'UC_ARM64_REG_Q{i}') for i in range(32)]
        self.u.mem_write(self.base + 0x14978008, struct.pack('<Q', self.obj))
        self.targets = [0x7654321000000000 + index * 0x10000 for index in range(33)]

    def prepare(self, dimensions):
        self.u.mem_write(self.base + self.ctx.state + 0x100, struct.pack('<II', *dimensions))
        # Distinct output/render fields make unintended changes to stock mode visible.
        record = bytearray((i * 13 + 19) & 255 for i in range(256))
        record[0x40] = 0
        struct.pack_into('<IfIIII', record, 0x44, 1, 16 / 9, 1280, 1280, 720, 720)
        struct.pack_into('<IfIIII', record, 0x5C, 1, 16 / 9, 1920, 1280, 1080, 720)
        struct.pack_into('<I', record, 0x74, 1)
        self.u.mem_write(self.obj, bytes(record))
        self.u.mem_write(self.base + 0xA30C78, struct.pack('<Q', self.obj + 0x300))
        self.u.mem_write(self.obj + 0x300, struct.pack('<33Q', *self.targets))
        for index, reg in enumerate(self.x):
            self.u.reg_write(reg, 0x1234567800000000 + index * 0x1000001)
        for index, reg in enumerate(self.q):
            self.u.reg_write(reg, 0xFEDCBA98765432100123456789ABCDEF ^ (index << 64))
        self.u.reg_write(arm.UC_ARM64_REG_X19, self.obj)
        self.u.reg_write(arm.UC_ARM64_REG_SP, self.stack + 0x8000)
        self.u.mem_write(self.stack + 0x8008, struct.pack('<Q', self.targets[0]))
        self.u.reg_write(arm.UC_ARM64_REG_NZCV, 0xA0000000)
        self.u.reg_write(arm.UC_ARM64_REG_FPCR, 0x800000)
        self.u.reg_write(arm.UC_ARM64_REG_FPSR, 0x12)
        return record

    def snapshot(self):
        registers = self.x + self.q + [arm.UC_ARM64_REG_SP, arm.UC_ARM64_REG_NZCV,
                                      arm.UC_ARM64_REG_FPCR, arm.UC_ARM64_REG_FPSR]
        return {reg: self.u.reg_read(reg) for reg in registers}

    def execute(self, start, end):
        target = self.base + end
        # Exact-stop hook also handles a previously translated block crossing end.
        stop = self.u.hook_add(uc.UC_HOOK_CODE, lambda u, a, n, d: u.emu_stop(),
                               begin=target, end=target)
        try:
            self.u.emu_start(self.base + start, target, count=200)
        finally:
            self.u.hook_del(stop)
        self.assertEqual(self.u.reg_read(arm.UC_ARM64_REG_PC), target)

    def test_temporary_heap_only_expands_for_1440p_and_4k(self):
        for dimensions in LARGER + FALLBACK:
            for site, original, expanded in ((0x35630, 0x57800000, 0x5D400000),
                                             (0x35650, 0x02400000, 0x08000000)):
                with self.subTest(dimensions=dimensions, site=hex(site)):
                    self.prepare(dimensions)
                    before = self.snapshot()
                    before[arm.UC_ARM64_REG_X21] = expanded if dimensions in ((2560, 1440), (3840, 2160)) else original
                    self.execute(site, HOOKS[site])
                    self.assertEqual(self.snapshot(), before)

    def test_mode_records_and_every_other_register(self):
        for dimensions in LARGER + FALLBACK:
            with self.subTest(dimensions=dimensions):
                expected = self.prepare(dimensions)
                before = self.snapshot()
                before[arm.UC_ARM64_REG_X8] = expected[0x40]
                if dimensions in LARGER:
                    for offset in (0x4C, 0x50, 0x64, 0x68):
                        struct.pack_into('<I', expected, offset, dimensions[0])
                    for offset in (0x54, 0x58, 0x6C, 0x70):
                        struct.pack_into('<I', expected, offset, dimensions[1])
                self.execute(0x9BDAC, HOOKS[0x9BDAC])
                self.assertEqual(self.u.mem_read(self.obj, len(expected)), expected)
                self.assertEqual(self.snapshot(), before)

    def test_crop_and_draw_normalization_preserve_registers_flags_and_vectors(self):
        for dimensions in LARGER + FALLBACK:
            chosen = dimensions if dimensions in LARGER else (1280, 720)
            for site in (0x4A3D8, 0x15270, 0x152AC, 0x152D8):
                with self.subTest(dimensions=dimensions, site=hex(site)):
                    record = self.prepare(dimensions)
                    before = self.snapshot()
                    if site == 0x4A3D8:
                        before[arm.UC_ARM64_REG_X3], before[arm.UC_ARM64_REG_X4] = chosen
                    else:
                        value = chosen[int(site == 0x152D8)]
                        before[arm.UC_ARM64_REG_X8] = struct.unpack('<I', struct.pack('<f', value))[0]
                    self.execute(site, HOOKS[site])
                    self.assertEqual(self.snapshot(), before)
                    self.assertEqual(self.u.mem_read(self.obj, len(record)), record)

    def test_original_allocator_reads_both_records_and_reduced_targets(self):
        # Execute the original consumer, rather than recoding its field selection.
        for dimensions in LARGER:
            self.prepare(dimensions)
            self.execute(0x9BDAC, HOOKS[0x9BDAC])
            self.u.mem_write(self.obj + 0x100, struct.pack('<Q', self.obj))
            for alternate in (0, 1):
                for selector in (0, 1):
                    for width_divisor, height_divisor in ((1, 1), (2, 2), (4, 4), (8, 8), (2, 4)):
                        with self.subTest(dimensions=dimensions, alternate=alternate,
                                          selector=selector, divisors=(width_divisor, height_divisor)):
                            self.u.mem_write(self.obj + 0x40, bytes([alternate]))
                            self.u.mem_write(self.obj + 0x74, struct.pack('<I', selector))
                            self.u.mem_write(self.obj + 0x178, struct.pack('<II', width_divisor, height_divisor))
                            self.u.reg_write(arm.UC_ARM64_REG_X21, self.obj + 0x100)
                            self.u.reg_write(arm.UC_ARM64_REG_X23, self.obj + 0x180)
                            self.execute(0xA868, 0xA89C)
                            self.assertEqual(self.u.reg_read(arm.UC_ARM64_REG_W0), dimensions[0] // width_divisor)
                            self.assertEqual(self.u.reg_read(arm.UC_ARM64_REG_W1), dimensions[1] // height_divisor)

    def test_normalization_accepts_only_dimension_dependent_target_pointers(self):
        for target in self.targets + [0, self.targets[0] ^ (1 << 32), 0xABCDEF123400]:
            for site in (0x15270, 0x152AC, 0x152D8):
                with self.subTest(target=hex(target), site=hex(site)):
                    record = self.prepare((2560, 1440))
                    self.u.mem_write(self.stack + 0x8008, struct.pack('<Q', target))
                    before = self.snapshot()
                    scaled = {self.targets[i] for i in range(33) if (0x1FA01FFFF >> i) & 1 and i != 7}
                    width, height = (2560, 1440) if target in scaled else (1280, 720)
                    value = height if site == 0x152D8 else width
                    before[arm.UC_ARM64_REG_X8] = struct.unpack('<I', struct.pack('<f', value))[0]
                    self.execute(site, HOOKS[site])
                    self.assertEqual(self.snapshot(), before)
                    self.assertEqual(self.u.mem_read(self.obj, len(record)), record)
                    self.assertEqual(self.u.mem_read(self.obj + 0x300, 33 * 8), struct.pack('<33Q', *self.targets))

    def test_missing_target_table_keeps_original_normalization(self):
        self.prepare((3840, 2160))
        self.u.mem_write(self.base + 0xA30C78, bytes(8))
        self.execute(0x15270, 0x15274)
        self.assertEqual(self.u.reg_read(arm.UC_ARM64_REG_W8), 0x44A00000)

    def test_render_preference_preserves_logic_registers_and_compare_semantics(self):
        for logic in (0, 30, 60, 120):
            for requested in (0, 30, 60, 120, 0xFFFFFFFF):
                for preference in (0, 30, 60, 1, 120, 0xFFFFFFFF):
                    with self.subTest(logic=logic, requested=requested, preference=preference):
                        self.prepare((1280, 720))
                        self.u.mem_write(self.base + self.ctx.state + 0x108, struct.pack('<I', preference))
                        self.u.reg_write(arm.UC_ARM64_REG_X0, 0x0123456700000000 | logic)
                        self.u.reg_write(arm.UC_ARM64_REG_X1, 0x89ABCDEF00000000 | requested)
                        before = self.snapshot()
                        selected = preference if logic == 60 and preference in (30, 60) else requested
                        if logic == 60 and preference in (30, 60):
                            before[arm.UC_ARM64_REG_X1] = selected
                        # Independent flags for the original unsigned/signed 32-bit subtraction.
                        result = (selected - 60) & 0xFFFFFFFF
                        n, z, c = result >> 31, int(result == 0), int(selected >= 60)
                        v = int(bool((selected ^ 60) & (selected ^ result) & 0x80000000))
                        before[arm.UC_ARM64_REG_NZCV] = (n << 31) | (z << 30) | (c << 29) | (v << 28)
                        self.execute(0x36450, 0x36454)
                        self.assertEqual(self.snapshot(), before)

    def native_mode(self, logic, requested, preference):
        self.prepare((1280, 720))
        self.u.mem_write(self.obj, bytes(0x100))
        self.u.mem_write(self.base + self.ctx.state + 0x108, struct.pack('<I', preference))
        self.u.reg_write(arm.UC_ARM64_REG_W0, logic)
        self.u.reg_write(arm.UC_ARM64_REG_W1, requested)
        self.u.reg_write(arm.UC_ARM64_REG_LR, self.base + 0x36478)
        self.execute(0x36450, 0x36478)
        mode = struct.unpack('<I', self.u.mem_read(self.obj + 0x3C, 4))[0]
        self.u.mem_write(self.obj + 0x28, struct.pack('<I', mode))
        self.u.reg_write(arm.UC_ARM64_REG_W10, mode)
        self.execute(0x35FC4, 0x35FD4)
        return mode, self.u.reg_read(arm.UC_ARM64_REG_W1)

    def test_native_counter_and_draw_gate_preserve_logic_rate(self):
        # Both 60-Hz logic paths span sixty vsyncs: 60 presents * 1 or 30 * 2.
        # Native 30-Hz scenes still perform 30 logic iterations and 30 * 2 presents.
        cases = ((60, 30, 0, 3, 60, 30, 2), (60, 60, 0, 2, 60, 60, 1),
                 (60, 30, 60, 2, 60, 60, 1), (60, 60, 30, 3, 60, 30, 2),
                 (30, 30, 30, 4, 30, 30, 2), (30, 30, 60, 4, 30, 30, 2),
                 (60, 30, 120, 3, 60, 30, 2))
        for logic, requested, preference, expected_mode, loops, expected_presents, expected_interval in cases:
            with self.subTest(logic=logic, requested=requested, preference=preference):
                mode, interval = self.native_mode(logic, requested, preference)
                self.assertEqual((mode, interval), (expected_mode, expected_interval))
                presents = 0
                for _ in range(loops):
                    self.u.reg_write(arm.UC_ARM64_REG_X8, self.obj)
                    self.u.reg_write(arm.UC_ARM64_REG_W9, mode)
                    self.execute(0x35FE4, 0x36000)
                    self.u.reg_write(arm.UC_ARM64_REG_W0, 1)
                    self.u.reg_write(arm.UC_ARM64_REG_LR, self.base + 0x36444)
                    self.execute(0x36370, 0x36444)
                    presents += self.u.mem_read(self.obj + 0x40, 1)[0]
                self.assertEqual(presents, expected_presents)
                self.assertEqual(presents * interval, 60)


if __name__ == '__main__':
    unittest.main()
