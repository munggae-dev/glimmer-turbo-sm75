// Host-only checks for the per-slot embedding cache. No CUDA or model files needed.
#include "glimmer-vision.h"
#include <cassert>
#include <limits>

int main() {
    glimmer_vision::image_cache slot, other;
    const std::string a(64, 'a'), b(64, 'b'), c(64, 'c');
    float data[] = {1, 2, 3, 4};
    assert(!slot.elements(a.c_str(), 2, 2));
    slot.set_limit(2 * sizeof(data));
    other.set_limit(2 * sizeof(data));
    const size_t n = slot.elements(a.c_str(), 2, 2);
    assert(n == 4);
    assert(!slot.elements(nullptr, 2, 2));
    assert(!slot.elements("", 2, 2));
    assert(!slot.elements("not-a-digest", 2, 2));
    assert(!slot.elements((a + "+frame0").c_str(), 2, 2));
    assert(!slot.elements(std::string(64, 'x').c_str(), 2, 2));
    assert(!slot.elements(a.c_str(), 2, 0));
    assert(!slot.elements(a.c_str(), 0, 2));
    assert(!slot.elements(a.c_str(), std::numeric_limits<size_t>::max(), 2));
    assert(!slot.elements(a.c_str(), 5, 2));
    assert(!slot.insert(a.c_str(), 9, data));
    assert(!slot.find(a.c_str(), n));
    assert(slot.insert(a.c_str(), n, data));
    data[0] = 5;
    assert(!other.find(a.c_str(), n));
    assert(slot.insert(b.c_str(), n, data));
    assert(!slot.find(a.c_str(), 2));
    assert(slot.find(a.c_str(), n)[0] == 1);
    assert(slot.insert(c.c_str(), n, data)); // B was least recently used.
    assert(!slot.find(b.c_str(), n));
    assert(slot.find(c.c_str(), n)[0] == 5);
    assert(slot.find(a.c_str(), n)[3] == 4);
    slot.clear();
    assert(!slot.find(a.c_str(), n));
    assert(slot.insert(b.c_str(), n, data));
    slot.set_limit(0);
    assert(!slot.find(b.c_str(), n));
}
