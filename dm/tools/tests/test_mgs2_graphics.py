"""Exercise the production MGS2 profile parsers without an Apple SDK or game image."""

import ctypes
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest


class GraphicsProfile(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        compiler = shutil.which('cc') or shutil.which('gcc')
        if not compiler:
            raise unittest.SkipTest('a C compiler is required for the production header')
        cls.temporary = tempfile.TemporaryDirectory(prefix='mgs2-profile-')
        cls.addClassCleanup(cls.temporary.cleanup)
        directory = Path(cls.temporary.name)
        header = Path(__file__).resolve().parents[2] / 'games/0100A4301AA0C001/graphics.h'
        source = directory / 'profile.c'
        source.write_text('''#include "''' + str(header) + '''"
int program(const char *id, const char *index) { return dm_mgs2_program(id, index); }
int resolution(const char *s, unsigned *w, unsigned *h) { return dm_mgs2_resolution(s, w, h); }
int render_fps(const char *s) { return dm_mgs2_render_fps(s); }
int anisotropy(const char *s) { return dm_mgs2_anisotropy(s); }
int vsync(const char *s) { return dm_mgs2_vsync(s); }
int eligible(unsigned min, unsigned mag, unsigned cmp, unsigned reduction,
             unsigned levels, int color, unsigned samples) {
    return dm_mgs2_anisotropy_eligible(min, mag, cmp, reduction, levels, color, samples);
}
''')
        library = directory / ('profile.dylib' if sys.platform == 'darwin' else 'profile.so')
        shared = '-dynamiclib' if sys.platform == 'darwin' else '-shared'
        subprocess.run([compiler, '-std=c11', '-Wall', '-Wextra', '-Werror', '-pedantic',
                        '-fPIC', shared, str(source), '-o', str(library)], check=True,
                       capture_output=True, text=True)
        cls.lib = ctypes.CDLL(str(library))
        cls.lib.program.argtypes = [ctypes.c_char_p, ctypes.c_char_p]
        cls.lib.resolution.argtypes = [ctypes.c_char_p, ctypes.POINTER(ctypes.c_uint),
                                      ctypes.POINTER(ctypes.c_uint)]
        for name in ('render_fps', 'anisotropy', 'vsync'):
            getattr(cls.lib, name).argtypes = [ctypes.c_char_p]
        cls.lib.eligible.argtypes = [ctypes.c_uint] * 5 + [ctypes.c_int, ctypes.c_uint]
        for name in ('program', 'resolution', 'render_fps', 'anisotropy', 'vsync', 'eligible'):
            getattr(cls.lib, name).restype = ctypes.c_int

    def test_title_and_program_gating(self):
        for game, program, expected in (
            (b'0100A4301AA0C001', None, 1),
            (b'0100A4301AA0C001', b'0', 1),
            (b'0100A4301AA0C000', b'1', 1),
            (b'0100A4301AA0C000', None, 0),
            (b'0100A4301AA0C000', b'0', 0),
            (b'0100A4301AA0C000', b'01', 0),
            (b'0100A4301AA0C000', b'1extra', 0),
            (b'0100A4301AA0C002', b'1', 0),
            (b'0100a4301aa0c001', b'1', 0),
            (None, b'1', 0),
            (b'', None, 0),
        ):
            with self.subTest(game=game, program=program):
                self.assertEqual(self.lib.program(game, program), expected)

    def test_resolution_choices_and_atomic_rejection(self):
        for value, expected in ((None, (1280, 720)), (b'720', (1280, 720)),
                                (b'1080', (1920, 1080)), (b'1440', (2560, 1440)),
                                (b'2160', (3840, 2160))):
            with self.subTest(value=value):
                width, height = ctypes.c_uint(13), ctypes.c_uint(17)
                self.assertEqual(self.lib.resolution(value, ctypes.byref(width),
                                                     ctypes.byref(height)), 1)
                self.assertEqual((width.value, height.value), expected)
        for value in (b'', b'0', b'-1', b'1080p', b'1920x1080', b' 1080', b'1080 ',
                      b'1080\n', b'01080', b'4320', b'999999999999999999'):
            with self.subTest(invalid=value):
                width, height = ctypes.c_uint(13), ctypes.c_uint(17)
                self.assertEqual(self.lib.resolution(value, ctypes.byref(width),
                                                     ctypes.byref(height)), 0)
                self.assertEqual((width.value, height.value), (13, 17))

    def test_only_native_render_rates_are_accepted(self):
        for value, expected in ((None, 0), (b'original', 0), (b'30', 30), (b'60', 60)):
            with self.subTest(value=value):
                self.assertEqual(self.lib.render_fps(value), expected)
        for value in (b'', b'0', b'24', b'50', b'59.94', b'90', b'120', b'144',
                      b'unlocked', b'-1', b'60fps', b'60 ', b' 60', b'060'):
            with self.subTest(invalid=value):
                self.assertEqual(self.lib.render_fps(value), -1)

    def test_filter_and_vsync_values_are_strict(self):
        for value, expected in ((None, 0), (b'original', 0), (b'1', 1), (b'2', 2),
                                (b'4', 4), (b'8', 8), (b'16', 16)):
            with self.subTest(anisotropy=value):
                self.assertEqual(self.lib.anisotropy(value), expected)
        for value in (b'', b'0', b'3', b'32', b'-1', b'16x', b'16 ', b' 16', b'016'):
            with self.subTest(invalid_anisotropy=value):
                self.assertEqual(self.lib.anisotropy(value), -1)
        for value, expected in ((None, 1), (b'1', 1), (b'0', 0)):
            with self.subTest(vsync=value):
                self.assertEqual(self.lib.vsync(value), expected)
        for value in (b'', b'on', b'off', b'original', b'2', b'-1', b'1x', b'01', b'1 '):
            with self.subTest(invalid_vsync=value):
                self.assertEqual(self.lib.vsync(value), -1)

    def test_anisotropy_preserves_protected_sampler_classes(self):
        for min_filter in (3, 5):
            for levels in (2, 5, 9):
                for samples in (0, 1):
                    with self.subTest(min_filter=min_filter, levels=levels, samples=samples):
                        self.assertEqual(self.lib.eligible(min_filter, 1, 0, 0,
                                                           levels, 1, samples), 1)
            base = [min_filter, 1, 0, 0, 9, 1, 1]
            # Every safety condition independently disables the override.
            for position, values in ((0, (0, 1, 2, 4, 6, 0xFFFFFFFF)), (1, (0, 2)),
                                     (2, (1, 2)), (3, (1, 2)), (4, (0, 1)),
                                     (5, (0,)), (6, (2, 4, 8))):
                for value in values:
                    params = base.copy()
                    params[position] = value
                    with self.subTest(rejected_params=params):
                        self.assertEqual(self.lib.eligible(*params), 0)


if __name__ == '__main__':
    unittest.main()
