---
kind: queue
updated: 2026-10-19
---

# 페이즈 큐 — aigsprac

> 감독 세션(`/supervise-aigsprac`)이 idle 일 때 이 표에서 `approved && 선행 done && 🔴 아님` 인 항목을
> 골라 착수한다. 큐에 없는 페이즈 신설·`approved` 전환은 **사용자 확인 사항**이다(설계 D-4).
> 2026-09-02 이전에는 `~/.local/state/orchestrate/supervisor/queue-drafts/aigsprac.md` 초안이 정본이었다 —
> 이 파일이 그 초안을 대체한다.

| id | slug | 근거 문서 | 선행 | 위험 | approved | 상태 |
|---|---|---|---|---|---|---|
| K-SH1 | supervisor-hardening | [PHASE17_supervisor-hardening.md](PHASE17_supervisor-hardening.md) (원 근거: `~/docs/2026-09-02-prime-agent-review.md` §2 상 A1~A4 + 감독 시작 계층 키트 이관) | Phase 16 supervisor-bootstrap — **done** (PR #14) | 보통 — 스크립트·프로토콜·설치 매니페스트, 감독 상태 파일 스키마 변경(`owner`) 포함 | **true** (사용자 승인 2026-09-02 "좋아, 추가해보자") | **done** (Phase 17 — 파트 17-1~17-4, 마감 커밋까지. 병합·`phase-close` 는 감독) |
| K-RD1 | run-delegation-reconcile | 동료 세션 인계 2026-09-02 + 감독 실측: 킷 정본 `f3cad341` 을 쓰는 프로젝트가 **0** 인 4판 드리프트(`340a88c1` console·bot / `7a0cb7c7` polybuilder / `e7f479e1` s-orch·dashboard·k-stock·cloak) | K-SH1 | **높음** — 전 프로젝트 위임 경로. tobuilder-console 의 미커밋 로컬 수정(프로젝트 로컬 model-policy 폴백·한도 시그니처 확장) 흡수 선행, 단순 덮어쓰기 금지 | **true** (사용자 승인 2026-09-02) | **done** (Phase 18 — PR #19 병합 2026-09-24 · `phase-close` 완료. 각 프로젝트 전파는 별도) |
| K-OC2 | serve-freshness-check | 동료 세션 인계 2026-09-02 + 감독 실측: 킷 `core/scripts/opencode-serve-ctl.sh`(281줄)에 신선도 개념 없음, `~/.local/bin/model-doctor-cron.sh`·`opencode-autoupdate.sh` 는 매니페스트에 없는 호스트 전용 자산 | K-RD1 | 보통 — 크론·serve 수명주기. `/proc` 의존이라 macOS 대응 필요(현행 판의 **조용한 skip** 을 그대로 옮기지 말 것) | **true** (사용자 승인 2026-09-02) | **done** (Phase 21 — PR #25 병합 2026-10-20) |
| K-SH2 | supervisor-hardening-2 | `~/docs/2026-09-02-prime-agent-review.md` §2 중 B1~B7 + PITFALLS 39(접미사 task 조회 누락) + Phase 17 잔여(지시서 "후속 제안"·"구조 리뷰") | K-SH1 — **done** | 보통 | false — **K-SH1 실측 완료, `approved` 판단 대상**(사용자 확인 필요) | pending |
| K-SH3 | escalation-resume-injection | 같은 보고서 §2 B8 — `claude -p --resume` 이 `--allowedTools`·`--append-system-prompt-file` 을 유지하는지 드라이 런 선행 | K-SH1 — **done** · 드라이 런 결과 | ⚠️ "파트=프로세스" 원칙의 예외 — 드라이 런 결과에 따라 방향 결정 필요 | false | blocked (드라이 런 미실시) |
| K-PR2 | procedure-selective-port | `~/docs/2026-09-23-aigsparc-drift-report.md` §4 — 호스트 `~/.claude/supervisor/PROCEDURE.md` 2,492줄 vs 키트 `core/supervisor/PROCEDURE.md` 169줄(2026-09-24). 판별 질문 넷(주어·목적어 치환 가능 / 명령형 한 문장 / 기제가 하네스·도구 소속 / 40줄 초과는 서술) · 상한 400줄 · 프로젝트 명사 0 게이트 | K-SV1 | 보통 — 감독 절차 정본. 호스트 사건 기록(계수·표본·논쟁)은 옮기지 않는다 | **true** (사용자 승인 2026-10-19 · 최신화 계획 전체 승인) | pending (계획 26행 · SP-5 동반) |
| K-EC1 | ecc-rules-pack-isolation | 같은 보고서 §3 + 홈 세션 2026-09-20 실측: 전역 ECC 언어 규칙 팩이 `.ts` Read 한 번에 19파일 104K자 로드 → 쓰지 않는 13팩을 `~/.claude/ecc-rules-inactive/` 로 격리해 6파일 18K자(-83%). `install.sh` 의 ECC 단계에 격리(팩 목록 인자, 되돌리기 명령 포함)를 넣고 `kit-doctor` 가 재설치 뒤 재격리 필요를 검사 | K-PC3 | 낮음 — 설치 단계 추가. ECC 인스톨러는 `rules/` 통째라 설치 후 격리가 유일한 레버 | **true** (사용자 승인 2026-10-19 · 최신화 계획 전체 승인) | pending (계획 24행 · SP-2..4 흡수) |
| K-HL1 | herdr-launcher-adapter | 같은 보고서 §3 — 호스트 `~/.local/bin/supervise-session.sh`(herdr named session + 프로젝트별 workspace, 2026-09-14 tmux 에서 전환)는 키트에 원본이 없다. 선택 어댑터로 | K-PR2 | 보통 — 선택 설치 | **true** (사용자 승인 2026-10-19 · 최신화 계획 전체 승인) | pending (계획 31행) |
| K-SC2 | script-sync | 최신화 계획 `~/docs/2026-10-19-aigsparc-refresh-plan.md` 21행 — phase-tools(event·handoff --resume)·serve-ctl(reload)·run-delegation init-wait·docs-index --check ← 호스트 정본(봇) | K-RD1 — **done** | 보통 — 위임 스크립트 자체 수정(동결 사본 필수) | **true** (사용자 승인 2026-10-19 · 최신화 계획 전체 승인) | **done** (Phase 21 — PR #25 병합 2026-10-20) |
| K-ST1 | install-safety | 최신화 계획 `~/docs/2026-10-19-aigsparc-refresh-plan.md` 22행 — stamp 가 kit-doctor.sh 자기 치환(B1)·ECC `--no-hooks` 누락으로 settings.json 덮어쓰기(B2)·ECC/superpowers 미고정(B3)·레지스트리 미생성·`__EVENTS_JSONL__`(B4) | K-SC2 | 보통 — 설치기가 사용자 홈을 건드림. 병합 직후 공개 릴리스(사용자 결정 2026-10-19) | **true** (사용자 승인 2026-10-19 · 최신화 계획 전체 승인) | pending — B2(ECC `--no-hooks`)는 Phase 22 에서 먼저 처리(PR #26 병합 2026-10-20, 사용자 지시). B1·B3·B4 남음 |
| K-PC3 | part-contract-merge | 최신화 계획 `~/docs/2026-10-19-aigsparc-refresh-plan.md` 23행 — part-protocol 양방향 병합·허용 목록 일반 줄·LESSONS.json 결정·guard-spec class/collect-once | K-ST1 | 보통 | **true** (사용자 승인 2026-10-19 · 최신화 계획 전체 승인) | pending |
| K-SV1 | supervisor-tools | 최신화 계획 `~/docs/2026-10-19-aigsparc-refresh-plan.md` 25행 — telemetry·actions-resume·lessons-lookup·instruction-check 델타·decisions-since | K-EC1 | 낮음 | **true** (사용자 승인 2026-10-19 · 최신화 계획 전체 승인) | pending |
| K-LS1 | lessons-structure | 최신화 계획 `~/docs/2026-10-19-aigsparc-refresh-plan.md` 27행 — INDEX/FIND/WINS 템플릿 + 일반 교훈 | K-PR2 | 낮음 | **true** (사용자 승인 2026-10-19 · 최신화 계획 전체 승인) | pending |
| K-GT4 | gates-template | 최신화 계획 `~/docs/2026-10-19-aigsparc-refresh-plan.md` 28행 — gates.sh 엔진·온보딩 슬롯·baseline JSON·parity 템플릿 | K-LS1 | 보통 | **true** (사용자 승인 2026-10-19 · 최신화 계획 전체 승인) | pending |
| K-W15 | opencode-part-executor | 최신화 계획 `~/docs/2026-10-19-aigsparc-refresh-plan.md` 29행 — run-part-opencode·review-claude·part-orchestrator 템플릿(13 이음매)·part-opencode 레시피·pilot-compare·part-monitor-gate | K-GT4 | 보통 — 파트 실행기 교체 | **true** (사용자 승인 2026-10-19 · 최신화 계획 전체 승인) | pending |
| K-OC3 | opencode-refresh | 최신화 계획 `~/docs/2026-10-19-aigsparc-refresh-plan.md` 30행 — 모델 시드 현행화(xai 제거)·effort 옵션·autoupdate·model-doctor 크론 래퍼·옵트인 크론 | K-W15 | 낮음 | **true** (사용자 승인 2026-10-19 · 최신화 계획 전체 승인) | pending |
| K-CT1 | cto-family-layer | 최신화 계획 `~/docs/2026-10-19-aigsparc-refresh-plan.md` 32행 — family 설정·`stamp_supervisor --cto`·CTO.md/cto-recipes 템플릿(+ 전달 규칙: CTO 단일 입구·경계 묶음·슬롯)·cto-digest·recycle-sweep·cto-driver | K-HL1 | 높음 — 다중 감독 전제. 단일 프로젝트 설치는 무변경이어야 함 | **true** (사용자 승인 2026-10-19 · 최신화 계획 전체 승인) | pending |
| K-JV1 | jev-optional | 최신화 계획 `~/docs/2026-10-19-aigsparc-refresh-plan.md` 33행 — goal-rank·ask-gate·digest drift·lessons --jev 를 키+family 플래그 뒤로 | K-CT1 | 보통 | **true** (사용자 승인 2026-10-19 · 최신화 계획 전체 승인) | pending |
| K-HD7 | optional-hardening | 최신화 계획 `~/docs/2026-10-19-aigsparc-refresh-plan.md` 마지막 행 — scratch 진입점·protected-paths 가드·ui-visual-reviewer·QUEUE 계수 규칙 | K-JV1 | 보통 | false | pending |

## K-RD1 방향 (사용자 결정 2026-09-02)

**「소비자 판을 키트로 승격」** — 킷 정본 강제가 아니다. 실사용 검증을 거친 3판의 차이를 대조해 통합본을
만들고 그것을 킷 정본으로 올린다. 각 프로젝트로 되돌리는 전파는 **별도 작업**(프로젝트별 감독 세션 소관)이고
이 페이즈는 킷 정본 확정까지다.

## K-OC2 배경 (실측)

`opencode-autoupdate.sh` 의 serve 재활용이 `UPGRADED=1` 안에만 있어 **설정 변경은 영원히 serve 에 반영되지 않았다**.
serve 가 08-13 기동분으로 19일간 `/proc/<pid>/exe` = `(deleted)`, 09-01 설정 변경도 미반영이었다.
호스트에는 이미 검사가 들어갔다(양방향 검증 완료 — 스큐 시 STALE, 재활용 후 신선). 이 페이즈는 그 검사를
킷 자산으로 추출하는 것이며, 크론 래퍼를 편입할지 `serve-ctl` 서브커맨드로 넣을지는 착수 시 결정한다.

## 상태 값

`pending`(착수 전) · `in-progress`(페이즈 진행 중) · `done`(병합·`phase-close` 완료) ·
`blocked`(선행 미해소 또는 방향 결정 대기).
