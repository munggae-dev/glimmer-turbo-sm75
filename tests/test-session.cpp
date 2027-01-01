// Host checks against the server's token container and snapshot format.
#include "glimmer-session.h"

#include <cassert>
#include <filesystem>
#include <fstream>

namespace fs = std::filesystem;
using namespace glimmer_session;

static_assert(capture_end(4095, 4096) == 4095);
static_assert(capture_end(16382, 16383) == 16382);
static_assert(capture_end(16383, 16384) == 16256);
static_assert(capture_end(32767, 32768) == 32640);
static_assert(capture_end(16000, 32768) == 16000);

static snapshot item(int key, int n = 4) {
    snapshot s;
    s.tokens.assign(n, key);
    s.kv.main.assign(16, 8);
    s.kv.drft.assign(8, 16);
    return s;
}

int main(int argc, char ** argv) {
    assert(argc == 2);
    const fs::path dir = argv[1];
    assert(fs::is_empty(dir));
    const server_tokens first(llama_tokens(6, 1), false);
    const server_tokens second(llama_tokens(6, 2), true);
    const server_tokens third(llama_tokens(6, 3), false);
    const size_t unit = item(1).bytes();
    cache ram;
    assert(!ram.put(item(1)));
    ram.reset(unit * 2);
    assert(ram.put(item(1)) && ram.put(item(2)));
    assert(!ram.best(first, 4, 5) && !ram.best(first, 0, 3));
    assert(ram.best(first, 0, 5));
    assert(ram.put(item(3)) && !ram.best(second, 0, 5));
    assert(ram.best(third, 0, 5));
    assert(ram.put(item(3)) && ram.size() == unit * 2);
    assert(!ram.put(item(1, 40)) && ram.size() == unit * 2);
    ram.reset(3 * unit);
    assert(ram.put(item(1)) && ram.put(item(1, 5)));
    assert(ram.best(first, 0, 5)->tokens.size() == 5);
    ram.discard_front();
    assert(ram.best(first, 0, 5)->tokens.size() == 4);
    ram.reset(0);
    assert(!ram.best(first, 0, 5) && !ram.size());

#ifdef __linux__
    warm_cache disk;
    const auto id = dir / "prefix.id";
    const auto kv = dir / "prefix.kv";
    disk.reset(argv[1], mib, "model-a");
    assert(!disk.match(first, 5));
    auto s = item(1);
    s.spec.assign(3, 12);
    std::ofstream(id) << "4 " << hash_sha256_hex(s.tokens.data(), 4*sizeof(llama_token)) << "\n";
    fs::permissions(id, fs::perms::owner_read | fs::perms::owner_write);
    assert(!disk.match(second, 5) && !disk.match(first, 3) && disk.match(first, 5) == 4);
    assert(!disk.save(item(2)) && disk.save(s));
    snapshot loaded;
    assert(disk.load(loaded));
    assert(loaded.kv.main == s.kv.main && loaded.kv.drft == s.kv.drft && loaded.spec == s.spec);
    disk.reset(argv[1], mib, "model-b");
    assert(disk.match(first, 5) == 4 && !disk.load(loaded));
    disk.reset(argv[1], 32, "model-a");
    assert(disk.match(first, 5) == 4 && !disk.load(loaded) && !disk.save(s));
    disk.reset(argv[1], mib, "model-a");
    assert(disk.match(first, 5) == 4 && disk.load(loaded));
    std::fstream(kv, std::ios::in | std::ios::out | std::ios::binary).seekp(-1, std::ios::end).put(0);
    assert(!disk.load(loaded));
    assert(disk.save(s));
    fs::resize_file(kv, 8);
    assert(!disk.load(loaded));
    fs::remove(kv);
    fs::create_symlink(id, kv);
    assert(!disk.load(loaded));
#endif
}
