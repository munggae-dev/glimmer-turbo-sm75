// Compare expanded KV attention with the original W4 position mask on SM75.
#include "common-launch.cuh"
#include "smallops-fattn.cuh"

#include <cstdio>
#include <cstdlib>
#include <vector>

static void check(cudaError_t error) {
    if (error != cudaSuccess) {
        fprintf(stderr, "%s\n", cudaGetErrorString(error));
        exit(2);
    }
}

template <class T>
static T * alloc(size_t count) {
    T * p = nullptr;
    check(cudaMalloc(&p, count*sizeof(T)));
    return p;
}

static __device__ unsigned mix_bits(unsigned x) {
    x = (x ^ (x >> 16))*0x7feb352du;
    x = (x ^ (x >> 15))*0x846ca68bu;
    return x ^ (x >> 16);
}

static __global__ void init_cache(char * ptr, unsigned seed) {
    const unsigned i = threadIdx.x + blockIdx.x*blockDim.x;
    char * block = ptr + 34*i;
    const unsigned x = mix_bits(i + seed);
    *reinterpret_cast<half *>(block) = __float2half((1.f + float(x%1024)/1024.f)/128.f);
    for (int j = 0; j < 32; ++j) {
        block[j + 2] = char(mix_bits(x + j));
    }
}

static __global__ void init_queries(so_query * q, float4 * gate) {
    const unsigned i = threadIdx.x + blockIdx.x*blockDim.x;
    for (int p = 0; p < 2; ++p) {
        for (int b = 0; b < 4; ++b) {
            for (int k = 0; k < 32; ++k) {
                const unsigned x = mix_bits(((i*2 + p)*4 + b)*32 + k);
                q[i].q[p][b][k] = make_uint4(x, mix_bits(x + 1), mix_bits(x + 2), mix_bits(x + 3));
            }
        }
    }
    for (int h = 0; h < 16; ++h) {
        q[i].s[h] = .000045f;
    }
    for (int j = 0; j < 512; ++j) {
        gate[i*512 + j] = make_float4(0.f, 1.f, -1.f, 2.f);
    }
}

static __global__ void compare(const float * a, const float * b, unsigned * errors) {
    const int i = blockIdx.x*blockDim.x + threadIdx.x;
    if (!isfinite(a[i]) || __float_as_uint(a[i]) != __float_as_uint(b[i])) {
        atomicAdd(errors, 1u);
    }
}

constexpr int capacity = 131072;
constexpr int max_rows = 1536;

int main() {
    auto k = alloc<char>(capacity*SO_ROW);
    auto v = alloc<char>(capacity*SO_ROW);
    auto q = alloc<so_query>(max_rows*2);
    auto gate = alloc<float4>(max_rows*1024);
    auto pos = alloc<int32_t>(capacity);
    auto query = alloc<int32_t>(max_rows);
    auto expanded = alloc<so_tile>(2*capacity/SO_NB);
    auto visibility = alloc<uint8_t>((capacity/SO_NB)*(max_rows/4));
    // The tested shapes all use at most five reduction partitions.
    auto parts = alloc<float>(max_rows*4096*5);
    auto meta = alloc<float2>(max_rows*32*5);
    auto ref = alloc<float4>(max_rows*1024);
    auto out = alloc<float4>(max_rows*1024);
    auto errors = alloc<unsigned>(1);
    check(cudaMemset(errors, 0, sizeof(unsigned)));
    init_cache<<<capacity/32, 256>>>(k, 717);
    init_cache<<<capacity/32, 256>>>(v, 311);
    init_queries<<<max_rows/128, 256>>>(q, gate);
    const float scale = 0.08838834764831845f;
    long long count = 0;
    for (int cells : {2048, 2112, 3584, 49152, capacity}) {
        const int nb = cells/SO_NB;
        smallops_expand_kv<<<dim3(nb, 2), 256>>>(expanded, k, v, nb);
        for (int rows : {256, 257, max_rows}) {
            int chunks = so_attn_chunks(rows, nb);
            if (chunks > 5) {
                return 2;
            }
            for (int layout = 0; layout < 4; ++layout) {
                const int window = layout == 1 ? 2048 : 0;
                std::vector<int32_t> kp(cells), qp(rows);
                for (int i = 0; i < cells; ++i) {
                    kp[i] = i;
                    if (layout == 1) kp[i] = i%31 ? (i + 147)%cells : -1;
                    if (layout == 2) kp[i] = int((int64_t(i)*104729)%cells);
                    if (layout == 3) kp[i] = -1;
                }
                for (int j = 0; j < rows; ++j) {
                    qp[j] = layout == 2 ? (j*91)%cells : cells - rows + j;
                }
                check(cudaMemcpy(pos, kp.data(), cells*sizeof(int32_t), cudaMemcpyHostToDevice));
                check(cudaMemcpy(query, qp.data(), rows*sizeof(int32_t), cudaMemcpyHostToDevice));
                auto combine = [&](float4 * dst) {
                    smallops_attn_combine<true><<<rows*4, 256>>>(
                        reinterpret_cast<float4 *>(parts), meta, gate, dst, rows*32, chunks);
                };
                smallops_attn_maskfree<4, false><<<dim3(chunks, (rows + 3)/4, 2), 128>>>(
                    q, k, v, pos, query, window, parts, meta, rows, nb, scale, so_blocks{});
                combine(ref);
                for (int w : {4, 8}) {
                    const dim3 grid(chunks, (rows + w - 1)/w, 2);
                    const dim3 bounds((nb + 3)/4, 4);
                    if (w == 4) {
                        smallops_visibility<4><<<bounds, 128>>>(pos, query, window, rows, nb, visibility);
                        smallops_attn_expanded<4><<<grid, 128>>>(
                            q, expanded, visibility, pos, query, window, parts, meta, rows, nb, scale);
                    } else {
                        smallops_visibility<8><<<bounds, 128>>>(pos, query, window, rows, nb, visibility);
                        smallops_attn_expanded<8><<<grid, 256>>>(
                            q, expanded, visibility, pos, query, window, parts, meta, rows, nb, scale);
                    }
                    combine(out);
                    compare<<<rows*16, 256>>>(reinterpret_cast<float *>(ref), reinterpret_cast<float *>(out), errors);
                    check(cudaGetLastError());
                    count += rows*4096;
                }
            }
        }
    }
    unsigned failed;
    check(cudaMemcpy(&failed, errors, sizeof(unsigned), cudaMemcpyDeviceToHost));
    printf("Expanded KV: %u mismatches in %lld outputs\n", failed, count);
    if (failed) {
        return 1;
    }

    // Give every group of four queries a disjoint, interleaved list of KV blocks.
    // Equal partition boundaries keep the W4 reduction order identical. The last
    // group may be partial and one sequence can have no visible cells.
    constexpr int nb = 120;
    constexpr int cells = nb*SO_NB;
    constexpr int chunks = 5;
    constexpr int max_groups = 8;
    auto mask = alloc<half>(32*cells);
    auto lists = alloc<int32_t>(max_groups + 4*(1 + nb));
    count = 0;
    for (int slots : {2, 3, 4}) {
        for (int rows : {31, 32}) {
            const int groups = (rows + 3)/4;
            for (int empty : {-1, 0}) {
                std::vector<int32_t> layout(groups + slots*(1 + nb));
                std::vector<half> dense(rows*cells, __float2half(-INFINITY));
                for (int slot = 0; slot < slots; ++slot) {
                    if (slot == empty) continue;
                    auto & length = layout[groups + slot];
                    for (int b = slot; b < nb; b += slots) {
                        layout[groups + slots + slot*nb + length++] = b;
                    }
                }
                for (int i = 0; i < rows; ++i) {
                    int slot = (i/4)%slots;
                    layout[i/4] = slot;
                    if (slot == empty) continue;
                    for (int j = 0; j < cells; ++j) {
                        if ((j/SO_NB)%slots == slot && (i+j)%11 != 0) {
                            dense[i*cells+j] = __float2half(0.f);
                        }
                    }
                }
                check(cudaMemcpy(mask, dense.data(), dense.size()*sizeof(half), cudaMemcpyHostToDevice));
                check(cudaMemcpy(lists, layout.data(), layout.size()*sizeof(int32_t), cudaMemcpyHostToDevice));
                const dim3 grid(chunks, groups, 2);
                smallops_attn<4, false><<<grid, 128>>>(
                    q, k, v, mask, cells, parts, meta, rows, nb, scale, so_blocks{});
                smallops_attn_combine<true><<<rows*4, 256>>>(
                    reinterpret_cast<float4 *>(parts), meta, gate, ref, rows*32, chunks);
                smallops_attn<4, true><<<grid, 128>>>(
                    q, k, v, mask, cells, parts, meta, rows, nb, scale, so_blocks{lists, groups, slots});
                smallops_attn_combine<true><<<rows*4, 256>>>(
                    reinterpret_cast<float4 *>(parts), meta, gate, out, rows*32, chunks);
                compare<<<rows*16, 256>>>(reinterpret_cast<float *>(ref), reinterpret_cast<float *>(out), errors);
                check(cudaGetLastError());
                count += rows*4096;
            }
        }
    }
    check(cudaMemcpy(&failed, errors, sizeof(unsigned), cudaMemcpyDeviceToHost));
    printf("Per-sequence KV blocks: %u mismatches in %lld outputs\n", failed, count);
    return failed ? 1 : 0;
}
