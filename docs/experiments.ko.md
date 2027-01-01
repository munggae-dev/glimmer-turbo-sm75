# Glimmer Turbo v0.6.3 옵션 가이드

[English](experiments.md) · [설치](../README.ko.md#linux) · [2슬롯 비전](vision.md) · [실측 결과](../benchmarks/experiments/comparison.md)

**처음에는 기본 설정으로 시작하세요.** 긴 대화로 돌아갈 때 느리면 `GLIMMER_SLOT_PROTECT`, 긴 문서를 읽는 동안 다른 질문이 기다리면 `GLIMMER_BYIELD`부터 하나씩 켜 보세요. 이미지 입력 자체에는 두 옵션이 필요 없습니다.

## 목적별 선택

아래는 Linux [run.sh](../run.sh)의 시작 옵션입니다. 기본 실행은 텍스트 1슬롯, `CTX=8192`, `MODE=tree`, `NODES=16`입니다. 아래 스위치는 `0`과 `1`을 받습니다. 검증 정책은 문자열, 이미지 캐시 용량은 정수입니다.

| 원하는 동작 | 켤 값 | 기본값 | 확인할 점 |
|---|---|---|---|
| 다른 작업 후 긴 대화에 빠르게 복귀 | `GLIMMER_SLOT_PROTECT=1` | `0` | 자동 배정할 여유 슬롯이 필요합니다. 보조 요청은 느려질 수 있습니다. |
| 긴 입력을 읽는 중 짧은 질문에 먼저 응답 | `GLIMMER_BYIELD=1` | `0` | 독립된 텍스트 요청 두 건이 겹쳐야 합니다. 긴 요청은 늦어질 수 있습니다. |
| 같은 이미지를 여러 번 질문 | `GLIMMER_VISION_CACHE_MIB=64` | `0` | 슬롯별 호스트 RAM 한도입니다. 같은 슬롯에서만 적중합니다. |
| 동시 요청 순서에 따른 출력 차이 조사 | `GLIMMER_REPRO=1` | `0` | 슬롯별 문맥이 줄고 동시 처리량도 낮아질 수 있습니다. 별도 실행하세요. |
| 특정 길이의 입력 처리 시간 단축 시험 | `GLIMMER_SPLIT_PREFILL=1` | `0` | 일부 8비트 텍스트 연산에만 적용됩니다. |
| 검증 폭이 바뀔 때 CUDA 그래프 재사용 시험 | `GLIMMER_GRAPH_BUCKETS=1` | `0` | 추가 그래프가 GPU 메모리를 사용할 수 있습니다. |
| 요청마다 DFlash2 검증량 조절 | `GLIMMER_TREE_POLICY=adaptive` | `static` | `MODE=tree NODES=16`이 필요합니다. 출력이 달라질 수 있습니다. |

## 실행과 원복

패치가 적용된 v0.6.3 빌드에서 옵션을 바꿀 때는 서버만 다시 시작합니다. 명령 앞의 환경 변수는 해당 실행에만 적용됩니다. 이미 `export`했거나 서비스에 저장한 값은 그곳에서도 변경하세요. 요청 JSON의 `reasoning_effort`는 모델의 추론 강도입니다. 아래 옵션은 서버 프로세스에 전달합니다.

### 1. 비전 2슬롯 기준 설정

신규 설치라면 `VISION=1 ./install.sh`를 실행하세요. 이미 v0.6.3을 빌드했다면 `VISION=1 ./models.sh`로 일치하는 프로젝터를 준비하세요. 기존 모델 경로를 사용한다면 설치와 실행에 같은 `MODELS`를 지정합니다.

```bash
VISION=1 SLOTS=2 CTX=262144 CACHE_RAM=0 ./run.sh
```

`CTX=262144`는 두 요청의 입력·이력·출력·검증이 **함께 쓰는** 256K 풀입니다. 비전은 1~2슬롯, 텍스트는 1~4슬롯을 지원합니다. 메모리가 부족하면 `BATCH=1024`나 `512`를 시도하고 `CTX`도 줄이세요. 비전에서는 `CACHE_RAM=0`을 유지합니다.

다른 터미널에서 준비 상태와 실제 설정을 확인합니다.

```bash
curl -fsS http://127.0.0.1:18279/health
curl -fsS http://127.0.0.1:18279/props | python3 -c 'import json, sys; p=json.load(sys.stdin); print(p["total_slots"], p["modalities"]["vision"], p["default_generation_settings"]["n_ctx"])'
```

위 예시의 출력은 `2 True 262144`입니다. OpenClaw 같은 클라이언트는 모델 입력에 텍스트와 이미지를 모두 등록하고, 원본 이미지가 요청에 포함되는지 확인하세요. 두 슬롯에서 이미지 요청을 동시에 받을 수 있어도 인코더는 이미지를 순서대로 처리할 수 있습니다.

### 2. 대화가 끊기거나 짧은 요청이 밀릴 때

기준 서버를 종료하고 같은 셸에서 아래 명령을 실행하세요. 효과를 나눠 보려면 두 옵션 중 하나만 먼저 켜세요. 텍스트만 쓸 때는 `VISION=0`으로 바꾸면 됩니다.

```bash
VISION=1 SLOTS=2 CTX=262144 CACHE_RAM=0 \
  GLIMMER_SLOT_PROTECT=1 GLIMMER_BYIELD=1 ./run.sh
```

**대화 보호**는 새 요청을 어느 유휴 슬롯에 배정할지 결정합니다. 자동 배정이 선택한 슬롯에 2,048토큰 이상 남아 있고, 새 요청이 2,048토큰 이하이면서 기존 이력의 절반 이하이며, 공통 부분이 기존 이력의 4분의 1 이하일 때 적용합니다. 이전 사용자 메시지 경계까지 일치하는 후속 요청은 기존 선택을 유지합니다. 다른 유휴 슬롯의 이력이 2,048토큰 미만이어야 그쪽으로 보냅니다. 클라이언트가 `id_slot`을 지정하면 그 지정을 따릅니다. 슬롯을 예약하거나 대화를 영구 저장하지 않습니다.

**짧은 요청 우선 처리**는 두 요청이 이미 활성화됐을 때 계산 순서를 바꿉니다. 긴 입력이 한 배치 이상 남고 새 입력이 반 배치 이하이면 긴 요청당 한 번, 짧은 입력 처리와 최대 6회의 생성 단계까지 양보합니다. `BATCH=1536`이면 각각 1,536토큰 이상과 768토큰 이하입니다. 한 생성 단계에서 토큰 여러 개를 확정할 수 있습니다. 활성 요청이 세 건 이상이거나 이미지가 포함된 경우, 공통 입력을 인계하거나 중단한 요청을 복원하는 경우에는 일반 순서를 따릅니다.

### 3. 반복 이미지 처리

```bash
VISION=1 SLOTS=2 CTX=262144 CACHE_RAM=0 GLIMMER_VISION_CACHE_MIB=64 ./run.sh
```

단일 정지 이미지와 `cache_prompt=true`를 사용하면 같은 슬롯에서 같은 이미지의 인코더 출력을 재사용할 수 있습니다. 요청마다 이미지가 여러 개이거나 캐시를 끄거나 한도보다 큰 항목이면 건너뜁니다. 적중해도 언어 모델의 입력 연산은 남습니다.

허용 범위는 슬롯당 0~256MiB입니다. 예시에서는 두 슬롯의 임베딩에 최대 128MiB의 **호스트 RAM**이 필요하고 관리 비용이 추가됩니다. `CACHE_RAM`은 별개의 프롬프트 캐시입니다. 슬롯은 여러 대화에 재사용되므로 민감한 이미지에는 기본값 `0`을 유지하세요. [수명과 제외 조건](vision.md#optional-image-cache)

### 4. 공개한 옵션 조합 재현

아래는 [벤치마크의 6개 옵션 조합](../benchmarks/experiments/comparison.md)입니다. 재현성 모드는 제외했습니다. 일반 사용 시 전부 켤 필요는 없습니다.

```bash
VISION=1 SLOTS=2 CTX=262144 BATCH=1536 CACHE_RAM=0 SPEC_TREE_TOTAL=32 \
  MODE=tree NODES=16 GLIMMER_SLOT_PROTECT=1 GLIMMER_BYIELD=1 \
  GLIMMER_VISION_CACHE_MIB=64 GLIMMER_SPLIT_PREFILL=1 \
  GLIMMER_GRAPH_BUCKETS=1 GLIMMER_TREE_POLICY=adaptive ./run.sh
```

한 TITAN RTX에서 측정했습니다. 여러 옵션을 동시에 켠 결과이므로 각 옵션의 효과는 따로 시험하세요.

| 항목 | 비전 2슬롯 기준 | 6개 옵션 |
|---|---:|---:|
| 긴 대화 복귀 | 3.03초 | 0.29초 |
| 중간 보조 요청 | 0.41초 | 0.61초 |
| 긴 입력 중 짧은 질문의 첫 본문 | 4.35초 | 1.78초 |
| 명함 두 장 재전송 완료 시간 중앙값 | 5.56초 | 3.91초 |
| 512토큰 입력 두 건의 합산 처리량 | 155.49 tok/s | 150.81 tok/s |
| 순차 채점 | 212/226 | 212/226 |

**원복**하려면 서버를 종료하고 추가 설정이 없는 셸에서 1번 명령을 다시 실행하세요. 운영 서비스에서는 서비스에 저장한 변수도 지우고 재시작합니다. 원래의 텍스트 1슬롯으로 돌아가려면 `./run.sh`만 실행합니다.

## 출력 재현성 시험

```bash
SLOTS=2 CTX=262144 GLIMMER_REPRO=1 GLIMMER_TREE_POLICY=static \
  CACHE_RAM=0 GLIMMER_VISION_CACHE_MIB=0 ./run.sh
```

동시 요청이 계산 묶음의 모양을 바꿔 결과가 달라지는지 조사할 때 씁니다. 온도 0, 동일한 시드·입력·모델·드라이버로 비교하세요. 두 슬롯은 모두 활성화되지만 독립 요청이 계산을 번갈아 수행합니다. 이 설정에서는 KV가 균등 분할되어 **슬롯당 131,072토큰**이며 DFlash2는 선형 초안을 씁니다. 클라이언트가 보내는 입력과 출력 한도도 이 범위에 맞추세요.

- 실행기가 `GLIMMER_PREFIX_COPY`, `GLIMMER_SWA_EARLY`, `GLIMMER_SLOT_PROTECT`, `GLIMMER_BYIELD`를 0으로 설정합니다. 서버는 요청의 프롬프트 재사용도 끕니다.
- `GLIMMER_TREE_POLICY=adaptive` 또는 0보다 큰 호스트 캐시와 함께 쓰면 실행기가 시작을 거부합니다. 여러 GPU나 드라이버에서 동일한 출력이 보장되지는 않습니다.

## 입력 타일과 CUDA 그래프

- **분할 프리필**은 8비트 텍스트 연산에서 실제 입력 행이 512개를 초과하고 128로 나눈 나머지가 1~64일 때만 동작합니다. 예를 들어 1,025행은 해당하고 1,024행과 1,473행은 해당하지 않습니다. 한 번 양자화한 입력의 완전한 타일은 16워프, 끝은 8워프로 처리합니다. 12비트 연산과 이미지 임베딩은 기존 경로를 유지합니다.
- **그래프 버킷**은 SM75에서 앞쪽의 첫 패킹 연산을 기준으로 8·16·24·32행을 구별해 CUDA 그래프를 저장합니다. 흔한 16·32행은 즉시 캡처할 수 있고, 다른 좁은 폭은 반복될 때 캡처합니다. 그래프가 더 많이 남을 수 있으므로 캡처 횟수와 메모리 사용량, 요청 시간을 함께 보세요.

## 동적 트리 검증

```bash
SLOTS=2 CTX=262144 MODE=tree NODES=16 GLIMMER_TREE_POLICY=adaptive ./run.sh
```

기본 `static`은 기존의 문맥 길이와 확률 기반 성장 규칙을 유지합니다. `adaptive`는 한 번에 검증할 **최대 노드 수**를 요청별로 8개 또는 16개로 고릅니다. 초안 모델의 제안 길이 상한은 15토큰으로 유지됩니다. `SPEC_TREE_TOTAL`은 동시 요청들이 나누는 별도 예산입니다.

- 온도 0인 텍스트 생성에서 단독·동시 비용을 따로 측정합니다. 입력 처리, 이미지, 샘플링 요청이 섞인 단계나 슬롯의 검증 예산이 16보다 작은 단계 등은 조절 대상에서 제외됩니다.
- 처음 16회는 상한 16으로 측정합니다. 회당 평균 확정 토큰이 4개를 넘으면 16회 더 유지합니다. 그 외에는 다른 상한을 4회 시험합니다. 총 소요 시간을 확정 토큰 수로 나눈 비용이 8% 넘게 줄어야 전환하며, 비교 후 32회 동안 선택을 유지합니다.
- 요청이 끝나거나 취소되면 측정 기록을 초기화합니다. 연산 폭에 따라 생성문이 달라질 수 있습니다. 초안 수가 줄어도 전체 시간이 줄어드는지 별도로 확인하세요.

## 로그와 시험 명령

서버를 시작하기 전에 필요한 추적 변수만 `1`로 지정하세요. 추적은 기본적으로 꺼져 있습니다. 상세 로그가 시간 측정에 영향을 줄 수 있어 속도를 비교할 때는 두 구성의 로깅 조건을 맞추세요.

| 확인할 기능 | 로그에서 찾을 문자열 | 해석 |
|---|---|---|
| 대화 보호 | `glimmer_protect kept=` | 다른 유휴 슬롯을 골랐습니다. 없으면 `id_slot`과 여유 슬롯을 확인하세요. |
| 짧은 요청 | `glimmer_schedule repro=0 byield=1`, `glimmer_byield peer=` | 첫 줄은 설정, 두 번째는 실제 양보입니다. |
| 이미지 | `glimmer_image_cache store`, `glimmer_image_cache hit` | 저장과 재사용을 구별합니다. |
| 재현성 | `glimmer_schedule repro=1 byield=0` | 슬롯 분할은 추가로 `/props`의 `n_ctx`에서 확인하세요. |
| `GLIMMER_TRACE_PREFILL=1` | `glimmer_sm75 split_prefill=128+64` | 분할 경로의 최초 실행입니다. |
| `GLIMMER_GRAPH_TRACE=1` | `glimmer_graph rows=` | `action=direct`, `capture`, `replay`를 비교합니다. |
| `GLIMMER_TREE_TRACE=1` | `glimmer_step cap=` | 단계별 상한, 노드 수, 확정 수와 시간입니다. `glimmer_budget`의 `switches`는 실제 전환 횟수입니다. |

아래 명령은 두 슬롯을 직접 사용합니다. 다른 요청이 없는 전용 서버를 먼저 시작하고, 다른 터미널에서 필요한 시험만 선택하세요. 기본 포트는 18279입니다. 바꿨다면 시험 명령에도 같은 `PORT`를 지정합니다. 설정을 비교할 때마다 새 서버에서 같은 입력을 보내세요.

| 명령 | 확인할 값 |
|---|---|
| `python3 tests/experiments.py protect` | `utility`와 `return`의 `seconds`, 복귀 시 `cached` |
| `python3 tests/experiments.py yield` | 두 슬롯 순서에서 `short.visible`과 `long.seconds` |
| `python3 tests/experiments.py repro` | 같은 입력을 네 번 보냈을 때 `output_hash` 일치 여부 |
| `python3 tests/experiments.py tile` | 경계 길이별 `prompt_ms`와 출력 해시 |
| `python3 tests/experiments.py graph` | 단독·동시 요청의 시간과 그래프 로그 |
| `python3 tests/experiments.py draft` | 512·4,096토큰 입력, 384토큰 출력에서 시간과 해시. `static`과 `adaptive`를 각각 실행 |
| `python3 tests/vision.py --extended` | 새 비전 2슬롯 기준 서버에서 이미지·텍스트 혼합, 취소, 슬롯 재사용. 스트림 하나를 의도적으로 끊습니다. |

GPU 없이 실행 옵션의 유효성만 확인하려면 `python3 tests/check_profiles.py`를 실행하세요.
