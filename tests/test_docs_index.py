"""docs-index.py의 심링크 경로와 문서 디렉터리 오버라이드 테스트."""
import contextlib
import importlib.util
import io
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


SOURCE = Path(__file__).resolve().parents[1] / "core/scripts/docs-index.py"


def load_docs_index_module():
    """스크립트를 모듈로 적재한다 (sort_rows 를 직접 호출해 정렬 계약을 잰다)."""
    spec = importlib.util.spec_from_file_location("docs_index_under_test", SOURCE)
    module = importlib.util.module_from_spec(spec)
    previous = sys.dont_write_bytecode
    sys.dont_write_bytecode = True  # core/scripts/ 는 프로젝트에 트리째 찍힌다 — __pycache__ 를 남기지 않는다
    try:
        spec.loader.exec_module(module)
    finally:
        sys.dont_write_bytecode = previous
    return module


class TestDocsIndex(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        core_scripts = self.root / "core/scripts"
        core_scripts.mkdir(parents=True)
        # 킷 배치의 결정적 마커. 이게 없으면 구현이 'scripts/ 가 있으면 킷'이라는
        # 약한 추론에 기대게 된다 (Phase 12 리뷰 🔴 — 비킷 프로젝트 오판).
        (self.root / "core" / "install-manifest.tsv").write_text(
            "any\tfile\tcore/scripts/docs-index.py\t.local/bin/docs-index.py\n",
            encoding="utf-8")
        shutil.copy2(SOURCE, core_scripts / "docs-index.py")
        scripts = self.root / "scripts"
        scripts.mkdir()
        os.symlink("../core/scripts/docs-index.py", scripts / "docs-index.py")

    def write_phase_document(self, docs_dir):
        docs_dir.mkdir(parents=True)
        (docs_dir / "PHASE1_dummy.md").write_text(
            "---\nphase: 1\ndate: 2026-08-11\nkind: task\n"
            "summary: 더미 페이즈 문서\n---\n# 더미 페이즈 문서\n",
            encoding="utf-8",
        )

    def run_index(self, *args):
        return subprocess.run(
            [sys.executable, str(self.root / "scripts/docs-index.py"), *args],
            capture_output=True,
            text=True,
            timeout=10,
        )

    def test_symlink_execution_writes_index_in_repository_docs(self):
        docs_dir = self.root / "DOCs"
        self.write_phase_document(docs_dir)

        result = self.run_index()

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue((docs_dir / "INDEX.md").is_file())

    def test_docs_dir_override_writes_index_in_specified_directory(self):
        docs_dir = self.root / "다른-문서"
        self.write_phase_document(docs_dir)

        result = self.run_index("--docs-dir", str(docs_dir))

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue((docs_dir / "INDEX.md").is_file())

    # Phase 8 RED (오케스트레이터 작성·동결 — 위임 수정 금지)
    def test_docs_dir_prefers_docs_phases(self):
        docs_dir = self.root / "docs" / "phases"
        self.write_phase_document(docs_dir)

        result = self.run_index()

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue((docs_dir / "INDEX.md").is_file())
        first_line = (docs_dir / "INDEX.md").read_text(encoding="utf-8").splitlines()[0]
        self.assertIn("docs/phases", first_line)

    def test_docs_dir_prefers_docs_phases_over_DOCs(self):
        new_dir = self.root / "docs" / "phases"
        self.write_phase_document(new_dir)
        legacy_dir = self.root / "DOCs"
        self.write_phase_document(legacy_dir)

        result = self.run_index()

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue((new_dir / "INDEX.md").is_file())
        self.assertFalse((legacy_dir / "INDEX.md").exists())

    def test_empty_docs_phases_falls_back_to_DOCs(self):
        # 전환기 상태: docs/phases는 존재하지만 비어있고 실문서는 DOCs에 있다
        (self.root / "docs" / "phases").mkdir(parents=True)
        legacy_dir = self.root / "DOCs"
        self.write_phase_document(legacy_dir)

        result = self.run_index()

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue((legacy_dir / "INDEX.md").is_file())
        self.assertFalse((self.root / "docs" / "phases" / "INDEX.md").exists())

    def test_scaffolding_only_docs_phases_falls_back_to_DOCs(self):
        # docs/phases에 스캔 제외 대상(TEMPLATES·specs)만 있으면 실문서 없는 것으로 판정
        scaffold = self.root / "docs" / "phases"
        (scaffold / "TEMPLATES").mkdir(parents=True)
        (scaffold / "TEMPLATES" / "CURRENT_TASK_template.md").write_text("stub")
        (scaffold / "specs").mkdir()
        (scaffold / "specs" / "design.md").write_text("stub")
        legacy_dir = self.root / "DOCs"
        self.write_phase_document(legacy_dir)

        result = self.run_index()

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue((legacy_dir / "INDEX.md").is_file())
        self.assertFalse((scaffold / "INDEX.md").exists())

    def test_reviews_only_docs_phases_preferred_over_DOCs(self):
        # reviews/ 하위 실문서만으로도 docs/phases가 선택된다 (phase-tools와 동일 판정 계약)
        reviews = self.root / "docs" / "phases" / "reviews"
        reviews.mkdir(parents=True)
        (reviews / "PHASE12_REVIEW.md").write_text(
            "---\nphase: 12\nkind: review\nstatus: done\nsummary: 리뷰\n---\n",
            encoding="utf-8",
        )
        legacy_dir = self.root / "DOCs"
        self.write_phase_document(legacy_dir)

        result = self.run_index()

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue((self.root / "docs" / "phases" / "INDEX.md").is_file())
        self.assertFalse((legacy_dir / "INDEX.md").exists())

    def test_missing_docs_dir_fails_clearly(self):
        result = self.run_index()

        self.assertNotEqual(result.returncode, 0)
        self.assertTrue(result.stderr.strip(), "빈 stderr — 침묵 실패 금지")

    # Phase 14 RED (오케스트레이터 작성·동결 — 위임 수정 금지)
    # KF-1: 부트스트랩 산출물 DESIGN_*·PLAN_* 이 인덱스 스캔에서 통누락되던 실측 결함.
    def index_row_for(self, docs_dir, needle):
        text = (docs_dir / "INDEX.md").read_text(encoding="utf-8")
        rows = [line for line in text.splitlines() if needle in line]
        self.assertEqual(len(rows), 1, f"{needle} 행이 정확히 1개여야 한다:\n{text}")
        return rows[0]

    def test_design_doc_indexed_with_inferred_kind(self):
        # KF-1 실측 시나리오 그대로: frontmatter 없는 DESIGN_ 문서 단독
        docs_dir = self.root / "docs" / "phases"
        docs_dir.mkdir(parents=True)
        (docs_dir / "DESIGN_repo-bootstrap-20260901.md").write_text(
            "# 저장소 부트스트랩 설계\n", encoding="utf-8"
        )

        result = self.run_index()

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("1개 문서", result.stdout, "0개 문서면 KF-1 재발")
        row = self.index_row_for(docs_dir, "DESIGN_repo-bootstrap-20260901.md")
        self.assertIn("| design |", row)

    def test_plan_doc_indexed_with_inferred_kind(self):
        docs_dir = self.root / "docs" / "phases"
        docs_dir.mkdir(parents=True)
        (docs_dir / "PLAN_roadmap.md").write_text("# 로드맵\n", encoding="utf-8")

        result = self.run_index()

        self.assertEqual(result.returncode, 0, result.stderr)
        row = self.index_row_for(docs_dir, "PLAN_roadmap.md")
        self.assertIn("| plan |", row)

    def test_frontmatter_kind_overrides_filename_inference(self):
        docs_dir = self.root / "docs" / "phases"
        docs_dir.mkdir(parents=True)
        (docs_dir / "DESIGN_x.md").write_text(
            "---\nkind: plan\ndate: 2026-09-01\nsummary: frontmatter 우선\n---\n",
            encoding="utf-8",
        )

        result = self.run_index()

        self.assertEqual(result.returncode, 0, result.stderr)
        row = self.index_row_for(docs_dir, "DESIGN_x.md")
        self.assertIn("| plan |", row)
        self.assertNotIn("| design |", row)

    # Phase 14 Task 1b RED (리뷰 🟠 대응: DESIGN/PLAN은 흔한 어간 — 구분자 없는 접두 검사는 오분류)
    def test_prefix_collision_not_indexed(self):
        docs_dir = self.root / "docs" / "phases"
        self.write_phase_document(docs_dir)
        (docs_dir / "PLANK_unrelated-initiative.md").write_text("# 무관\n", encoding="utf-8")
        (docs_dir / "DESIGNATED_owner-list.md").write_text("# 무관\n", encoding="utf-8")

        result = self.run_index()

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("1개 문서", result.stdout, "충돌 파일명이 조용히 인덱싱되면 오분류")
        text = (docs_dir / "INDEX.md").read_text(encoding="utf-8")
        self.assertNotIn("PLANK_unrelated-initiative.md", text)
        self.assertNotIn("DESIGNATED_owner-list.md", text)

    def test_bare_and_delimited_design_plan_still_indexed(self):
        # 핀 고정: 구분자 강제가 정상 명명(bare·하이픈)까지 조이지 않아야 한다
        docs_dir = self.root / "docs" / "phases"
        docs_dir.mkdir(parents=True)
        (docs_dir / "DESIGN.md").write_text("# 설계\n", encoding="utf-8")
        (docs_dir / "PLAN-roadmap.md").write_text("# 로드맵\n", encoding="utf-8")

        result = self.run_index()

        self.assertEqual(result.returncode, 0, result.stderr)
        row = self.index_row_for(docs_dir, "DESIGN.md")
        self.assertIn("| design |", row)
        row = self.index_row_for(docs_dir, "PLAN-roadmap.md")
        self.assertIn("| plan |", row)

    def test_convention_docstring_matches_indexer(self):
        # KF-2: 규약 주석 ↔ 부트스트랩 실사용 종류 정합 셀프체크 (동결 형태)
        lines = SOURCE.read_text(encoding="utf-8").splitlines()
        kind_line = next(l for l in lines if l.strip().startswith("kind:"))
        for value in ("task", "review", "investigation", "design", "plan"):
            self.assertIn(value, kind_line)
        status_line = next(l for l in lines if l.strip().startswith("status:"))
        for value in ("done", "in-progress", "superseded", "decided", "draft"):
            self.assertIn(value, status_line)

    # Phase 12 RED (오케스트레이터 작성·동결 — 위임 수정 금지)
    def test_real_path_execution_finds_repository_docs(self):
        """`core/scripts/docs-index.py` 실경로로 불러도 저장소 문서를 찾아야 한다.

        `scripts/` 심링크 진입점만 상정한 '한 단계 위' 루트 계산은 실경로에서
        `core/` 를 루트로 착각한다 — 실측 출력:
        `문서 디렉터리를 찾을 수 없습니다: <root>/core/docs/phases`.
        """
        docs_dir = self.root / "docs" / "phases"
        self.write_phase_document(docs_dir)

        result = subprocess.run(
            [sys.executable, str(self.root / "core/scripts/docs-index.py")],
            capture_output=True, text=True, timeout=10,
        )

        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(
            (docs_dir / "INDEX.md").is_file(),
            "실경로 호출이 문서 디렉터리를 찾지 못했다:\n"
            f"{result.stdout}{result.stderr}",
        )

    def test_stamped_project_layout_still_finds_docs(self):
        """설치된 프로젝트 배치(`<proj>/scripts/` 실파일, `core/` 없음)를 깨지 말 것.

        `lib/stamp.sh:30` 이 `core/scripts/*` 를 `<proj>/scripts/*` **실파일**로
        복사하므로 그 배치의 루트는 스크립트 기준 **한 단계** 위다. 실경로 문제를
        '두 단계 위'로 일괄 고정하면 설치된 모든 프로젝트가 깨진다 — 회귀 가드.
        """
        with tempfile.TemporaryDirectory() as stamped:
            project = Path(stamped)
            scripts = project / "scripts"
            scripts.mkdir()
            shutil.copy2(SOURCE, scripts / "docs-index.py")
            docs_dir = project / "docs" / "phases"
            self.write_phase_document(docs_dir)

            result = subprocess.run(
                [sys.executable, str(scripts / "docs-index.py")],
                capture_output=True, text=True, timeout=10,
            )

            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertTrue(
                (docs_dir / "INDEX.md").is_file(),
                "설치된 프로젝트 배치에서 문서를 찾지 못했다:\n"
                f"{result.stdout}{result.stderr}",
            )

    # Phase 12 라운드 2 RED (오케스트레이터 작성·동결 — 위임 수정 금지)
    def test_sibling_scripts_dir_alone_is_not_a_kit_marker(self):
        """`scripts/` 가 있다는 이유만으로 부모를 킷 루트로 승격하면 안 된다.

        비킷 프로젝트가 우연히 `core/scripts/` 와 최상위 `scripts/` 를 함께 가지는 것은
        흔한 구조다. 킷 마커(`core/install-manifest.tsv`)가 없으면 승격하지 말아야 한다.
        승격해 버리면 실제 문서가 있는 `core/docs/phases` 를 통째로 건너뛴다.
        """
        with tempfile.TemporaryDirectory() as tmp:
            proj = Path(tmp) / "myproj"
            (proj / "core" / "scripts").mkdir(parents=True)
            (proj / "scripts").mkdir()          # 킷과 무관한 동명 디렉터리
            (proj / "scripts" / "build.sh").write_text("#!/bin/sh\n", encoding="utf-8")
            shutil.copy2(SOURCE, proj / "core" / "scripts" / "docs-index.py")
            docs_dir = proj / "core" / "docs" / "phases"
            self.write_phase_document(docs_dir)

            result = subprocess.run(
                [sys.executable, str(proj / "core" / "scripts" / "docs-index.py")],
                capture_output=True, text=True, timeout=10,
            )

            self.assertEqual(result.returncode, 0, f"{result.stdout}{result.stderr}")
            self.assertTrue(
                (docs_dir / "INDEX.md").is_file(),
                "매니페스트가 없는데도 조부모로 승격해 실제 문서를 건너뛰었다:\n"
                f"{result.stdout}{result.stderr}",
            )


class TestSortRows(unittest.TestCase):
    """Phase 19: sort_rows 는 전순서다 — phase·date 동률을 doc 오름차순으로 깬다.

    (phase, date) 만으로 정렬하면 동률 행의 순서가 rglob 의 파일시스템 순서에 좌우돼
    호스트와 CI 러너의 INDEX.md 가 달라진다 (프로젝트 저장소 2026-09-04 실측).
    """

    def setUp(self):
        self.sort_rows = load_docs_index_module().sort_rows

    @staticmethod
    def row(phase, date, doc):
        return {"phase": phase, "date": date, "doc": doc}

    def test_tie_on_phase_and_date_is_broken_by_doc_ascending(self):
        rows = [self.row("0", "2026-09-04", "PHASE0_b.md"),
                self.row("0", "2026-09-04", "PHASE0_a.md")]
        self.assertEqual([r["doc"] for r in self.sort_rows(rows)],
                         ["PHASE0_a.md", "PHASE0_b.md"])
        # 입력 순서를 뒤집어도 결과는 같다 — 파일시스템 순서에 독립이다.
        self.assertEqual([r["doc"] for r in self.sort_rows(list(reversed(rows)))],
                         ["PHASE0_a.md", "PHASE0_b.md"])

    def test_phase_then_date_descend_before_doc_breaks_ties(self):
        rows = [self.row("1", "2026-09-01", "z.md"),
                self.row("2", "2026-08-01", "y.md"),
                self.row("2", "2026-09-01", "x.md"),
                self.row("2", "2026-09-01", "w.md")]
        self.assertEqual([r["doc"] for r in self.sort_rows(rows)],
                         ["w.md", "x.md", "y.md", "z.md"])

    def test_non_numeric_phase_sorts_last_and_input_is_not_mutated(self):
        rows = [self.row("-", "2026-09-30", "design.md"),
                self.row("3", "2026-01-01", "PHASE3.md")]
        snapshot = [dict(r) for r in rows]
        self.assertEqual([r["doc"] for r in self.sort_rows(rows)],
                         ["PHASE3.md", "design.md"])
        self.assertEqual(rows, snapshot)

    def test_generated_index_orders_ties_by_doc_regardless_of_creation_order(self):
        with tempfile.TemporaryDirectory() as tmp:
            docs = Path(tmp) / "docs" / "phases"
            docs.mkdir(parents=True)
            for name in ("PHASE0_zeta.md", "PHASE0_alpha.md"):  # 만드는 순서는 역순
                (docs / name).write_text(
                    "---\nphase: 0\ndate: 2026-09-04\nkind: task\nsummary: s\n---\n# s\n",
                    encoding="utf-8")
            result = subprocess.run(
                [sys.executable, str(SOURCE), "--docs-dir", str(docs)],
                capture_output=True, text=True, timeout=10)
            self.assertEqual(result.returncode, 0, result.stderr)
            index = (docs / "INDEX.md").read_text(encoding="utf-8")
            self.assertLess(index.index("PHASE0_alpha.md"), index.index("PHASE0_zeta.md"))


# Phase 21 task1 — host sync (F-261): preserved rows, `--check`, escaped pipes, no mtime date fallback.
# Adapted from the host docs_index_test.py. Kit-only contract kept: ties on (phase, date) are broken by
# doc path **ascending** (TestSortRows above) — the host copy orders them descending.
OLD_MTIME_NS = 1_000_000_000 * 1_000_000_000
SEPARATOR_ROW = "|---|---|---|---|---|---|---|---|"


def write_doc(docs_dir, name, phase, summary, date="2026-01-02"):
    (docs_dir / name).write_text(
        "---\n"
        f"phase: {phase}\n"
        f"date: {date}\n"
        "kind: task\n"
        "domain: scripts\n"
        "status: done\n"
        "commits: abc1234\n"
        f"summary: {summary}\n"
        "---\n\n# title\n",
        encoding="utf-8",
    )


def insert_table_row(index, row):
    lines = index.read_text(encoding="utf-8").split("\n")
    lines.insert(lines.index(SEPARATOR_ROW) + 1, row)
    index.write_text("\n".join(lines), encoding="utf-8")


class TestDocsIndexPreserveAndCheck(unittest.TestCase):
    def setUp(self):
        self.docs_index = load_docs_index_module()
        self.tempdir = tempfile.TemporaryDirectory()
        self.addCleanup(self.tempdir.cleanup)
        self.docs_dir = Path(self.tempdir.name) / "phases"
        self.docs_dir.mkdir()
        self.index = self.docs_dir / "INDEX.md"

    def run_main(self, *extra):
        stdout, stderr = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(stdout), contextlib.redirect_stderr(stderr):
            status = self.docs_index.main(["--docs-dir", str(self.docs_dir), *extra])
        return status, stdout.getvalue(), stderr.getvalue()

    def generate(self):
        status, _, stderr = self.run_main()
        self.assertEqual(status, 0, stderr)
        return stderr

    def table_rows(self):
        return [
            line for line in self.index.read_text(encoding="utf-8").split("\n")
            if line.startswith("| ") and not line.startswith("| Phase |")
        ]

    def test_row_without_input_document_is_preserved_marked_and_reported(self):
        write_doc(self.docs_dir, "PHASE1_a.md", "1", "first")
        self.generate()
        insert_table_row(self.index, "| 999 | 2026-01-01 | measurement | x | done | 옛 기록 | (지시서 없음) | - |")

        stderr = self.generate()

        self.assertIn(
            "| 999 (보존) | 2026-01-01 | measurement | x | done | 옛 기록 | (지시서 없음) | - |",
            self.table_rows(),
        )
        self.assertIn("Phase 999", stderr)

    def test_preserved_row_is_idempotent_across_regenerations(self):
        write_doc(self.docs_dir, "PHASE1_a.md", "1", "first")
        self.generate()
        insert_table_row(self.index, "| 999 | 2026-01-01 | measurement | x | done | 옛 | - | - |")
        self.generate()
        first = self.index.read_bytes()

        self.generate()

        self.assertEqual(self.index.read_bytes(), first)
        self.assertEqual(
            [row for row in self.table_rows() if "(보존)" in row],
            ["| 999 (보존) | 2026-01-01 | measurement | x | done | 옛 | - | - |"],
        )

    def test_preserved_row_keeps_escaped_pipes_verbatim(self):
        write_doc(self.docs_dir, "PHASE1_a.md", "1", "first")
        self.generate()
        insert_table_row(self.index, r"| 999 | 2026-01-01 | task | x | done | a \| b | - | - |")

        self.generate()

        self.assertIn(r"| 999 (보존) | 2026-01-01 | task | x | done | a \| b | - | - |", self.table_rows())

    def test_preserved_rows_are_sorted_with_generated_rows(self):
        write_doc(self.docs_dir, "PHASE1_a.md", "1", "first")
        write_doc(self.docs_dir, "PHASE3_c.md", "3", "third")
        self.generate()
        insert_table_row(self.index, "| 2 | 2026-01-01 | task | x | done | 둘 | - | - |")

        self.generate()

        self.assertEqual([row.split(" | ")[0] for row in self.table_rows()], ["| 3", "| 2 (보존)", "| 1"])

    def test_new_row_replaces_old_row_with_same_phase_without_warning(self):
        write_doc(self.docs_dir, "PHASE1_a.md", "1", "first")
        self.generate()
        insert_table_row(self.index, "| 1 | 2020-01-01 | task | x | done | 낡은 요약 | - | - |")

        stderr = self.generate()

        rows = self.table_rows()
        self.assertEqual(len(rows), 1)
        self.assertIn("| first |", rows[0])
        self.assertNotIn("낡은 요약", self.index.read_text(encoding="utf-8"))
        self.assertNotIn("보존", stderr)

    def test_deleted_doc_row_is_preserved_even_when_its_phase_is_shared(self):
        write_doc(self.docs_dir, "DESIGN_a.md", "0", "design a")
        write_doc(self.docs_dir, "DESIGN_b.md", "0", "design b")
        self.generate()
        (self.docs_dir / "DESIGN_a.md").unlink()

        stderr = self.generate()

        self.assertIn(
            "| 0 (보존) | 2026-01-02 | task | scripts | done | design a | [DESIGN_a.md](DESIGN_a.md) | abc1234 |",
            self.table_rows(),
        )
        self.assertIn("DESIGN_a.md", stderr)

    def test_unlinked_phase0_row_is_not_replaced_by_the_no_phase_sentinel(self):
        write_doc(self.docs_dir, "DESIGN_a.md", "0", "design a")
        self.generate()
        insert_table_row(self.index, "| 0 | 2026-01-01 | note | x | done | 손 기록 | - | - |")

        self.generate()

        self.assertIn("| 0 (보존) | 2026-01-01 | note | x | done | 손 기록 | - | - |", self.table_rows())

    def test_indented_old_row_is_preserved_not_dropped_as_prose(self):
        write_doc(self.docs_dir, "PHASE1_a.md", "1", "first")
        self.generate()
        insert_table_row(self.index, "  | 999 | 2026-01-01 | task | x | done | 들여쓴 행 | - | - |")

        self.generate()

        self.assertIn("| 999 (보존) | 2026-01-01 | task | x | done | 들여쓴 행 | - | - |", self.table_rows())

    def test_linked_row_is_replaced_by_the_same_document(self):
        write_doc(self.docs_dir, "DESIGN_a.md", "0", "old summary")
        self.generate()
        write_doc(self.docs_dir, "DESIGN_a.md", "0", "new summary")

        stderr = self.generate()

        self.assertEqual(len(self.table_rows()), 1)
        self.assertIn("| new summary |", self.table_rows()[0])
        self.assertNotIn("보존", stderr)

    def test_hand_written_header_line_is_reported_when_dropped(self):
        write_doc(self.docs_dir, "PHASE1_a.md", "1", "first")
        self.generate()
        text = self.index.read_text(encoding="utf-8")
        self.index.write_text(text.replace("\n| Phase |", "\n> 손으로 쓴 경고 줄\n\n| Phase |", 1), encoding="utf-8")

        stderr = self.generate()

        self.assertIn("손으로 쓴 경고 줄", stderr)
        self.assertNotIn("손으로 쓴 경고 줄", self.index.read_text(encoding="utf-8"))

    def test_same_phase_and_date_rows_are_ordered_by_document_path_ascending(self):
        # Kit contract (Phase 19): ascending — the host copy's test expects c, b, a.
        write_doc(self.docs_dir, "PHASE0_b.md", "0", "b")
        write_doc(self.docs_dir, "PHASE0_a.md", "0", "a")
        write_doc(self.docs_dir, "PHASE0_c.md", "0", "c")

        self.generate()

        self.assertEqual([row.split(" | ")[5] for row in self.table_rows()], ["a", "b", "c"])

    def test_preserved_row_ties_are_ordered_ascending_with_generated_rows(self):
        write_doc(self.docs_dir, "DESIGN_a.md", "0", "design a")
        write_doc(self.docs_dir, "DESIGN_c.md", "0", "design c")
        write_doc(self.docs_dir, "DESIGN_b.md", "0", "design b")
        self.generate()
        (self.docs_dir / "DESIGN_b.md").unlink()

        self.generate()

        self.assertEqual(
            [row.split(" | ")[5] for row in self.table_rows()], ["design a", "design b", "design c"]
        )
        self.assertIn("(보존)", self.table_rows()[1])

    def test_pipe_in_summary_is_escaped_in_the_generated_cell(self):
        write_doc(self.docs_dir, "PHASE1_a.md", "1", "{question}|null 로 투영")

        self.generate()

        self.assertIn(r"| {question}\|null 로 투영 |", self.table_rows()[0])

    def test_missing_date_is_a_dash_not_the_file_mtime(self):
        (self.docs_dir / "PHASE4_nodate.md").write_text(
            "---\nphase: 4\nkind: task\nsummary: s\n---\n# s\n", encoding="utf-8")

        self.generate()

        self.assertEqual(self.table_rows()[0].split(" | ")[1], "-")

    def test_check_passes_on_up_to_date_index_without_writing(self):
        write_doc(self.docs_dir, "PHASE1_a.md", "1", "first")
        self.generate()
        os.utime(self.index, ns=(OLD_MTIME_NS, OLD_MTIME_NS))
        before = self.index.read_bytes()

        status, _, stderr = self.run_main("--check")

        self.assertEqual(status, 0, stderr)
        self.assertEqual(self.index.read_bytes(), before)
        self.assertEqual(self.index.stat().st_mtime_ns, OLD_MTIME_NS)

    def test_check_fails_on_one_changed_row_without_writing(self):
        write_doc(self.docs_dir, "PHASE1_a.md", "1", "first")
        write_doc(self.docs_dir, "PHASE2_b.md", "2", "second")
        self.generate()
        write_doc(self.docs_dir, "PHASE2_b.md", "2", "second, revised")
        os.utime(self.index, ns=(OLD_MTIME_NS, OLD_MTIME_NS))
        before = self.index.read_bytes()

        status, _, stderr = self.run_main("--check")

        self.assertEqual(status, 1)
        self.assertIn("second, revised", stderr)
        self.assertIn("python3 scripts/docs-index.py", stderr)
        self.assertEqual(self.index.read_bytes(), before)
        self.assertEqual(self.index.stat().st_mtime_ns, OLD_MTIME_NS)

    def test_check_fails_on_trailing_newline_difference(self):
        write_doc(self.docs_dir, "PHASE1_a.md", "1", "first")
        self.generate()
        self.index.write_bytes(self.index.read_bytes().rstrip(b"\n"))

        status, _, stderr = self.run_main("--check")

        self.assertEqual(status, 1, stderr)

    def test_check_fails_on_crlf_line_endings(self):
        write_doc(self.docs_dir, "PHASE1_a.md", "1", "first")
        self.generate()
        self.index.write_bytes(self.index.read_bytes().replace(b"\n", b"\r\n"))

        status, _, stderr = self.run_main("--check")

        self.assertEqual(status, 1, stderr)

    def test_check_fails_without_creating_a_missing_index(self):
        write_doc(self.docs_dir, "PHASE1_a.md", "1", "first")

        status, _, stderr = self.run_main("--check")

        self.assertEqual(status, 1)
        self.assertIn("INDEX.md", stderr)
        self.assertFalse(self.index.exists())
