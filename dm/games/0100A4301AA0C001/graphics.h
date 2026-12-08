// MGS2 player settings shared by the loader and the NVN presentation backend.
// Pure C: validation and sampler eligibility can be checked without an Apple SDK.
#pragma once
#include <string.h>

#define DM_MGS2_MAIN_BUILD "96fd1d180978c2ffedfbb7183ad38809"
enum { DM_MGS2_STATE_WIDTH = 0x100, DM_MGS2_STATE_HEIGHT = 0x104, DM_MGS2_STATE_FPS = 0x108 };

static inline int dm_mgs2_program(const char *game_id, const char *program) {
    return game_id && (!strcmp(game_id, "0100A4301AA0C001") ||
        (!strcmp(game_id, "0100A4301AA0C000") && program && !strcmp(program, "1")));
}

// Invalid input leaves the output untouched, so the caller can keep its safe default.
static inline int dm_mgs2_resolution(const char *value, unsigned *width, unsigned *height) {
    unsigned w, h;
    if (!value || !strcmp(value, "720")) { w = 1280; h = 720; }
    else if (!strcmp(value, "1080")) { w = 1920; h = 1080; }
    else if (!strcmp(value, "1440")) { w = 2560; h = 1440; }
    else if (!strcmp(value, "2160")) { w = 3840; h = 2160; }
    else return 0;
    *width = w; *height = h; return 1;
}

// Select the game's native render cadence; its simulation-rate argument is kept.
// Zero preserves per-scene choices, including the native 30 Hz sequences.
static inline int dm_mgs2_render_fps(const char *value) {
    if (!value || !strcmp(value, "original")) return 0;
    if (!strcmp(value, "30")) return 30;
    if (!strcmp(value, "60")) return 60;
    return -1;
}

// Zero keeps the game's sampler. Negative means malformed input, never a request
// to disable filtering. Numeric values are exact choices, not atoi prefixes.
static inline int dm_mgs2_anisotropy(const char *value) {
    if (!value || !strcmp(value, "original")) return 0;
    if (!strcmp(value, "1")) return 1;
    if (!strcmp(value, "2")) return 2;
    if (!strcmp(value, "4")) return 4;
    if (!strcmp(value, "8")) return 8;
    if (!strcmp(value, "16")) return 16;
    return -1;
}

static inline int dm_mgs2_vsync(const char *value) {
    if (!value || !strcmp(value, "1")) return 1;
    if (!strcmp(value, "0")) return 0;
    return -1;
}

// NVN min filters 3/5 are linear within each mip, with nearest/linear mip choice.
// The caller proves that the paired texture is a single-sample color texture.
// Nearest, comparison, reduction and unmipped samplers keep their original state.
static inline int dm_mgs2_anisotropy_eligible(unsigned min_filter, unsigned mag_filter,
        unsigned comparison, unsigned reduction, unsigned levels, int color, unsigned samples) {
    return (min_filter == 3 || min_filter == 5) && mag_filter == 1 &&
        !comparison && !reduction && levels > 1 && color && samples <= 1;
}
