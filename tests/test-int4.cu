// Exercise the actual packed-weight, activation and matmul code on SM75.
// The activations have exactly unit quantization scale or are all zero.
#include "u4-kernels.cuh"
#include "glimmer-prefill.cuh"
#include "glimmer-tiled.cuh"
#include "llama-q4u.h"
#include <cmath>
#include <cstring>
#include <random>
#include <cstdio>
#include <cstdlib>

#define CHECK(call) do { cudaError_t rc = (call); if (rc != cudaSuccess) { \
    fprintf(stderr, "%s: %s\n", #call, cudaGetErrorString(rc)); exit(2); } } while (0)
template <typename T> T * device(size_t count) {
    T * p;
    CHECK(cudaMalloc(&p, count*sizeof(T)));
    return p;
}
template <int P, int G> int check(int cols) {
    constexpr int M=48, U=3, K=256*U, B=M*U, maxval=(1<<(4*P-1))-1;
    std::mt19937 rng(16575+cols);
    std::vector<uint8_t> raw(144*B), packed(133*B);
    std::vector<int> weights(M*K);
    std::vector<float> x(K*cols), result(M*cols);
    for (int i=0; i<B; ++i) {
        auto * b=raw.data()+144*i;
        b[1]=b[3]=0x3c; // d=dmin=1
        int offset=rng()%16;
        for (int j=0; j<4; ++j) { b[4+j]=1; b[8+j]=offset; b[12+j]=1+16*offset; }
        for (int j=0; j<256; ++j) {
            int n=rng()%16;
            b[16+j/64*32+j%32] |= n<<(4*(j/32%2));
            weights[i*256+j]=n-offset;
        }
    }
    if (!q4u_is_uniform(raw.data(), B)) exit(3);
    q4u_from_q4k(raw.data(),U,M/16,(uint32_t*)packed.data(),
                 (uint32_t*)(packed.data()+128*B),packed.data()+132*B);
    for (int i=0; i<cols*U; ++i) {
        if (i%23==5) continue;
        for (int j=0; j<256; ++j) x[i*256+j]=j==0 ? maxval : int(rng()%(maxval*2+1))-maxval;
    }
    auto * w=device<char>(packed.size());
    auto * in=device<float>(x.size());
    auto * out=device<float>(result.size());
    int sets=(cols+8*G-1)/(8*G);
    auto * act=device<u4_act<P>>(U*G*sets);
    CHECK(cudaMemcpy(w,packed.data(),packed.size(),cudaMemcpyHostToDevice));
    auto * tmp=device<uint32_t>(36*B);
    glimmer_restore_q4k<<<(B+7)/8,dim3(32,8)>>>(reinterpret_cast<uint8_t *>(w),tmp,U,B);
    CHECK(cudaGetLastError());
    std::vector<uint8_t> restored(raw.size());
    CHECK(cudaMemcpy(restored.data(),tmp,raw.size(),cudaMemcpyDeviceToHost));
    if(restored!=raw) { fprintf(stderr,"Q4_K roundtrip failed\n"); exit(4); }
    CHECK(cudaFree(tmp));
    CHECK(cudaMemcpy(in,x.data(),x.size()*sizeof(float),cudaMemcpyHostToDevice));
    u4_mats m={};
    m.n=1; m.tiles[0]=M/16; m.w[0]=w; m.dst[0]=out;
    u4_quantize<P><<<dim3(U,sets*G),dim3(32,8)>>>(in,K,nullptr,act,U,G,cols);
    CHECK(cudaGetLastError());
    u4_mul_mat<P,G,2,2,1,false,false,false><<<dim3(sets,(M+31)/32),dim3(32,2),2*G*4*32*sizeof(float)>>>
        (m,act,nullptr,0.f,U,cols);
    CHECK(cudaGetLastError());
    CHECK(cudaMemcpy(result.data(),out,result.size()*sizeof(float),cudaMemcpyDeviceToHost));
    int bad=0;
    for (int col=0; col<cols; ++col) for (int row=0; row<M; ++row) {
        int ref=0;
        for(int j=0; j<K; ++j) ref+=weights[row*K+j]*(int)x[col*K+j];
        if (result[col*M+row]!=ref) ++bad;
    }
    printf("bits=%d shape=%dx%dx%d mismatches=%d/%d\n",4*P,M,K,cols,bad,cols*M);
    CHECK(cudaFree(w)); CHECK(cudaFree(in)); CHECK(cudaFree(out)); CHECK(cudaFree(act));
    return bad;
}
// Check the full six-bit range of the shared offset, arbitrary scales
// and both production inner dimensions separately from the integer test.
static void check_layout(int nu) {
    const int blocks=nu*48;
    std::vector<uint8_t> raw(144*blocks),packed(133*blocks),result(raw.size());
    std::mt19937 rng(19+nu);
    for (auto & v:raw) v=rng()%256;
    for (int i=0;i<blocks;++i) {
        auto * b=raw.data()+144*i;
        const unsigned m=i%64;
        for (int j=0;j<4;++j) {
            b[4+j]=1; b[8+j]=m|((m>>4)<<6); b[12+j]=1|((m&15)<<4);
        }
    }
    if (!q4u_is_uniform(raw.data(),blocks)) exit(5);
    q4u_from_q4k(raw.data(),nu,3,(uint32_t*)packed.data(),
                 (uint32_t*)(packed.data()+128*blocks),packed.data()+132*blocks);
    auto * src=device<uint8_t>(packed.size());
    auto * dst=device<uint32_t>(blocks*36);
    CHECK(cudaMemcpy(src,packed.data(),packed.size(),cudaMemcpyHostToDevice));
    glimmer_restore_q4k<<<(blocks+7)/8,dim3(32,8)>>>(src,dst,nu,blocks);
    CHECK(cudaGetLastError());
    CHECK(cudaMemcpy(result.data(),dst,raw.size(),cudaMemcpyDeviceToHost));
    if (result!=raw) exit(6);
    CHECK(cudaFree(src)); CHECK(cudaFree(dst));
    printf("K=%d: %d blocks, all 64 offsets restored\n",nu*256,blocks);
}
// Check actual packed Q4_U data against integer reference products.
// Quantization is exact here: every nonzero unit has max = qmax.
// Exercise 1 to 4 differently sized projections and a partial last tile.
template<int P, int G, bool split = false>
static int check_prefill(int cols, int count) {
    constexpr int U=3, K=256*U, maxval=(1<<(4*P-1))-1;
    const int groups=(cols+8*G-1)/(8*G);
    const int stride=K+16;
    std::mt19937 rng(12125+cols);
    std::vector<float> x(stride*cols);
    std::vector<int> weights[4];
    glimmer_projections mats={};
    uint8_t * data[4]={};
    int rows=0;
    for (int i=0; i<cols; ++i) {
        for (int u=0; u<U; ++u) {
            if ((i+u)%17==0) continue;
            for (int j=0; j<256; ++j) {
                x[i*stride+256*u+j]=j==0 ? maxval : int(rng()%(maxval*2+1))-maxval;
            }
        }
    }
    for (int a=0; a<count; ++a) {
        const int m=128*(a+1), blocks=m*U;
        std::vector<uint8_t> raw(144*blocks), packed(133*blocks);
        weights[a].resize(m*K);
        for (int i=0; i<blocks; ++i) {
            uint8_t * b=raw.data()+144*i;
            b[1]=b[3]=0x3c;
            int z=rng()%16;
            for (int j=0; j<4; ++j) { b[4+j]=1; b[8+j]=z; b[12+j]=1+16*z; }
            for (int j=0; j<256; ++j) {
                const int q=rng()%16;
                b[16+j/64*32+j%32] |= q<<(4*(j/32%2));
                weights[a][i*256+j]=q-z;
            }
        }
        q4u_from_q4k(raw.data(),U,m/16,reinterpret_cast<uint32_t *>(packed.data()),
            reinterpret_cast<uint32_t *>(packed.data()+128*blocks),packed.data()+132*blocks);
        data[a]=device<uint8_t>(packed.size());
        CHECK(cudaMemcpy(data[a],packed.data(),packed.size(),cudaMemcpyHostToDevice));
        mats.weights[a]=reinterpret_cast<const char *>(data[a]);
        mats.rows[a]=m;
        mats.output[a]=device<float>(m*cols);
        CHECK(cudaMemset(mats.output[a],0xff,m*cols*sizeof(float)));
        rows+=m;
    }
    auto * in=device<float>(x.size());
    auto * act=device<u4_act<P>>(U*G*groups);
    CHECK(cudaMemcpy(in,x.data(),x.size()*sizeof(float),cudaMemcpyHostToDevice));
    u4_quantize<P><<<dim3(U,groups*G),dim3(32,8)>>>(in,stride,nullptr,act,U,G,cols);
    CHECK(cudaGetLastError());
    if constexpr (split) {
        static_assert(P == 2 && G == 16);
        if (cols < 129 || cols%128 < 1 || cols%128 > 64) exit(7);
        glimmer_split_mm(nullptr, mats, act, U, cols, rows);
    } else {
        glimmer_prefill_mm<P,G><<<dim3(rows/128,groups),dim3(32,G)>>>(mats,act,U,cols);
    }
    CHECK(cudaGetLastError());
    int bad=0;
    for (int a=0; a<count; ++a) {
        const int m=mats.rows[a];
        std::vector<float> result(m*cols);
        CHECK(cudaMemcpy(result.data(),mats.output[a],result.size()*sizeof(float),cudaMemcpyDeviceToHost));
        for (int col=0; col<cols; ++col) {
            for (int row=0; row<m; ++row) {
                int sum=0;
                for (int j=0; j<K; ++j) sum+=weights[a][row*K+j]*int(x[col*stride+j]);
                bad+=result[col*m+row]!=float(sum);
            }
        }
        CHECK(cudaFree(data[a]));
        CHECK(cudaFree(mats.output[a]));
    }
    CHECK(cudaFree(in));
    CHECK(cudaFree(act));
    printf("%s bits=%d width=%d matrices=%d n=%d mismatches=%d/%d\n",
           split ? "split" : "prefill",4*P,G*8,count,cols,bad,rows*cols);
    return bad;
}

// Compare the two verification schedules with the original reduction order.
// The last block is partial and the two projections have distinct weights.
template<int G, int W, int V>
int check_swiglu(int cols) {
    constexpr int M = 16*19, U = 26, K = U*256, B = M*U;
    const int sets = (cols + 8*G - 1)/(8*G);
    std::mt19937 rng(5217 + cols);
    std::vector<float> x(K*cols), ref(M*cols), got(M*cols);
    for (float & v : x) v = (int(rng()%2049) - 1024)/1024.f;
    auto * in = device<float>(x.size());
    auto * act = device<u4_act<3>>(U*G*sets);
    auto * out = device<float>(M*cols);
    CHECK(cudaMemcpy(in, x.data(), x.size()*sizeof(float), cudaMemcpyHostToDevice));
    u4_quantize<3><<<dim3(U,sets*G),dim3(32,8)>>>(in,K,nullptr,act,U,G,cols);
    u4_mats mats{};
    mats.n = 2;
    mats.dst[0] = out;
    for (int j = 0; j < 2; ++j) {
        std::vector<unsigned char> w(133*B);
        for (int i = 0; i < B*128; ++i) w[i] = (unsigned char) rng();
        for (int i = 0; i < B; ++i) {
            const half2 dm = __floats2half2_rn((8 + rng()%8)/2048.f, 1.f/1024.f);
            std::memcpy(&w[128*B + 4*i], &dm, 4);
            w[132*B + i] = (unsigned char) (rng()%64);
        }
        auto * weights = device<char>(w.size());
        CHECK(cudaMemcpy(weights, w.data(), w.size(), cudaMemcpyHostToDevice));
        mats.w[j] = weights;
        mats.tiles[j] = M/16;
    }
    constexpr int old_v = W == 1 ? 4 : 1;
    constexpr int shared = (W - 1)*G*4*32*sizeof(float);
    u4_mul_mat<3,G,4,W,old_v,(W > 1),true,false>
        <<<dim3(sets,(M/16+2*old_v-1)/(2*old_v)),dim3(32,W*old_v),4*old_v*shared>>>(mats,act,nullptr,0.f,U,cols);
    CHECK(cudaGetLastError());
    CHECK(cudaMemcpy(ref.data(),out,ref.size()*sizeof(float),cudaMemcpyDeviceToHost));
    CHECK(cudaMemset(out,0xff,ref.size()*sizeof(float)));
    u4_mul_mat<3,G,2,W,V,(W > 1),true,false>
        <<<dim3(sets,(M/16+V-1)/V),dim3(32,W*V),2*V*shared>>>(mats,act,nullptr,0.f,U,cols);
    CHECK(cudaGetLastError());
    CHECK(cudaMemcpy(got.data(),out,got.size()*sizeof(float),cudaMemcpyDeviceToHost));
    int bad = 0;
    for (size_t i = 0; i < ref.size(); ++i) {
        if (!std::isfinite(got[i]) || std::memcmp(&ref[i], &got[i], sizeof(float))) ++bad;
    }
    CHECK(cudaFree(in));
    CHECK(cudaFree(act));
    CHECK(cudaFree(out));
    for (int j = 0; j < 2; ++j) CHECK(cudaFree(const_cast<char *>(mats.w[j])));
    printf("swiglu cols=%d mismatches=%d/%d\n",cols,bad,M*cols);
    return bad;
}

int main() {
    cudaDeviceProp prop{};
    CHECK(cudaGetDeviceProperties(&prop,0));
    printf("%s SM%d%d\n",prop.name,prop.major,prop.minor);
    int errors=check<3,1>(1)+check<3,1>(8)+check<3,2>(16)+check<3,3>(23)+check<3,4>(32)
              +check<3,4>(65)+check<4,1>(7)+check<4,2>(15)+check<4,4>(32);
    errors+=check_prefill<2,8>(157,1)+check_prefill<2,8>(311,3)
           +check_prefill<2,16>(127,2)+check_prefill<2,16>(738,4)
           +check_prefill<3,8>(65,1)+check_prefill<3,8>(385,4);
    errors+=check_prefill<2,16,true>(129,4)+check_prefill<2,16,true>(192,3)
           +check_prefill<2,16,true>(287,2)+check_prefill<2,16,true>(1409,1);
    for (int cols : {17, 23, 24}) errors += check_swiglu<3,2,1>(cols);
    for (int cols : {25, 30, 32}) errors += check_swiglu<4,2,1>(cols);
    for (int cols : {33, 48, 63, 64}) errors += check_swiglu<4,1,8>(cols);
    check_layout(26); check_layout(78);
    puts("Q4_K roundtrip matched all bytes");
    return errors>0;
}
