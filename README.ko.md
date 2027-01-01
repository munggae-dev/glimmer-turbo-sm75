# glimmer-turbo-sm75

[English](README.md) · [테스트 케이스별 디코딩 속도](#테스트-케이스별-디코딩-속도) · [벤치마크](benchmarks/README.md) · [CUDA 구현](docs/architecture.md) · [변경 이력](CHANGELOG.md) · [v0.7.0 범위](docs/roadmap.ko.md)

### 1슬롯 · 순수 디코딩 속도

[![단일 슬롯에서 같은 한국어 입력으로 512토큰을 생성한 결과. 기본 Glimmer 24.35 tok/s, Turbo v0.7.0 59.60 tok/s.](benchmarks/demo/decode-ko.gif)](benchmarks/demo/decode-ko.md)

디코딩 시간은 기본 Glimmer **20.99초**, Turbo v0.7.0 **8.57초**입니다. 입력 처리까지 포함하면 각각 21.33초와 8.71초가 걸렸습니다.

같은 질문으로 512토큰씩 세 번 생성하고 [디코딩 속도가 중앙값인 회차](benchmarks/demo/decode-ko.md)를 첫 토큰부터 1배속으로 재생합니다.

### 2슬롯 · 두 이야기 동시 생성

[![두 슬롯의 한국어 생성 합산 처리량. 기본 Glimmer 41.77 tok/s, Turbo v0.7.0 102.95 tok/s.](benchmarks/demo/pair-ko.gif)](benchmarks/demo/pair-ko.md)

첫 요청을 보낸 뒤 두 이야기가 모두 끝날 때까지 기본 Glimmer는 **29.66초**, Turbo v0.7.0은 **11.22초**가 걸렸습니다.

위쪽은 입력 처리와 추론을 포함한 합산 처리량, 각 이야기 옆은 해당 슬롯의 디코딩 속도입니다. 두 실행기가 생성한 이야기의 길이는 서로 다릅니다. [두 이야기 전문](benchmarks/demo/pair-ko.md) · [2슬롯 벤치마크](benchmarks/two-slot/README.ko.md)

**NVIDIA TITAN RTX 한 장에서 Muse Glimmer 1.5 30B INT4와 DFlash2를 실행**하는 프로젝트입니다. [glimmer-turbo](https://github.com/NevermindNilas/glimmer-turbo)를 Turing 아키텍처의 SM 7.5에 맞춰 이식했습니다. OpenAI 호환 API를 제공하며, 유지보수자는 Linux에서 검증했습니다. `main`에는 커뮤니티에서 검증한 [실험적 Windows 네이티브 빌드 지원](#windows-실험적-지원)도 포함됩니다.

**v0.7.0 시험판 · 장문과 세션 관리.** 고정 시스템 지침을 위한 Warm Start, 메모리 한도가 있는 세션 캐시, GPU 내부 KV 복사와 첫 이미지 앞 텍스트 재사용을 추가했습니다. 새 기능은 기본적으로 꺼져 있습니다. [설정과 검증](docs/sessions.ko.md) · [개발 범위](docs/roadmap.ko.md)

두 영상은 같은 TITAN RTX에서 실행기를 번갈아 구동하고 프롬프트 재사용을 끈 기록입니다. [출력 길이를 맞춘 2슬롯 시험](benchmarks/demo/pair-fixed-ko.gif) · [세션 재사용 실측](benchmarks/sessions/README.md)

**v0.6.3 · 긴 대화 보호와 동시 요청 처리 개선.** 새 기능은 기본적으로 꺼져 있습니다. [한국어 옵션 가이드](docs/experiments.ko.md)에서 용도별 명령, 설정 충돌, 확인 로그와 원복 방법을 확인하세요. [기본 Glimmer·v0.5.0·v0.6.3 실측 비교](benchmarks/experiments/comparison.md) · [기능별 실험](benchmarks/experiments/README.md)

긴 대화를 자주 다시 열 때는 `GLIMMER_SLOT_PROTECT=1`, 긴 입력 중 짧은 질문이 밀릴 때는 `GLIMMER_BYIELD=1`부터 시험하세요. 비전 2슬롯은 두 옵션을 끄고도 사용할 수 있습니다.

**v0.6.0 · 두 슬롯에서 이미지와 텍스트를 함께 처리합니다.** `VISION=1 ./install.sh`로 설치한 뒤 `VISION=1 SLOTS=2 CTX=262144 ./run.sh`로 시작하세요. 비전을 켜도 텍스트 요청끼리는 공통 입력을 재사용할 수 있습니다. [실행 방법](docs/vision.md) · [TITAN RTX 측정 결과와 한계](benchmarks/vision/README.md)

**v0.5.0 · 동시 요청의 공통 입력 재사용**. Linux TITAN RTX 한 장에서 4슬롯으로 동시에 보낸 네 요청의 **전체 완료 시간이 최대 67.3% 단축**됐습니다. 입력 8,192토큰 중 앞 7,675토큰이 같은 조건을 한 번 측정한 결과로, v0.4.0의 25.526초에서 8.335초로 줄었습니다. 서로 다른 4K 문서 네 개에서는 평균 1.6% 단축됐습니다. 단일 요청에는 이 기능이 작동하지 않습니다.

기본값은 여전히 1슬롯입니다. `run.sh`는 최적화된 텍스트 2~4슬롯에서 다른 요청이 아직 읽고 있는 입력의 동일한 앞부분을 재사용합니다. `GLIMMER_PREFIX_COPY=0`으로 끌 수 있습니다. 별도의 1슬롯 조기 재사용은 실험 옵션이며 기본적으로 꺼져 있습니다. [조건별 측정과 한계](benchmarks/prefix/README.md) · [설정 안내](docs/parallel.md)

**v0.4.0 · 멀티 슬롯 동시 요청**

TITAN RTX에서 같은 코딩 요청 36건을 보냈을 때 1·2·3·4슬롯의 합산 출력 처리량은 각각 **141.8·212.5·238.7·270.8 tok/s**였습니다. 입력 처리 시간도 포함했습니다. 동시 요청 수가 늘면 개별 응답은 느려졌고 별도 채점 시험에서 일부 답이 달라졌습니다. [동시 요청 측정값과 검증 범위](benchmarks/parallel/README.md)

**v0.3.0 장문 벤치마크**

각각 131,072토큰을 입력한 코딩 세 과제의 합계가 v0.2.0 설정의 525.0초에서 **452.9초**로 줄었습니다. 합산 입력 처리량은 **1,008 → 1,226 tok/s**입니다. React 빌드 실패를 포함해 세 답안이 바이트 단위로 일치했습니다. Linux의 TITAN RTX 24 GiB 한 장에서 과제별로 한 번씩 측정했습니다. [실측 자료와 문서 수정 시험](benchmarks/long-context/README.md)

## 테스트 케이스별 디코딩 속도

TITAN RTX 한 장에서 두 실행기에 각각 226문항을 하나씩 보냈습니다. Turbo v0.7.0 개발본은 전체 **198.94 tok/s**, SQL과 JavaScript를 뺀 217문항에서 **194.89 tok/s**를 기록했습니다. 한국어 선택형·교정·고난도 120문항을 합치면 **199.52 tok/s**입니다.

| 테스트 유형 | 문항 수 | 기본 Glimmer (tok/s) | Turbo v0.7.0 (tok/s) | Turbo 초안 채택률 |
|---|---:|---:|---:|---:|
| SQL | 4 | 121.39 | 284.22 | 58.18% |
| 데이터 변환 | 4 | 133.52 | 281.72 | 58.06% |
| JSON 스키마 | 4 | 126.21 | 277.51 | 57.02% |
| JavaScript | 5 | 110.07 | 263.09 | 53.82% |
| 다단계 도구 호출 | 3 | 104.04 | 242.10 | 49.79% |
| 한국어 선택형 | 80 | 104.56 | 232.40 | 46.58% |
| 도구 선택 | 6 | 94.51 | 229.45 | 46.21% |
| GSM8K 산수 | 24 | 100.35 | 219.83 | 43.79% |
| 도구 호출 | 4 | 88.03 | 204.21 | 40.45% |
| 고난도 한국어 | 16 | 76.37 | 201.93 | 39.59% |
| 위치 추적 | 12 | 85.15 | 201.12 | 39.51% |
| 순서 추론 | 12 | 89.99 | 198.32 | 38.83% |
| 긴 입력 검색 | 4 | 91.69 | 189.52 | 39.09% |
| 한국어 교정 | 24 | 61.86 | 152.59 | 28.49% |
| 철학 | 8 | 57.53 | 134.23 | 24.08% |
| 역사 | 8 | 54.11 | 132.66 | 23.76% |
| 경제 | 8 | 55.04 | 126.17 | 22.28% |
| **전체** | **226** | **85.01** | **198.94** | **39.03%** |

한국어 선택형 80건은 40문항의 보기 순서를 바꿔 두 번씩 측정한 결과입니다. 속도는 각 호출의 첫 토큰을 뺀 총 생성 토큰 수를 총 디코딩 시간으로 나눠 계산했습니다. 입력 처리 시간은 제외하고 내부 추론 토큰은 포함했습니다. 초안 채택률은 DFlash2가 제안한 토큰 중 모델이 채택한 비율입니다.

[기본 Glimmer](benchmarks/experiments/comparison.md#sequential-quality-and-timing)는 텍스트 1슬롯에서 입력 재사용을 껐고, [Turbo](benchmarks/sessions/README.md#sequential-regression)는 비전 2슬롯 중 하나만 사용하고 입력을 재사용했습니다. 다단계 도구 호출 한 문항에서 후속 입력이 달랐습니다. 입력이 일치한 225문항만 집계하면 기본 **84.94 tok/s**, Turbo **198.73 tok/s**입니다.

1슬롯 소설은 답변 본문 512토큰만 생성해 별도로 측정했습니다. [한국어](benchmarks/demo/decode-ko.md)는 기본 **24.35 tok/s**, Turbo **59.60 tok/s**였습니다. [영어](benchmarks/demo/decode-en.md)는 기본 **33.97 tok/s**, Turbo **87.48 tok/s**였습니다. 각 언어에서 한 가지 이야기만 측정했습니다.

[226문항별 속도와 디코딩 시간](benchmarks/sessions/decode-by-task.csv) · [Turbo 231회 호출 기록](benchmarks/sessions/quality.csv) · [소설 12회 측정값](benchmarks/demo/decode.csv)

## 커뮤니티 재현 사례

다른 SM 7.5 GPU에서 직접 시험하고 결과를 공유해 주신 기여자분들께 감사드립니다. 아래는 외부 사용자의 독립적인 보고이며, 유지보수자가 재검증한 벤치마크나 플랫폼 지원 보장은 아닙니다.

### Linux의 RTX 2080 Ti와 Tesla T40

- [GarminChen 님(#3)](https://github.com/munggae-dev/glimmer-turbo-sm75/pull/3)이 Linux에서 **RTX 2080 Ti 22 GB**(SM 68개)로 KV 타일 공유를 시험했습니다. 최초 요청 시간은 32K에서 약 8%, 128K에서 약 7% 줄었고 문서 수정 시험의 답변은 모두 일치했습니다.
- [DUdotHack 님(#2)](https://github.com/munggae-dev/glimmer-turbo-sm75/issues/2#issuecomment-8170097985)이 Ubuntu 24.04(LXC)에서 **Tesla T40 24 GB**로 두 버전을 비교했습니다. 98,176토큰 입력 처리 속도는 v0.2.0의 1,045 tok/s에서 v0.3.0의 1,268 tok/s로 올랐습니다. 문서 뒤쪽을 수정했을 때 86,161토큰을 재사용해 응답 시간이 94.0초에서 12.4초로 줄었습니다. 버전별로 한 번씩 측정했으며 KV 타일 공유만의 효과는 따로 측정하지 않았습니다.

### v0.2.0

- **RTX 2080 Ti 22 GB, Windows 11** ([Joemxes, #1](https://github.com/munggae-dev/glimmer-turbo-sm75/issues/1)): MSVC 14.44, CUDA 13.5, Ninja로 빌드했습니다. 패치 4개 적용 및 MSVC용 테스트 파일 2개 수정 후 GPU 테스트 5종을 통과했습니다. Q4_K 본체와 INT4-Q4_K 초안의 전체 레이어를 GPU에 올리고 문맥 524,288토큰을 할당했습니다(로딩 직후 VRAM 20,176 MiB). 실제 32,190토큰 입력에서 정보 회수에 성공했으며, 단일 실행 기준 입력 1,463.8 tok/s, 생성 125.6 tok/s를 보고했습니다. 512K 전체 입력, 비전, 동시 요청은 검증하지 않았습니다. 이후 [Windows 빌드 기여(#4)](https://github.com/munggae-dev/glimmer-turbo-sm75/pull/4)도 참고하세요.
- **Tesla T40 24 GB, Ubuntu 24.04 (LXC)** ([DUdotHack, #2](https://github.com/munggae-dev/glimmer-turbo-sm75/issues/2)): CUDA 12.4.1, GCC 12.4 환경입니다. 비표준 경로에 설치한 CUDA의 링크 오류는 빌드 전 `LD_LIBRARY_PATH`와 `LIBRARY_PATH`를 모두 CUDA의 `lib64` 디렉터리로 지정해 해결했고 실행 시에도 `LD_LIBRARY_PATH`를 유지했습니다. 문맥 65,536토큰 할당에서 코딩 프롬프트 8개 평균 생성 207.6 tok/s, 입력 처리 2회 약 1,500 tok/s를 기록했습니다. 장면 묘사와 텍스트 추출 등 단일 이미지 비전 시험도 성공했다고 보고했습니다. 텍스트 모드에서 524,288토큰 할당 후 짧은 질문에 답했고, 786,432토큰은 로딩 및 헬스 체크를 통과했습니다. 1,048,576토큰 할당은 메모리 부족으로 실패했습니다. 전체 문맥을 채운 입력 시험은 하지 않았습니다.

세부 환경, 검증 한계와 후속 논의는 각 이슈를 참고하세요. 문맥 할당 크기는 그 길이의 실제 입력을 검증한 결과와 다릅니다.

## TITAN RTX 입력 처리 실측 (v0.2.0)

| 226문항 · 231회 요청 | v0.1.0 | v0.2.0 |
|---|---:|---:|
| 합산 입력 처리 속도 | 576.8 tok/s | **1,616.4 tok/s** |
| 83,080토큰 입력 처리 시간 | 144.03초 | **51.40초** |
| 합산 생성 속도 | 196.3 tok/s | 192.8 tok/s |
| 응답 수신까지 걸린 시간 합계 | 358.01초 | **266.60초** |
| 엄격 채점 통과 | 213/226 | 215/226 |

이 GPU에서 입력 처리 속도가 **2.80배**로 올라 전체 소요 시간이 **25.5%** 줄었습니다. 두 버전 모두 같은 INT4 가중치, DFlash2 트리, 배치 1,536, Q8 KV, 문맥 256K 할당, 온도 0과 low 추론 강도를 사용했습니다. 예열을 마친 뒤 측정했고 입력 캐시 재사용은 0토큰입니다. CUDA 연산과 체크포인트 처리 변경을 함께 반영한 수치입니다.

v0.2.0 기본값은 지원하는 입력 연산에서 8비트 활성값을 사용하고 생성은 12비트를 유지합니다. 기존 오답 중 4개를 맞히고 기존 정답 중 2개를 틀렸습니다. 최종 본문과 도구 호출 등이 일치한 문항은 218개였습니다. 한 장의 GPU에서 각 설정을 한 번씩 시험했습니다. [바뀐 문항과 재현 절차](benchmarks/prefill/README.md) · [v0.1.0 생성 성능 비교](benchmarks/README.md)

## 설치

### Linux

Ubuntu 26.04, Ryzen 5 5600, RAM 32 GB, NVIDIA 드라이버 580.196.07, CUDA Toolkit 12.4, GCC/G++ 12, CMake 4.2에서 검증했습니다. Bash, Git, CMake, 호환 C++ 컴파일러, sm_75를 지원하는 nvcc, curl과 GNU coreutils가 필요합니다. CPU에 맞춰 컴파일하므로 사용할 컴퓨터에서 빌드하세요.

먼저 [Meta 모델 카드와 사용 조건](https://huggingface.co/meta-models/Muse-Glimmer-1.5-30B-GGUF)을 확인하세요. 설치기는 고정 버전의 소스를 받아 빌드한 뒤 본체 15.69 GB와 초안 1.88 GB를 내려받아 SHA-256을 확인합니다. 여유 공간은 22 GB 이상을 권장합니다. 루트 권한과 Ollama 설치는 필요 없습니다.

```bash
git clone --branch v0.7.0 --depth 1 https://github.com/munggae-dev/glimmer-turbo-sm75.git
cd glimmer-turbo-sm75
./install.sh
./run.sh
```

서버는 127.0.0.1의 18279 포트에서 실행됩니다. 기본 설정에 API 키가 없으므로 로컬 연결을 유지하세요. 웹 UI는 꺼져 있으며 Ctrl+C로 종료합니다. 별도 터미널에서 다음과 같이 요청할 수 있습니다.

```bash
curl -sS http://127.0.0.1:18279/v1/chat/completions \
  -H 'Content-Type: application/json' \
  -d '{"model":"muse-glimmer-1.5-30b","messages":[{"role":"user","content":"캐시 적중률이 무엇인지 두 문장으로 설명해 줘."}],"reasoning_effort":"low","max_tokens":512}'
```

### Windows (실험적 지원)

v0.5.0에는 [Joemxes 님의 PR #4](https://github.com/munggae-dev/glimmer-turbo-sm75/pull/4)로 추가된 Windows 네이티브 빌드 도구가 포함됩니다. 기여자는 v0.4.0 기반 코드에서 빌드를 검증했습니다. Windows에서는 서버를 직접 실행합니다. 이번 v0.5.0의 공통 입력 재사용은 Linux에서만 측정했습니다.

필요한 환경: Git Bash(Git, curl, GNU coreutils를 사용할 수 있는 Bash), PowerShell 5.1 이상, Visual Studio 2022 C++ Build Tools, CMake, Ninja, `sm_75`를 지원하는 CUDA Toolkit. 고정 패치·스크립트의 줄바꿈을 LF로 유지하기 위해 새 디렉터리에 복제합니다.

Git Bash에서:

```bash
git clone --config core.autocrlf=false --branch v0.7.0 --depth 1 https://github.com/munggae-dev/glimmer-turbo-sm75.git
cd glimmer-turbo-sm75
./install.sh --prepare-only
# 필요할 경우 models/의 고정 버전 GGUF 모델 두 개를 다운로드하거나 검증
./install.sh --models-only
```

같은 디렉터리의 PowerShell에서:

```powershell
.\build-win.ps1
```

스크립트는 `vswhere.exe`와 `CUDA_PATH`로 Visual Studio 및 CUDA를 찾으며 `-VsPath`, `-CudaHome`, `-BuildDir`, `-Jobs`로 변경할 수 있습니다. 소스 패치 해시를 검증하고 [MSVC 테스트 패치](patches/msvc-tests.patch)를 테스트 파일 두 개에만 적용합니다. SM 7.5용 서버와 GPU 테스트 실행 파일을 빌드하고 CUDA 런타임 DLL을 서버 옆에 복사합니다. 자체 검증은 `--version`, `--list-devices`까지이며 GPU 테스트 5종을 자동 실행하지는 않습니다. `-SkipTests`는 테스트 파일 빌드를, `-SkipVerify`는 버전·장치 확인을 생략합니다.

Windows에는 아직 `run.sh`에 해당하는 네이티브 실행 스크립트가 없습니다. 단일 슬롯 텍스트 동작 확인용 실행 예시는 다음과 같습니다. 보고된 설정과 고정 모델 파일명을 사용하며, 경로는 실제 환경에 맞추세요.

```powershell
.\build-win\bin\llama-server.exe --offline --no-ui --host 127.0.0.1 --port 18280 --alias muse-glimmer-1.5-30b `
  -m models\Muse-Glimmer-1.5-30B-INT4-Q4_K.gguf -md models\dflash-Muse-Glimmer-1.5-30B-INT4-Q4_K.gguf `
  -ngl 999 -ngld 999 --spec-type draft-dflash2 --spec-draft-n-max 15 `
  -np 1 -c 8192 -ctk q8_0 -ctv q8_0 -b 1536 -ub 1536 --no-mmproj
```

별도 PowerShell에서:

```powershell
$body = @{ model = 'muse-glimmer-1.5-30b'; messages = @(@{ role = 'user'; content = 'Reply with exactly WINDOWS_BUILD_OK' }); max_tokens = 64 } | ConvertTo-Json -Depth 5
Invoke-RestMethod -Method Post -Uri 'http://127.0.0.1:18280/v1/chat/completions' -ContentType 'application/json' -Body $body
```

위 명령은 동작 확인용 예시이며 유지보수자가 Windows에서 직접 재현한 것은 아닙니다. 네이티브 실행 파일은 Linux 런처의 환경 변수를 자동으로 적용하지 않습니다. 인증을 별도로 구성하기 전에는 로컬 연결만 유지하세요.

**커뮤니티 검증:** Windows 11 Enterprise, VS 2022 Build Tools(MSVC 14.44), CUDA 13.5, RTX 2080 Ti 22 GB. Joemxes 님은 `test-int4`, `test-smallops`, `test-tree`, `test-tree-sampling`, `test-tree-real` 5종 통과와 문맥 8,192토큰 할당에서 실제 160토큰 텍스트 입력에 `WINDOWS_BUILD_OK`가 반환됐다고 보고했습니다. [PR 테스트 기록](https://github.com/munggae-dev/glimmer-turbo-sm75/pull/4)을 참고하세요. 비전, 동시 요청, v0.4.0 장문 입력, 패키징된 바이너리와 다른 Windows 도구 체인은 아직 검증하지 않았습니다. Windows 이슈를 제보할 때는 커밋, GPU, OS, CUDA·MSVC 버전과 관련 로그를 함께 알려주세요.

### 설치 옵션

- 이미 받은 모델은 [versions.env](versions.env)에 명시한 파일명으로 models/에 놓거나 설치와 실행 때 모두 `MODELS=/path/to/ggufs`를 지정하세요. `OFFLINE=1`은 모델 추가 다운로드를 막습니다. 최초 소스 설치에는 GitHub 연결이 필요합니다.
- 일치하는 Ollama 파일은 `BLOBS=/path/to/blobs OFFLINE=1 ./install.sh`로 재사용할 수 있습니다. 원본을 검증하고 심볼릭 링크로 연결하므로 사용 중에는 원본 파일을 보존하세요.
- 컴파일러와 병렬 작업 수는 `CC=gcc-12 CXX=g++-12 NVCC=/path/to/nvcc JOBS=3 ./install.sh`처럼 지정합니다. 기본 작업 수는 6입니다.
- `./install.sh --prepare-only`는 소스 준비와 패치 적용, `--build-only`는 컴파일까지, `--models-only`는 모델 확인 및 다운로드만 수행합니다. 버전 변경 시 새 디렉터리에서 시작하세요.
- 비전은 1.66 GB 프로젝터가 필요합니다. `VISION=1 ./models.sh` 후 `VISION=1 ./run.sh`로 실행하세요. 합성 이미지에서만 시험했습니다.

### 업그레이드와 설정 전환

새 디렉터리에서 빌드하세요. `MODELS=/기존/모델/경로 OFFLINE=1 ./install.sh`로 가중치를 재사용하고 실행할 때도 같은 `MODELS`를 지정하세요. `W8=0 ./run.sh`로 v0.2.0 텍스트 설정을 사용할 수 있습니다. `GLIMMER_PREFILL_MODE=legacy`는 v0.1.0 입력 처리 방식을 선택합니다. 1슬롯 비전, stock, legacy에서는 새 옵션이 기본으로 꺼져 있습니다.

### 동시 요청

같은 컴퓨터에서 각각 다른 대화 세 개를 처리하려면 `SLOTS=3 CTX=262144 ./run.sh`로 서버를 시작하고 다른 터미널에서 `python3 tests/parallel.py --slots 3`을 실행하세요. 세 대화의 이력과 생성 토큰, 트리 검증 공간을 합쳐 256K 안에 들어가야 합니다. 슬롯마다 256K가 할당되지는 않습니다. 동시에 처리하는 입력 구성에 따라 생성 결과가 바뀔 수 있습니다. 비전은 1~2슬롯에서 `CACHE_RAM=0`으로 실행합니다. 비전 3~4슬롯은 [별도 요청](docs/roadmap.ko.md#별도-요청-시에만-진행할-todo)이 있을 때만 개발을 진행합니다. stock은 1슬롯만 허용합니다.

텍스트 전용 서버에서 대화를 자주 전환한다면 `CACHE_RAM=2048`을 추가해 호스트 메모리에 프롬프트를 저장할 수 있습니다. 기본값은 0입니다. 같은 슬롯 안의 문서 수정용 체크포인트는 별도로 동작합니다. 슬롯은 접근 권한을 분리하지 않으므로 신뢰하는 클라이언트만 사용하세요.

같은 문서로 시작하는 각 요청에 `cache_prompt: true`를 설정하세요. 중간에 다른 토큰이 나오면 그 이후에 다시 같은 내용이 나와도 공통 구간에 포함되지 않습니다. 기능을 끄고 비교하려면 `SLOTS=4 GLIMMER_PREFIX_COPY=0 CTX=262144 ./run.sh`로 다시 실행하세요. 아래 기본값은 `run.sh` 기준입니다. 패치된 서버를 직접 실행할 때는 통합 KV와 2~4슬롯에 `GLIMMER_PREFIX_COPY=1`을 명시하세요.

### 요청 배정 옵션 빠른 시작

비전 모델을 준비한 뒤 아래 명령 중 하나로 서버를 실행하세요. 비교하려면 첫 서버를 종료하고 두 번째 명령으로 다시 시작하세요. `CTX`는 두 슬롯이 공유합니다.

```bash
# 비전 2슬롯 기준 설정
VISION=1 SLOTS=2 CTX=262144 CACHE_RAM=0 ./run.sh

# 같은 조건에서 긴 대화 보호와 짧은 요청 우선 처리
VISION=1 SLOTS=2 CTX=262144 CACHE_RAM=0 GLIMMER_SLOT_PROTECT=1 GLIMMER_BYIELD=1 ./run.sh
```

[옵션별 설명과 6개 옵션 실측 구성](docs/experiments.ko.md) · [비전 캐시 동작](docs/vision.md#optional-image-cache)

### 실행 설정

| 환경 변수 | 기본값 | 설명 |
|---|---|---|
| SLOTS | 1 | 텍스트 1~4개, 비전 1~2개. 재현성 모드를 제외하고 2개부터 통합 KV 사용 |
| VISION | 0 | 일치하는 프로젝터를 로드하려면 1. `CACHE_RAM=0` 필요 |
| GLIMMER_WARM_DIR | 미지정 | 관리자 승인 접두부 한 개의 재시작용 KV를 저장하는 비공개 절대 경로. [등록 방법](docs/sessions.ko.md) |
| GLIMMER_WARM_MIB | 256 | Warm Start 파일의 크기 제한(1~2048MiB). 경로를 지정해야 활성화 |
| GLIMMER_SESSION_MIB | 0 | 긴 대화의 전체 KV 스냅샷을 프로세스 메모리에 보관하는 한도(0~8192MiB) |
| GLIMMER_DEVICE_COPY | 0 | 슬롯별 독립 KV 영역에 GPU 내부 복사 시도. 실패 시 호스트 경유 |
| GLIMMER_MEDIA_PREFIX | 0 | 비전 2슬롯에서 두 요청의 첫 이미지 직전까지 공통 텍스트 재사용 허용 |
| GLIMMER_SLOT_TRACE | 0 | 요청한 슬롯, 배정된 슬롯과 입력 배치 경계 기록 |
| GLIMMER_SLOT_PROTECT | 0 | 짧은 별도 요청을 다른 유휴 슬롯으로 자동 배정. `id_slot`을 지정하면 해당 슬롯을 사용 |
| GLIMMER_BYIELD | 0 | 긴 입력이 짧은 텍스트 요청에 한 번 양보. 긴 요청 완료가 늦어질 수 있음 |
| GLIMMER_REPRO | 0 | 재현성 시험용. 다중 슬롯 KV 균등 분할, 프롬프트 재사용 해제. 동적 트리와 호스트 캐시 사용 불가 |
| GLIMMER_SPLIT_PREFILL | 0 | 512행을 넘는 일부 8비트 입력 연산에서 마지막 타일을 따로 처리 |
| GLIMMER_GRAPH_BUCKETS | 0 | 검증 폭에 따라 CUDA 그래프를 별도로 저장. GPU 메모리가 더 들 수 있음 |
| GLIMMER_TREE_POLICY | static | `adaptive`로 요청별 검증 노드 상한을 8 또는 16으로 조절. `MODE=tree NODES=16` 필요 |
| GLIMMER_TRACE_PREFILL | 0 | 각 입력 처리 경로의 첫 실행 기록 |
| GLIMMER_GRAPH_TRACE | 0 | CUDA 그래프의 직접 실행·캡처·재사용 기록 |
| GLIMMER_TREE_TRACE | 0 | 동적 검증 단계별 상한·실제 노드 수·비용 기록 |
| GLIMMER_VISION_CACHE_MIB | 0 | 같은 슬롯에서 단일 이미지 인코더 출력을 재사용할 메모리 상한. 슬롯당 0~256 MiB |
| GLIMMER_PREFIX_COPY | 최적화된 텍스트 2~4슬롯에서 1 | 입력 처리 중인 요청에서 일치하는 앞부분을 복원. 0으로 비활성화 |
| GLIMMER_SWA_EARLY | 0 | 1슬롯에서 추가 재사용 및 조기 체크포인트를 켜는 실험 옵션. [로컬 시험](benchmarks/prefix/README.md)에서 정답 수가 214/226에서 211/226으로 바뀜 |
| SPEC_TREE_TOTAL | 32 | 동시 생성 트리의 노드 예산. 슬롯당 최소 8개를 위한 공간이 필요함 |
| CACHE_RAM | 0 | 호스트 프롬프트 캐시 상한 0~8192MiB. 0이면 꺼짐 |
| GLIMMER_CHAT_CACHE | RAM 캐시 사용 시 1 | 공통 프롬프트의 대화 상태 관리. 기존 정책과 비교할 때 0 |
| MODE | tree | chain으로 단일 경로 검증 가능 |
| NODES | 16 | 루트 포함 최대 노드 수. 8, 16, 24, 32 중 선택 |
| BATCH | 1536 | 논리·물리 배치. 1슬롯 비전 기본값은 512 |
| W8 | 1 | 조건에 맞는 텍스트 어텐션에서 블록당 8행 허용. 0으로 두면 아래 두 설정도 별도로 지정하지 않는 한 꺼짐 |
| GLIMMER_KV_TILE | 1 | SM 7.5 GPU에서 조건에 맞는 입력의 KV 타일 공유. v0.4.0부터 SM 68개 이상, v0.3.0은 정확히 72개일 때 사용. [실행된 커널 확인법](docs/architecture.md#checking-shared-kv-tiles) |
| GLIMMER_SWA_PERIODIC | 1 | 캐시가 허용된 16,384토큰 이상 텍스트에 슬롯 내 체크포인트 추가 |
| GLIMMER_PREFILL_MODE | 8 | 텍스트 입력 활성값 정밀도. `8`, `12`, `mixed`(FFN up·gate 8비트, 나머지 12비트), `legacy`(Q4_K 복원). 1슬롯 비전과 stock은 기존 설정 사용 |
| GLIMMER_PREFILL_MIN | 65 | 큰 입력 연산으로 전환할 행 수. 최소 65, 배치 512와 1024에서는 기본 128. 0은 큰 입력 전용 경로 비활성화 |
| BITS | 12 | 생성과 작은 행렬 연산의 활성값 정밀도. 16도 지원 |
| CTX / PORT | 8192 / 18279 | 문맥 크기와 로컬 포트 |

## 검증

GPU 검증 전 서버를 종료하세요. 실모델 검증은 초안 컨텍스트 세 개를 사용하므로 VRAM 여유가 20,500 MiB 이상인지 확인합니다. `REAL=0 ./tests/validate.sh`로 실모델 비교만 생략할 수 있습니다.

```bash
python3 tests/check_profiles.py
./tests/validate.sh
python3 tests/smoke.py
./tests/kv.sh
python3 tests/check_results.py
python3 tests/check_long_results.py
python3 tests/check_parallel.py
python3 tests/check_prefix.py
python3 tests/check_sessions.py
python3 tests/check_two_slot.py
python3 benchmarks/demo/check_pair.py
```

첫 명령은 GPU 없이 실행 옵션과 충돌 조건을 검사합니다. `tests/smoke.py`는 기본 서버를 띄워 연속 대화와 캐시 재사용, 새 입력 처리, GPU 배치, 압축 가중치, 트리 분기를 확인한 뒤 종료합니다. KV 시험은 타일 경로와 대화별 블록 목록, 마지막 일부 행과 빈 목록을 검사합니다. 마지막 일곱 명령은 GPU 없이 공개 표와 2슬롯 GIF 재생 시간을 검산합니다. [벤치마크 실행법](benchmarks/README.md)도 참고하세요.

## 출처와 라이선스

압축 형식과 트리 검증은 [glimmer-turbo](https://github.com/NevermindNilas/glimmer-turbo/tree/837b16bef0c6a4541b36d0df2976450c5dc6f7fd), 추론 엔진과 서버는 [llama.cpp](https://github.com/ggml-org/llama.cpp/tree/e922afc6eaafefa3aafe1ef5a806643171b46841)에 기반합니다. 이식과 검증에는 OpenAI Codex를 사용했습니다.

[MIT 라이선스](LICENSE) · [glimmer-turbo 원본 고지](LICENSE.upstream) · [llama.cpp 원본 고지](LICENSE.llama.cpp). 모델 가중치는 배포하지 않으며 Meta의 사용 조건이 적용됩니다. 이 프로젝트는 원작자, Meta, NVIDIA와 독립적으로 진행합니다.
