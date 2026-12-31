#include "glimmer-budget.h"
#include <cassert>

using glimmer_budget::controller;
using glimmer_budget::request;

int main() {
    controller c;
    for (int i = 0; i < 16; ++i) {
        assert(c.choose() == 16);
        c.observe(16, 4, 20000);
    }
    for (int i = 0; i < 4; ++i) {
        assert(c.choose() == 8);
        c.observe(8, 4, 15000);
    }
    assert(c.choose() == 8 && c.switches == 1);
    for (int i = 0; i < 32; ++i) {
        assert(c.choose() == 8);
        c.observe(8, 4, 15000);
    }
    assert(c.choose() == 16);
    c.observe(16, 12, 12000);
    assert(c.choose() == 16);
    c.observe(16, 12, 12000);
    c.observe(16, 12, 12000);
    c.observe(16, 12, 12000);
    assert(c.choose() == 16 && c.switches == 2);
    controller productive;
    for (int i = 0; i < 32; ++i) productive.observe(16, 7, 11000);
    assert(productive.choose() == 16 && productive.small.rounds == 0);
    controller weighted;
    for (int i = 0; i < 16; ++i) weighted.observe(16, 4, 20000);
    for (int i = 0; i < 4; ++i) weighted.observe(8, i%2 ? 7 : 1, 15000);
    assert(weighted.choose() == 8);

    // A 5% advantage is inside the hysteresis margin.
    controller close;
    for (int i = 0; i < 16; ++i) close.observe(16, 4, 20000);
    for (int i = 0; i < 4; ++i) close.observe(8, 4, 19000);
    assert(close.choose() == 16 && close.switches == 0);
    close.observe(8, 0, 15000);
    close.observe(8, 9, 15000);
    close.observe(8, 1, -1);
    assert(close.small.rounds == 4);

    request a, b;
    for (int i = 0; i < 16; ++i) {
        a.begin(true, 100);
        a.finish(4, 50100);
    }
    assert(a.begin(true, 1) == 8);
    assert(a.begin(false, 1) == 16);
    assert(b.begin(true, 1) == 16);
    a = {};
    assert(a.begin(true, 1) == 16);
}
