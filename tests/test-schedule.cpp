#include "glimmer-schedule.h"
#include <cassert>

using namespace glimmer_schedule;
static_assert(protect(4096, 512, 451, false));
static_assert(protect(2048, 1024, 512, false));
static_assert(!protect(4096, 512, 451, true));
static_assert(!protect(2047, 512, 450, false));
static_assert(!protect(4096, 2049, 128, false));
static_assert(!protect(4096, 1900, 1400, false));
static_assert(may_yield(1536, 768, 1536, false));
static_assert(!may_yield(1535, 768, 1536, false));
static_assert(!may_yield(1536, 769, 1536, false));
static_assert(!may_yield(1536, 1, 1536, true));

int main() {
    turn t{4, 8, 6};
    assert(!t.take(4, 9));
    assert(!t.take(5, 8));
    for (int i = 0; i < 6; ++i) assert(t.take(4, 8));
    assert(!t.take(4, 8));
}
