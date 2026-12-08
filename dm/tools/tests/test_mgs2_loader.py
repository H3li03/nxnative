"""Exercise the loader's actual graphics-state functions without Apple/game files.

The compiled fixture verifies the build gate, launcher values and state writes;
it does not claim that a Metal frame or the original game has been executed.
"""
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import unittest

repo = Path(__file__).resolve().parents[3]


def function(source, name):
    match = re.search(r'^(?:static )?void ' + name + r'\([^\n]*\) \{.*?^\}', source, re.M | re.S)
    if not match:
        raise AssertionError(f'loader function {name} missing')
    return match[0]


class GraphicsState(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        compiler = shutil.which('cc')
        if not compiler:
            raise unittest.SkipTest('a C compiler is required')
        cls.temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.temp.cleanup)
        path = Path(cls.temp.name)
        source = (repo / 'dm/host/loader.c').read_text()
        fixture = r'''
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <stdarg.h>
#include "dm/games/graphics_profiles.h"
static const char *profile = "0100A4301AA0C001";
#define DM_GAME_ID profile
#define DM_GAME_FPS_TARGET 0
static char message[1024];
#define LOG(...) ((void)snprintf(message, sizeof message, __VA_ARGS__))
static void die(const char *format, ...) {
    va_list ap; va_start(ap, format); vfprintf(stderr, format, ap); va_end(ap);
    exit(71);
}
typedef struct {
    const char *name, *build_id;
    uint8_t *base;
    uint64_t size, fps_state_off, key_page_off, key_page_size;
    uint32_t step_max, render_scale_max;
    int mgs2_graphics, mgs2_frame_rate;
} module_t;
static uint8_t *dm_fps_state;
static int dm_fps_step_max, g_mgs2_graphics, g_mgs2_frame_rate;
static const char *g_fps_mod;
static float g_render_scale_max = 1.0f;
void mtl_present_screen(uint32_t w, uint32_t h) { (void)w; (void)h; }
'''
        fixture += function(source, 'install_fps_state') + '\n'
        fixture += function(source, 'dm_fps_state_apply') + '\n'
        fixture += r'''
#define CHECK(c) do { if (!(c)) { fprintf(stderr, "check failed at %d: %s\n", __LINE__, #c); return 1; } } while (0)
int main(int argc, char **argv) {
    uint8_t storage[0x1000]; memset(storage, 0xA5, sizeof storage);
    module_t m = { .name="main", .build_id=DM_MGS2_MAIN_BUILD,
        .base=storage, .size=sizeof storage, .fps_state_off=0x200,
        .key_page_off=0x100, .key_page_size=0x100, .mgs2_graphics=1, .mgs2_frame_rate=1 };
    unsetenv("DM_PROGRAM");
    if (argc > 1) {
        if (!strcmp(argv[1], "build")) m.build_id="00000000000000000000000000000000";
        if (!strcmp(argv[1], "module")) m.name="sdk";
        if (!strcmp(argv[1], "program")) profile="0100A4301AA0C000";
        if (!strcmp(argv[1], "bounds")) m.size=m.fps_state_off + DM_MGS2_STATE_FPS;
        install_fps_state(&m);
        return 2;  // every above case must be rejected
    }
    install_fps_state(&m);
    CHECK(dm_fps_state == storage + 0x200);
    const char *values[] = { NULL, "720", "1080", "1440", "2160", "0", "2160junk", "-1", "99999999999999999" };
    const uint32_t heights[] = { 720, 720, 1080, 1440, 2160, 720, 720, 720, 720 };
    setenv("DM_FPS_TARGET", "30", 1);  // graphics alone must never enable host simulation stepping
    unsetenv("DM_MGS2_RENDER_FPS");
    for (unsigned i=0; i<sizeof values/sizeof *values; i++) {
        if (values[i]) setenv("DM_MGS2_RESOLUTION", values[i], 1); else unsetenv("DM_MGS2_RESOLUTION");
        dm_fps_state_apply();
        uint32_t width, height; float target;
        memcpy(&width, dm_fps_state + DM_MGS2_STATE_WIDTH, sizeof width);
        memcpy(&height, dm_fps_state + DM_MGS2_STATE_HEIGHT, sizeof height);
        memcpy(&target, dm_fps_state, sizeof target);
        CHECK(height == heights[i] && width == heights[i] * 16 / 9 && target == 0.0f);
        for (unsigned n=0; n<sizeof storage; n++) {
            if (n>=0x200 && n<0x204) continue;
            if (n>=0x200+DM_MGS2_STATE_WIDTH && n<0x200+DM_MGS2_STATE_FPS+4) continue;
            CHECK(storage[n] == 0xA5);
        }
    }
    const char *rates[] = { "original", "30", "60", "120", "144", "0", "60x", "-1" };
    const uint32_t expected[] = { 0, 30, 60, 0, 0, 0, 0, 0 };
    for (unsigned i=0; i<sizeof rates/sizeof *rates; i++) {
        uint32_t fps; float target;
        setenv("DM_MGS2_RENDER_FPS", rates[i], 1); dm_fps_state_apply();
        memcpy(&fps, dm_fps_state + DM_MGS2_STATE_FPS, sizeof fps);
        memcpy(&target, dm_fps_state, sizeof target);
        CHECK(fps == expected[i] && target == 0.0f);
    }
    g_mgs2_frame_rate=0;
    setenv("DM_MGS2_RENDER_FPS", "60", 1); dm_fps_state_apply();
    uint32_t fps; memcpy(&fps, dm_fps_state + DM_MGS2_STATE_FPS, sizeof fps);
    CHECK(fps == 0);  // old graphics-only rewrites cannot advertise timing control
    // The collection's program 1 uses the same reviewed build, program 0 does not.
    profile="0100A4301AA0C000"; setenv("DM_PROGRAM", "1", 1);
    install_fps_state(&m);
    CHECK(g_mgs2_graphics);
    return 0;
}
'''
        (path / 'loader_fixture.c').write_text(fixture)
        cls.binary = path / 'loader_fixture'
        subprocess.run([compiler, '-std=gnu11', '-Wall', '-Wextra', '-Werror',
                        '-I', str(repo), str(path / 'loader_fixture.c'), '-o', str(cls.binary)],
                       check=True, capture_output=True, text=True)

    def test_graphics_state_after_launcher(self):
        result = subprocess.run([str(self.binary)], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_build_module_program_and_bounds_gate(self):
        for case in ('build', 'module', 'program', 'bounds'):
            with self.subTest(case=case):
                result = subprocess.run([str(self.binary), case], capture_output=True, text=True)
                self.assertEqual(result.returncode, 71, result.stderr)
                self.assertIn('MGS2 graphics', result.stderr)


if __name__ == '__main__':
    unittest.main()
