# v0.7.0 장문과 세션 관리

[English](sessions.md) · [개발 범위](roadmap.ko.md) · [기존 동시 요청 옵션](experiments.ko.md) · [시험 기록](../benchmarks/sessions/README.md)

v0.7.0 개발 소스를 새 디렉터리에 준비하세요. 아래 명령은 Linux용 `run.sh` 기준입니다. v0.6.3 설치본에는 새 옵션이 없습니다. 기존 모델 경로를 사용할 때는 설치와 실행에서 같은 `MODELS`를 지정하세요.

```bash
VISION=1 ./install.sh
VISION=1 SLOTS=2 CTX=262144 CACHE_RAM=0 ./run.sh
```

기본 실행에서는 아래 기능이 모두 꺼져 있습니다. 한 번에 한 설정씩 바꿔 보세요. 두 슬롯은 모델과 256K 문맥 풀을 공유합니다. 입력, 출력, 초안 검증 공간까지 합산합니다.

| 상황 | 시작 옵션 | 저장 위치와 수명 |
|---|---|---|
| 유휴 해제 후 같은 시스템 지침과 도구 정의를 다시 읽음 | `GLIMMER_WARM_DIR`과 등록 도구 | 승인된 접두부 한 개의 KV 파일. 서버 종료 후에도 유지 |
| 긴 대화가 밀려나 다른 슬롯에서 다시 시작함 | `GLIMMER_SESSION_MIB=512` | 프로세스 RAM. 오래 사용하지 않은 항목부터 퇴출 |
| 공통 문서를 슬롯 사이에 복사할 때 호스트 전송이 부담됨 | `GLIMMER_DEVICE_COPY=1` | 같은 GPU의 독립된 KV 셀. 슬롯별 별도 사본 |
| 서로 다른 이미지 앞에 같은 긴 텍스트가 있음 | `GLIMMER_MEDIA_PREFIX=1` | 두 요청의 첫 이미지보다 앞선 공통 텍스트만 사용 |
| 요청 순서에 따라 답이 바뀜 | `GLIMMER_SLOT_TRACE=1` | 서버 로그에 슬롯 배정, 공통 길이와 입력 묶음 경계 기록 |

## 1. 고정 접두부 등록과 재시작

Warm Start는 모델 재로딩 후 입력 처리량을 줄입니다. 모델과 프로젝터를 GPU에 다시 올리는 시간은 남습니다. OpenClaw 등 외부 실행기가 프로세스를 재시작한다면 같은 디렉터리와 시작 옵션을 새 프로세스에도 전달하세요.

서버 소유자만 접근하는 디렉터리를 프로필별로 준비하세요. 한 경로는 한 서버와 신뢰 범위 안에서만 사용하세요. 예시에서 `GLIMMER_WARM_MIB=256`은 저장 파일 한도입니다. 범위는 1~2,048MiB이며, 경로를 지정하지 않으면 파일을 만들지 않습니다.

```bash
export GLIMMER_WARM_DIR="$HOME/.cache/glimmer-static"
mkdir -p -m 700 "$GLIMMER_WARM_DIR"
VISION=1 SLOTS=2 CTX=262144 GLIMMER_WARM_MIB=256 ./run.sh
```

다른 터미널에서 같은 경로를 사용합니다. 아래 예제의 지침은 고정된 공개 문구로 바꿔도 됩니다. 선택적으로 `tools`에 OpenAI 형식의 함수 정의 배열을 넣으세요. 도구 호출 결과, 대화 기록, 사용자 첨부, 자격 증명은 등록하지 마세요.

```bash
export GLIMMER_WARM_DIR="$HOME/.cache/glimmer-static"
printf '%s\n' '{"system":"Return only the requested number.","reasoning_effort":"low"}' > "$GLIMMER_WARM_DIR/profile.json"
python3 tools/warm_prefix.py "$GLIMMER_WARM_DIR/profile.json"
curl -fsS http://127.0.0.1:18279/v1/chat/completions \
  -H 'Content-Type: application/json' \
  -d '{"model":"muse-glimmer-1.5-30b","messages":[{"role":"system","content":"Return only the requested number."},{"role":"user","content":"Reply with 42."}],"cache_prompt":true,"reasoning_effort":"low","temperature":0,"max_tokens":256}'
```

1. 등록 도구는 로컬 서버에 합성 질문을 보내 템플릿을 적용하고 첫 사용자 메시지 직전까지의 토큰 수와 SHA-256만 `prefix.id`에 기록합니다. 포트를 변경했다면 `--port`로 지정하세요.
2. 승인한 토큰으로 시작하는 첫 새 입력을 읽으면 서버가 그 경계에서 멈춰 본 모델과 DFlash2 초안 상태를 `prefix.kv`에 저장하고 나머지를 처리합니다. `glimmer_warm store`를 확인하세요.
3. 서버를 종료하고 같은 명령으로 다시 시작한 뒤 사용자 질문만 바꿔 보내세요. `glimmer_warm hit`와 `timings.cache_n`으로 복원량을 확인합니다. `cache_prompt=false`인 요청은 이 기능을 건너뜁니다.
4. 모델, 템플릿, 날짜, 도구, 지침, 추론 강도 등이 달라져 접두부가 바뀌면 다시 등록하세요. 이미 읽은 승인 정보는 프로세스에 남으므로 변경 후 재시작하세요. 일치하지 않거나 손상된 상태는 재계산합니다.

KV에는 지침의 정보가 담길 수 있습니다. 파일은 암호화되지 않습니다. 소유자 전용 절대 경로(0700)를 사용하고 다른 사용자가 만든 스냅샷을 넣지 마세요. 저장을 끄려면 `GLIMMER_WARM_DIR`를 제거하고 재시작하세요. 기존 파일은 자동 삭제되지 않습니다.

## 2. 슬롯 전환과 KV 관리

```bash
VISION=1 SLOTS=2 CTX=262144 GLIMMER_SESSION_MIB=512 ./run.sh
```

`GLIMMER_SESSION_MIB`는 0~8,192MiB의 별도 RAM 예산입니다. 재사용 가능한 텍스트가 2,048토큰 이상이면 스냅샷을 저장할 수 있습니다. 이미지가 있다면 첫 이미지 앞에서 멈춥니다. 입력이 16,384토큰 미만이면 마지막 토큰 하나를 출력 계산에 남깁니다. 그 이상은 끝 128토큰을 따로 계산해 마지막 요청 번호나 문서 끝을 수정해도 앞부분을 재사용할 수 있도록 합니다. 새 입력과 정확히 일치하고 현재 슬롯보다 더 많이 복원할 수 있는 가장 긴 항목을 우선합니다. 본 모델과 초안의 위치와 슬라이딩 윈도우 범위를 확인하고 실패하면 다시 읽습니다.

각 스냅샷에는 토큰과 두 모델의 상태가 들어갑니다. 용량보다 큰 항목은 건너뛰며 저장·복원 중 임시 메모리와 기존 체크포인트는 별도로 듭니다. 저장 비용은 첫 요청에 포함됩니다. 서로 신뢰하는 요청에만 사용하세요. 이 캐시는 프로세스 종료 시 사라집니다. 비전에서는 기존 `CACHE_RAM=0`을 유지하세요. `GLIMMER_REPRO=1`은 RAM 세션 캐시 및 Warm Start와 함께 쓸 수 없습니다.

세션 캐시나 Warm Start를 켜면 짧은 텍스트 요청에서도 본 모델과 초안의 슬라이딩 윈도우를 함께 확인합니다. 별도 스냅샷이 적중하지 않아도 같은 슬롯의 재사용 길이와 계산 묶음이 달라질 수 있습니다. 생성 길이와 정답을 함께 비교하세요.

## 3. GPU 복사와 첫 이미지 경계

```bash
VISION=1 SLOTS=2 CTX=262144 GLIMMER_PREFIX_COPY=1 \
  GLIMMER_DEVICE_COPY=1 GLIMMER_MEDIA_PREFIX=1 ./run.sh
```

두 기능은 각각 독립적으로 켤 수 있습니다. 공통 접두부 복사가 활성화된 다중 슬롯에서만 동작합니다. `GLIMMER_MEDIA_PREFIX`에는 비전이 필요합니다. 두 요청 모두 프롬프트 재사용을 허용하고, 주는 슬롯이 입력을 처리하는 중이어야 합니다.

- GPU 복사는 본 모델과 초안의 KV 행을 다른 슬롯의 독립 셀로 옮깁니다. 위치 정보는 호스트에서 처리합니다. `glimmer_prefix restored`의 `path=device`와 바이트 수를 확인하세요. 실패하면 호스트 복사를 시도하고 복원이 불가능하면 입력을 다시 계산합니다.
- 두 입력 중 먼저 나오는 이미지 앞에서 복사를 멈춥니다. 같은 이미지라도 이미지 행과 그 이후 텍스트는 슬롯 간에 복사하지 않습니다. 같은 슬롯에서 인코더 출력을 재사용하는 [이미지 캐시](vision.md#optional-image-cache)는 별도 기능입니다.

## 4. 확인 방법

전용 서버와 합성 자료만 사용하세요. 각 시험 그룹은 다른 요청이 없는 새 서버에서 시작합니다. 테스트 클라이언트는 기본 포트 18279를 사용합니다.

| 서버 설정 | 다른 터미널에서 실행 |
|---|---|
| 빌드 후 GPU 추론 없이 검사 | `python3 tests/check_profiles.py`, `./tests/session.sh` |
| 빈 전용 Warm Start 디렉터리, 두 터미널에서 같은 경로 지정 | `python3 tests/sessions.py warm` 실행 후 서버를 재시작하고 `python3 tests/sessions.py reload` |
| RAM 세션 512MiB, 2슬롯 | `python3 tests/sessions.py ram` 또는 `python3 tests/sessions.py edits` |
| 비전 2슬롯, 이미지 앞 텍스트 재사용 켬 | `python3 tests/sessions.py media` 또는 `python3 tests/vision.py --extended --media-prefix` |
| 비전 2슬롯, `CTX=262144` | `python3 tests/long_vision.py --length 32768`. 길이 131072, 258048도 지원 |
| 2슬롯, `GLIMMER_SLOT_TRACE=1` | `python3 tests/slot_diagnostics.py`로 생성 토큰 차이를, `--recall-only`로 정답을 비교 |

로그의 `glimmer_assign`은 요청한 슬롯과 실제 배정, `glimmer_chunk`는 입력 처리 시작 위치와 행 수를 보여 줍니다. `first_difference`는 같은 입력의 고정 배정 첫 회차와 비교한 첫 차이의 0 기준 위치이며 `null`이면 일치합니다. 고정 길이 생성문이 달라졌다는 사실만으로 정답률을 판단할 수 없습니다.
