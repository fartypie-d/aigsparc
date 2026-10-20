#!/usr/bin/env python3
"""페이즈 문서 인덱스 생성기.

저장소의 docs/phases/를 우선하고, 없으면 기존 DOCs/ 하위의 작업 지시서·리뷰·조사 문서를
스캔해 해당 디렉터리의 INDEX.md 표를 재생성한다.
문서 상단 frontmatter(--- ... ---)를 우선 읽고, 없으면 파일명·H1에서 best-effort 추출한다.

사용:  python3 scripts/docs-index.py          # docs/phases/INDEX.md 또는 DOCs/INDEX.md 갱신
      python3 scripts/docs-index.py --check  # 쓰지 않고, 낡았으면 차이를 stderr 에 찍고 exit 1
페이즈 종료 시(orchestrate 9단계) 한 번 실행하면 인덱스가 최신화된다.

기존 INDEX.md 표에 있는데 입력 문서가 없는 Phase 번호의 행은 지우지 않고 `(보존)` 표시를 붙여
옮기며 stderr 에 경고한다(F-261). 같은 Phase 번호의 문서가 있으면 새 행이 옛 행을 대신한다.
보존 행을 없애려면 INDEX.md 에서 그 줄을 손으로 지운다.

frontmatter 규약 (신규 문서 권장):
    ---
    phase: 119
    date: 2026-07-24
    kind: review            # task | review | investigation | design | plan
    domain: config, infra   # 콤마 구분
    status: done            # done | in-progress | superseded | decided | draft
    commits: 346172d        # 콤마 구분
    summary: 한 줄 요약
    ---
"""
from __future__ import annotations
import argparse
import difflib
import os
import re
import sys
from pathlib import Path
from typing import NamedTuple


# 규약: __file__ 의 심링크를 realpath 로 푼 뒤 프로젝트 루트를 판정한다.
# 부모가 core 이고 그 부모(grandparent) 에 킷 마커(core/install-manifest.tsv)
# 가 있으면 한 단계 더 올라간다(=킷 저장소 배치).
# 아니면 부모가 곧 프로젝트 루트다(=설치된 프로젝트 배치, <proj>/scripts/X).
def _resolve_project_root() -> Path:
    """__file__ 심링크를 실경로로 풀어 프로젝트 루트를 반환한다."""
    script_real = Path(os.path.realpath(__file__))
    script_dir = script_real.parent
    parent = script_dir.parent

    if parent.name == "core":
        grandparent = parent.parent
        if (grandparent / "core" / "install-manifest.tsv").is_file():
            return grandparent
    return parent


def default_docs_dir() -> Path:
    """문서 내용까지 확인해 기본 문서 경로를 계산한다."""
    root = _resolve_project_root()
    docs_phases = root / "docs" / "phases"
    legacy_docs = root / "DOCs"
    if docs_phases.is_dir() and any(
            is_included_document(path, docs_phases)
            for path in docs_phases.rglob("*.md")):
        return docs_phases
    if legacy_docs.is_dir():
        return legacy_docs
    return docs_phases

# 스캔 대상 (phase 문서만 — TODO/CTO_BRIEFING/specs/images/TEMPLATES 제외).
# reviews/ 디렉터리의 모든 .md는 패턴과 무관하게 포함한다(아래 main 참조).
INCLUDE_PATTERNS = (
    re.compile(r"^CURRENT_TASK.*\.md$"),
    re.compile(r"^AGENT_PROMPTS.*\.md$"),
    re.compile(r"^PHASE\d+.*\.md$", re.IGNORECASE),
    re.compile(r".*INVESTIGATION.*\.md$"),
    re.compile(r".*REVIEW.*\.md$", re.IGNORECASE),
    re.compile(r"^CASE_STUDY.*\.md$"),
    re.compile(r"^DESIGN([_.-].*)?\.md$"),
    re.compile(r"^PLAN([_.-].*)?\.md$"),
)


def is_included_document(path: Path, docs_dir: Path) -> bool:
    """인덱스 스캔 대상인지 판정한다."""
    if path.name == "INDEX.md":
        return False
    parts = path.relative_to(docs_dir).parts
    if any(part in ("TEMPLATES", "specs", "images") for part in parts):
        return False
    return "reviews" in parts or any(
        pattern.match(path.name) for pattern in INCLUDE_PATTERNS)


def parse_frontmatter(text: str) -> dict[str, str]:
    if not text.startswith("---"):
        return {}
    end = text.find("\n---", 3)
    if end == -1:
        return {}
    fm: dict[str, str] = {}
    for line in text[3:end].splitlines():
        if ":" in line:
            k, _, v = line.partition(":")
            fm[k.strip()] = v.strip().strip("[]")
    return fm


def h1(text: str) -> str:
    m = re.search(r"^#\s+(.+)$", text, re.MULTILINE)
    return m.group(1).strip() if m else ""


def extract(path: Path, docs_dir: Path) -> dict[str, str]:
    text = path.read_text(encoding="utf-8", errors="replace")
    fm = parse_frontmatter(text)
    rel = path.relative_to(docs_dir)
    name = path.name
    in_reviews = "reviews" in rel.parts
    archived = "archive" in rel.parts

    # phase
    phase = fm.get("phase", "")
    if not phase:
        m = re.search(r"[Pp][Hh][Aa][Ss][Ee][_\s]?(\d+)", name) or re.search(
            r"Phase\s+(\d+)", text[:400]
        )
        phase = m.group(1) if m else ""

    # date
    d = fm.get("date", "")
    if not d:
        m = re.search(r"(\d{4})[-_]?(\d{2})[-_]?(\d{2})", name)
        if m:
            d = f"{m.group(1)}-{m.group(2)}-{m.group(3)}"
        else:
            m = re.search(r"\d{4}-\d{2}-\d{2}", text[:400])
            # mtime 폴백은 쓰지 않는다 — 체크아웃마다 달라 --check 가 CI 에서 빨개진다.
            d = m.group(0) if m else "-"

    # kind
    kind = fm.get("kind", "")
    if not kind:
        if in_reviews or "CODE_REVIEW" in name:
            kind = "review"
        elif "INVESTIGATION" in name:
            kind = "investigation"
        elif name.startswith(("DESIGN_", "DESIGN.", "DESIGN-")):
            kind = "design"
        elif name.startswith(("PLAN_", "PLAN.", "PLAN-")):
            kind = "plan"
        elif name.startswith(("CURRENT_TASK", "AGENT_PROMPTS")):
            kind = "task"
        else:
            kind = "doc"

    # status
    status = fm.get("status", "")
    if not status:
        status = "archived" if archived else ("current" if name == "CURRENT_TASK.md" else "-")

    summary = fm.get("summary", "") or h1(text)
    summary = re.sub(r"\s+", " ", summary)[:80]
    domain = fm.get("domain", "-") or "-"
    commits = fm.get("commits", "") or "-"

    return {
        "phase": phase or NO_PHASE,
        "date": d,
        "kind": kind,
        "domain": domain,
        "status": status,
        "summary": summary,
        "commits": commits,
        "doc": str(rel).replace(" ", "%20"),
    }


# 출처: 프로젝트 저장소 docs-index 수선 판(2026-09-04 「docs-index 정렬을 전순서로」)을 Phase 19 에서 키트 원본으로 들여왔다.
def sort_rows(rows: list[dict[str, str]]) -> list[dict[str, str]]:
    """phase·date 내림차순으로 정렬한다. 동률은 doc 경로 오름차순으로 깬다.

    정렬 키가 (phase, date) 뿐이면 동률 행의 순서가 rglob 이 돌려주는 파일시스템
    순서에 좌우돼 기계마다 달라진다. 개발 호스트와 CI 러너에서 INDEX.md 가 다르게
    생성되면 드리프트 게이트가 정당한 이유 없이 빨개진다 (2026-09-04 실측:
    Phase 0 문서 2개가 phase·date 동률이라 로컬과 CI 러너의 행 순서가 어긋났다).
    파이썬 sort 는 안정 정렬이므로 doc 으로 먼저 정렬한 뒤 phase·date 로 다시 정렬하면
    동률 안에서 doc 오름차순이 보존된다. 입력 리스트는 바꾸지 않는다.
    """
    rows = sorted(rows, key=lambda r: r["doc"])
    rows.sort(key=lambda r: (phase_number(r["phase"]), r["date"]), reverse=True)
    return rows


TABLE_HEADER = "| Phase | Date | Kind | Domain | Status | Summary | 문서 | Commits |"
TABLE_SEPARATOR = "|---|---|---|---|---|---|---|---|"
PRESERVED_MARK = "(보존)"
NO_PHASE = "0"  # extract() 가 phase 를 못 찾은 문서에 주는 표지 — 번호가 아니다
UNESCAPED_PIPE = re.compile(r"(?<!\\)\|")
DOC_LINK = re.compile(r"^\[[^\]]*\]\(([^)\s]+)\)$")
# 생성기 자신이 쓰는 머리글 줄 — 재생성 때 사라져도 경고하지 않는다.
GENERATED_HEADER_PATTERNS = (
    re.compile(r"^# .* 인덱스 \(자동 생성 — `scripts/docs-index\.py`\)$"),
    re.compile(r"^> \d+개 페이즈 문서\. "),
    re.compile(r"^> 표는 수정하지 말 것 "),
    re.compile(r"^> 보존 행 \d+개 "),
)
MAX_DIFF_LINES = 40


def escape_cell(value: str) -> str:
    """표 셀 안의 `|` 를 `\\|` 로 이스케이프한다(이미 이스케이프된 것은 그대로)."""
    return UNESCAPED_PIPE.sub(r"\\|", value)


def phase_number(phase: str) -> int:
    try:
        return int(phase)
    except ValueError:
        return -1


def collect_rows(docs_dir: Path) -> list[dict[str, str]]:
    return [
        extract(p, docs_dir)
        for p in docs_dir.rglob("*.md")
        if is_included_document(p, docs_dir)
    ]


def format_row(r: dict[str, str]) -> str:
    cells = [r["phase"], r["date"], r["kind"], r["domain"], r["status"], r["summary"]]
    head = " | ".join(escape_cell(c) for c in cells)
    doc_link = f"[{Path(r['doc']).name}]({r['doc']})"
    return f"| {head} | {doc_link} | {escape_cell(r['commits'])} |"


class OldRow(NamedTuple):
    phase: str
    date: str
    doc: str  # 문서 링크 대상 — 링크가 없는 손 행이면 ""
    text: str  # 보존 표시를 뺀 행 원문


def parse_previous_index(text: str) -> tuple[list[OldRow], list[str]]:
    """기존 INDEX.md 에서 표 행과 손으로 쓴 머리글 줄을 뽑는다.

    열은 이스케이프되지 않은 `|` 로만 가른다. 행 원문은 Phase 셀 말고는 건드리지 않는다.
    """
    rows: list[OldRow] = []
    hand_lines: list[str] = []
    for raw in text.splitlines():
        line = raw.strip()
        if line in ("", TABLE_HEADER, TABLE_SEPARATOR):
            continue
        cells = UNESCAPED_PIPE.split(line)
        if line.startswith("|") and len(cells) >= 4:
            phase = cells[1].strip().removesuffix(PRESERVED_MARK).strip()
            link = DOC_LINK.match(cells[-3].strip()) if len(cells) >= 5 else None
            unmarked = "|".join(["", f" {phase} ", *cells[2:]])
            rows.append(OldRow(phase, cells[2].strip(), link.group(1) if link else "", unmarked))
        elif not any(p.match(line) for p in GENERATED_HEADER_PATTERNS):
            hand_lines.append(raw)
    return rows, hand_lines


def is_superseded(row: OldRow, new_docs: set[str], new_phases: set[str]) -> bool:
    """옛 행을 새 표의 행이 대신하는가.

    문서 링크가 있는 행은 같은 문서의 새 행만 대신한다 — phase 0 문서가 여럿이라
    번호로는 삭제를 못 본다. 링크 없는 손 행은 같은 Phase 번호의 새 행이 대신하되,
    「phase 없음」 표지 0 은 번호가 아니므로 대신하지 않는다.
    """
    if row.doc:
        return row.doc in new_docs
    return row.phase != NO_PHASE and row.phase in new_phases


def mark_preserved(row: OldRow) -> str:
    prefix = f"| {row.phase} |"
    return f"| {row.phase} {PRESERVED_MARK} |" + row.text[len(prefix):]


def preserved_warning(row: OldRow) -> str:
    what = f"Phase {row.phase} 행({row.doc})" if row.doc else f"Phase {row.phase} 행"
    return (
        f"docs-index: 경고 — {what}은 입력 문서가 없어 이전 INDEX.md 에서 보존했다"
        f" ({PRESERVED_MARK} 표시). 없애려면 INDEX.md 에서 그 줄을 손으로 지워라."
    )


def render_index(docs_dir: Path, previous: str | None) -> tuple[str, list[str], int]:
    """INDEX.md 본문과 stderr 경고 목록, 생성 문서 수를 만든다. 파일은 쓰지 않는다."""
    rows = collect_rows(docs_dir)
    old_rows, hand_lines = parse_previous_index(previous or "")
    new_docs = {r["doc"] for r in rows}
    new_phases = {r["phase"] for r in rows}
    preserved = [row for row in old_rows if not is_superseded(row, new_docs, new_phases)]
    warnings = [preserved_warning(row) for row in preserved] + [
        f"docs-index: 경고 — INDEX.md 의 손으로 쓴 줄은 옮기지 않는다(재생성마다 사라진다): {line[:80]}"
        for line in hand_lines
    ]

    # 같은 (phase, date) 는 문서 경로로 가른다 — rglob 순서는 파일시스템마다 달라 --check 가 흔들린다.
    keyed = [
        {"phase": r["phase"], "date": r["date"], "doc": r["doc"], "line": format_row(r)}
        for r in rows
    ]
    keyed += [
        {"phase": row.phase, "date": row.date, "doc": row.doc or row.text,
         "line": mark_preserved(row)}
        for row in preserved
    ]
    keyed = sort_rows(keyed)

    root = _resolve_project_root()
    try:
        docs_label = docs_dir.resolve().relative_to(root.resolve()).as_posix()
    except ValueError:
        docs_label = str(docs_dir)

    lines = [
        f"# {docs_label} 인덱스 (자동 생성 — `scripts/docs-index.py`)",
        "",
        f"> {len(rows)}개 페이즈 문서. 과거 작업은 이 표를 스캔 → 문서 열기 → `git show <commit>`.",
        "> 표는 수정하지 말 것 (재생성 시 덮어씀). 신규 문서에 frontmatter를 달면 정확히 반영된다.",
    ]
    if preserved:
        lines.append(
            f"> 보존 행 {len(preserved)}개 — 입력 문서가 없어 이전 INDEX.md 에서 옮겨 온 행"
            f"({PRESERVED_MARK} 표시). 없애려면 그 줄을 손으로 지운다."
        )
    lines += ["", TABLE_HEADER, TABLE_SEPARATOR, *(row["line"] for row in keyed), ""]
    return "\n".join(lines), warnings, len(rows)


def report_stale(index: Path, current: bytes, expected: bytes) -> None:
    print(
        f"docs-index: {index} 가 문서와 어긋난다 — `python3 scripts/docs-index.py` 로 재생성해 커밋하라.",
        file=sys.stderr,
    )
    if current.replace(b"\r\n", b"\n") == expected:
        print("docs-index: 줄 끝(CRLF)만 다르다.", file=sys.stderr)
        return
    diff = list(difflib.unified_diff(
        current.decode("utf-8", errors="replace").split("\n"),
        expected.decode("utf-8").split("\n"),
        fromfile="INDEX.md (지금)",
        tofile="INDEX.md (재생성)",
        lineterm="",
        n=0,
    ))
    for line in diff[:MAX_DIFF_LINES]:
        print(line, file=sys.stderr)
    if len(diff) > MAX_DIFF_LINES:
        print(f"… (+{len(diff) - MAX_DIFF_LINES}줄 더)", file=sys.stderr)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="docs-index")
    parser.add_argument(
        "--docs-dir",
        type=Path,
        default=default_docs_dir(),
        help="스캔하고 INDEX.md를 생성할 문서 디렉터리",
    )
    parser.add_argument(
        "--check",
        action="store_true",
        help="쓰지 않고, INDEX.md 가 재생성 결과와 다르면 차이를 stderr 에 찍고 exit 1",
    )
    args = parser.parse_args(argv)
    docs_dir = args.docs_dir
    if not docs_dir.is_dir():
        print(
            f"문서 디렉터리를 찾을 수 없습니다: {docs_dir}",
            file=sys.stderr,
        )
        return 1
    index = docs_dir / "INDEX.md"
    current = index.read_bytes() if index.is_file() else None
    previous = current.decode("utf-8", errors="replace") if current is not None else None
    content, warnings, row_count = render_index(docs_dir, previous)
    for warning in warnings:
        print(warning, file=sys.stderr)
    expected = content.encode("utf-8")

    if args.check:
        if current is None:
            print(
                f"docs-index: {index} 가 없다 — `python3 scripts/docs-index.py` 로 생성해 커밋하라.",
                file=sys.stderr,
            )
            return 1
        if current != expected:
            report_stale(index, current, expected)
            return 1
        print(f"INDEX.md 최신: {index}")
        return 0

    index.write_bytes(expected)
    print(f"INDEX.md 갱신: {row_count}개 문서 ({index})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
