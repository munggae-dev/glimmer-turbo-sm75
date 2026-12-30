// Compile-time boundary checks. No model or GPU needed.
#include "glimmer-swa.h"

using glimmer_swa::window;
using glimmer_swa::save_first_window;

static_assert(window{0, 578}.covers(379, 2048));
static_assert(!window{-1, -1}.covers(379, 2048));
static_assert(!window{1, 578}.covers(379, 2048));
static_assert(!window{0, 377}.covers(379, 2048));
static_assert(!window{0, 578}.covers(0, 2048));
static_assert(window{1788, 3834}.covers(3835, 2048));
static_assert(!window{1789, 4161}.covers(3835, 2048));
static_assert(!window{593, 4161}.covers(2043, 2048));
static_assert(window{0, 1681}.covers(1681, 2048));

// Only an existing boundary, no later than the end of the first window.
static_assert(save_first_window(1682, 2560, 4096, 2048, 1536, 146, 31));
static_assert(save_first_window(2048, 3072, 8192, 2048, 1024, 0, 3));
static_assert(save_first_window(1670, 2182, 4096, 2048, 512, 134, 22));
static_assert(!save_first_window(146, 1682, 4096, 2048, 1536, 0, 32));
static_assert(!save_first_window(2049, 3072, 4096, 2048, 1536, 146, 31));
static_assert(!save_first_window(1681, 2560, 4096, 2048, 1536, 1682, 30));
static_assert(!save_first_window(1682, 2560, 4096, 2048, 1536, 146, 2));
static_assert(!save_first_window(1682, 2560, 16384, 2048, 1536, 146, 31));
static_assert(!save_first_window(1682, 2560, 3072, 2048, 1536, 146, 31));

// Branch and lifetime checks for the deterministic part of the copy policy.
#include "glimmer-prefix.h"

using glimmer_prefix::action;
using glimmer_prefix::decide;
using glimmer_prefix::split;

// Reserve the final logits row on both branches.
static_assert(split(3835, 4096, 4096, 146, 0) == 3835);
static_assert(split(768, 768, 768, -1, 0) == 767);
static_assert(split(512, 512, 900, 510, 0) == 511);
static_assert(split(512, 900, 512, 511, 0) == 511);
static_assert(split(512, 900, 512, 512, 0) == 0);
static_assert(split(512, 900, 900, -1, 512) == 0);
static_assert(split(0, 900, 900, -1, 0) == 0);

// Ignore stale slot history and release waiters on task replacement or overshoot.
static_assert(decide(true, true, false, 8000, 2000) == action::wait);
static_assert(decide(true, false, true, 1999, 2000) == action::wait);
static_assert(decide(true, false, true, 2000, 2000) == action::copy);
static_assert(decide(true, false, true, 2001, 2000) == action::fallback);
static_assert(decide(false, false, true, 2000, 2000) == action::fallback);
static_assert(decide(true, false, false, 2000, 2000) == action::fallback);

// The stored SWA window can lose older, masked rows without losing coverage.
static_assert(window{1787, 3834}.covers(3835, 2048));
static_assert(!window{1789, 3834}.covers(3835, 2048));
static_assert(!window{1787, 3833}.covers(3835, 2048));
