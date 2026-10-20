# 변경 기록

aigsparc 의 주요 변경을 최신순으로 적는다. 항목 하나 = 공개 릴리스 하나(`release: sync with private development
through <날짜>`). **이미 키트를 쓰고 있다면 옮겨 갈 항목의 「업그레이드」 절을 꼭 읽는다** — `./install.sh` 는 전역
자산 일부만 갱신하고, 프로젝트에 이미 찍어 둔 파일은 절대 덮지 않는다.

English: [CHANGELOG.md](CHANGELOG.md)

## 업그레이드가 어디까지 닿는가

| 대상 | `git pull && ./install.sh` 로 갱신? | 할 일 |
|---|---|---|
| 키트의 `~/.claude/skills/*`·`~/.config/opencode/opencode.json`(이전 파일 백업)·생성되는 `model-policy.json` | 예 | — |
| `~/.claude/commands`·`~/.claude/supervisor`·`~/.local/bin/{supervisor-state.sh,skillpack-update-check.sh}` 등 매니페스트 파일 | **없을 때만** — `./install.sh --doctor --add-missing` 은 빠진 파일만 채우고 덮지 않는다 | `./install.sh --doctor` 가 `DRIFT` 줄로 알려 준다. 새 판이 필요하면 키트에서 손으로 복사 |
| 프로젝트에 이미 찍힌 스크립트(`<프로젝트>/scripts/*`) | **아니오** — `new-project.sh`·`adopt-project.sh` 는 있는 파일을 덮지 않는다 | 바뀐 파일을 `core/scripts/` 에서 각 프로젝트로 복사(먼저 diff) |
| 직접 고친 프로젝트 문서·로스터(`.claude/orchestrate.md`·`CLAUDE.md` 등) | 아니오 | 항목에 적혀 있으면 손으로 병합 |

프로젝트별 스크립트 갱신(키트 체크아웃에서, 프로젝트마다 한 번):

```bash
P=/path/to/your/project
for f in opencode-serve-ctl.sh phase-tools.py docs-index.py run-delegation.sh; do
  diff -q core/scripts/$f "$P/scripts/$f" || cp core/scripts/$f "$P/scripts/$f"
done
```

그 파일들을 직접 고쳐 쓰고 있었다면 먼저 `diff` 로 확인하고, 복사한 뒤 내 수정을 다시 얹는다. 프로젝트의
`scripts/*` 가 키트 체크아웃을 가리키는 심링크라면 건너뛴다 — `git pull` 로 이미 갱신됐다.

---

## 2026-10-20

### 수정 — 🔴 ECC 설치가 Claude Code 훅을 덮어쓸 수 있었다
- `install.sh` 3/7 단계가 ECC(everything-claude-code) 인스톨러를 **`--no-hooks` 없이** 돌려, ECC 훅 런타임이
  `~/.claude/settings.json` 에 써지며 기존 훅을 대체할 수 있었다.
- 이제 먼저 `./install.sh --dry-run <언어> --no-hooks` 를 돌린다. dry-run 이 실패하거나(출력 마지막 20줄을 보여 준다)
  계획에 `settings.json` 이 나오면(해당 줄을 보여 준다) 경고와 함께 ECC 단계만 건너뛰고 나머지 설치는 계속한다.
  실제 설치는 항상 `--no-hooks` 다.
- 실제 ECC 설치가 실패하면 이제 `install.sh` 를 멈추지 않고 경고 후 계속한다.

**영향 대상**: 2026-09-24 까지의 키트로 `./install.sh <언어…>`(ECC 언어 지정)를 실행한 사람.
**확인 방법**:
1. `~/.claude/ecc/install-state.json` 의 `request.hookConsent` — `"declined"` 면 훅이 설치되지 않았다. 그 밖의 값
   (`"enabled"`·`null`·없음)이면 2단계로.
2. `~/.claude/settings.json` 의 `hooks` — ECC 훅 명령은 ECC 훅 스크립트(`scripts/hooks/…`·`CLAUDE_PLUGIN_ROOT`·
   `everything-claude-code` 체크아웃 경로)를 가리킨다. 원하지 않았다면 파일을 백업한 뒤 그 항목을 지우고, 내 훅은
   백업이나 dotfiles 에서 되살린다.

### 추가 — opencode serve
- `opencode-serve-ctl.sh reload` — 한 디렉터리(`OPENCODE_SERVE_ACTION_DIR=<절대 경로>`)에 대해 serve 가 캐시한
  인스턴스를 버려, 고친 `.opencode/agent/*`·설정을 serve 재시작 없이 읽게 한다(재시작하면 다른 프로젝트의 실행 중
  세션이 죽는다). 그 디렉터리에서 파트가 도는 중이면 거부(exit 65)하고, 끝나면 에이전트 목록으로 검증한다.
- `opencode-serve-ctl.sh freshness` — `NOT_RUNNING`·`FRESH`·`STALE`·`UNKNOWN` 을 출력한다. serve 기동 시각
  (`/proc/<pid>/stat` + 부팅 시각 → `OPENCODE_SERVE_START_EPOCH` → `ps -o lstart=`)을 `opencode.json`·
  `model-policy.json`·`provider-models.json` mtime 과 비교하고 바이너리 교체를 본다. 판정할 수 없으면 `UNKNOWN`(exit 3)
  이지 절대 `FRESH` 가 아니다.
- `opencode-serve-ctl.sh recycle` — `STALE` 이고 위임 락이 없을 때만 serve 를 멈춘다(`RECYCLED`, 아니면 `STALE_BUSY`).
  다음 위임이 다시 띄운다. 위임 락이 없는 세션(대화형 attach)은 감지하지 못하니 opencode 를 대화형으로 쓰지 않을 때
  돌린다. 키트는 크론을 설치하지 않는다 — opt-in 예시 줄과 종료 코드표는 README 에.
- `create` 는 30초 타임아웃 + 1회 재시도, 디렉터리 이름은 허용 문자 검사(심링크를 푼 뒤에도 다시).

### 추가 — 페이즈 도구
- `phase-tools.py event` — 구조화 이벤트 한 줄 기록(손으로 쓰던 `tee -a …events.jsonl` 대체).
- `phase-tools.py handoff --resume` — HANDOFF 파일에서 이어 갈 지점을 출력.
- `docs-index.py --check` — `docs/phases/INDEX.md` 가 낡았으면 0 이 아닌 코드로 종료. 보존 행·결정적 정렬.

### 변경
- `run-delegation.sh`: init 대기가 `DELEGATION_INIT_WAIT_SEC`(기본 **600초**, 이전엔 120초 고정)로 바뀌었다. 새
  모델의 첫 응답이 느려, 세션은 계속 일하는데 `STALLED_AT_INIT` 으로 판정돼 같은 작업이 중복 실행됐다. 잘못된
  값은 경고 후 600 으로 돌아간다.

### 업그레이드
1. `git pull && ./install.sh <늘 쓰던 옵션>` — 앞으로의 설치에 ECC 수정이 적용된다.
2. 이전에 ECC 를 설치했다면 위 settings.json 확인을 한다.
3. 「업그레이드가 어디까지 닿는가」의 루프로 프로젝트별 스크립트를 갱신한다
   (`opencode-serve-ctl.sh`·`phase-tools.py`·`docs-index.py`·`run-delegation.sh`).

### 알려진 문제 (수정 예정)
- `new-project.sh`·`adopt-project.sh` 로 찍은 프로젝트에 복사된 `scripts/kit-doctor.sh` 는 자기 안의 `__PROJECT__`
  자리표시자까지 치환돼, `--add-missing` 이 빠진 `supervise-<프로젝트>` 커맨드를 채울 때 프로젝트명을 넣지 못한다.
  수정 전까지는 프로젝트 사본 대신 키트 체크아웃에서 `./install.sh --doctor --add-missing` 으로 돌린다.
- ECC 가 검증된 버전에 고정돼 있지 않다 — 인스톨러가 업스트림 HEAD 를 따른다.
- ECC 단계를 건너뛰어도 설치 마지막 요약에 수동 단계로 나오지 않는다 — 설치 출력의 경고를 확인한다.

---

## 2026-09-24
- run-delegation: 하류 4판을 한 스크립트로 통합(한도·프로바이더 오류 시그니처).
- phase-tools: 저장소 루트 앵커, 감독 도구 추가.
- 파트 계약 수선과 `/restart-prep` 커맨드.

## 2026-09-08
- `kit-doctor`: 설치 자가진단·누락 자산 채우기(`--doctor`·`--add-missing`), 심링크 진입점.
- 위임 관측성: run-delegation v3 이벤트·한도 시그니처, model-policy 2스코프(프로젝트 우선, 다음 호스트).
- 감독: `/supervise` 커맨드·`PROCEDURE.md`·`supervisor-state.sh` — 페이즈를 파트 단위로 모는 홈 세션.
- `skillpack-update-check`: 스킬 팩 업데이트 일일 감지(알림만, 자동 적용 없음).
- task 상태 기계판독화(frontmatter + `phase-tools tasks`), docs-index 가 `DESIGN_`·`PLAN_` 문서 인식.

## 2026-08-17
- aigsprac 으로 리브랜딩(현재 표기 aigsparc).

## 2026-08-14
- `--containers=dashboard`: 설치기에 usage-dashboard 컨테이너 옵션.
- 설치 마법사(방향키 TUI·뒤로 가기·구독 인증·브라우저 컨테이너·chrome-devtools-mcp).
- run-delegation v3: opencode serve attach + 프로젝트별 락, `opencode-serve-ctl.sh` 데몬 관리.
