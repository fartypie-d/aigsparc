"""`phase-tools.py handoff` — preamble + TOC (+ last section with --resume), never the whole HANDOFF.

Phase 21 task1: 호스트 판(phase_tools_handoff_test.py)을 옮기고 CLI 경로 한 건을 더했다.
"""
import importlib.util
import sys
import unittest
from pathlib import Path

from test_phase_tools import Base, run_tool

SOURCE = Path(__file__).resolve().parents[1] / "core/scripts/phase-tools.py"


def load_phase_tools():
    spec = importlib.util.spec_from_file_location("phase_tools_handoff_under_test", SOURCE)
    module = importlib.util.module_from_spec(spec)
    previous = sys.dont_write_bytecode
    sys.dont_write_bytecode = True  # core/scripts/ 는 트리째 찍힌다 — __pycache__ 를 남기지 않는다
    try:
        spec.loader.exec_module(module)
    finally:
        sys.dont_write_bytecode = previous
    return module


DOC = (
    "# HANDOFF — Phase 9\n\nstatus line\n\n## task 1\n\n### Design\nold stuff " + ("x" * 3000)
    + "\n\n## task 2\n\n### Changes\nlatest " + ("y" * 5000) + "\n"
)


class HandoffResumeTextTest(unittest.TestCase):
    def setUp(self):
        self.pt = load_phase_tools()

    def test_toc_only_without_resume(self):
        out = self.pt.handoff_resume_text(DOC, 20000, resume=False)
        self.assertIn("# HANDOFF — Phase 9", out)
        self.assertIn("status line", out)
        self.assertIn("- L5–", out)
        self.assertIn("task 1 (", out)
        self.assertIn("task 2 (", out)
        self.assertNotIn("old stuff", out)
        self.assertNotIn("latest", out)

    def test_resume_appends_last_section_only(self):
        out = self.pt.handoff_resume_text(DOC, 20000, resume=True)
        self.assertIn("## 마지막 절", out)
        self.assertIn("latest " + "y" * 20, out)
        self.assertNotIn("old stuff", out)

    def test_cap_keeps_tail_of_last_section(self):
        out = self.pt.handoff_resume_text(DOC, 2500, resume=True)
        self.assertIn("생략", out)
        self.assertTrue(out.rstrip().endswith("y" * 50))
        self.assertLess(len(out), 4000)

    def test_heading_inside_code_fence_is_not_a_section(self):
        doc = "# H\n\n## task 1\nreal\n```\n## not a section\n```\n"
        out = self.pt.handoff_resume_text(doc, 20000, resume=True)
        self.assertIn("- L3–7 task 1", out)
        self.assertNotIn("not a section (", out)

    def test_line_numbers_match_sed_newline_counting(self):
        # Review of 5d9dce8: str.splitlines() also splits on \f \v \x85   — the TOC tells readers to use
        # `sed -n 'a,bp'`, which counts only \n, so every range after such a character would be off.
        doc = "# H\n\nsee\x0cform and sep\n## task 1\nreal\n"
        out = self.pt.handoff_resume_text(doc, 20000, resume=True)
        self.assertIn("- L4–5 task 1", out)
        self.assertIn("## 마지막 절 (L4–5)", out)

    def test_no_sections(self):
        out = self.pt.handoff_resume_text("# only a head\nline\n", 20000, resume=True)
        self.assertIn("only a head", out)
        self.assertIn("## 목차", out)
        self.assertNotIn("마지막 절", out)


class HandoffCliTest(Base):
    def setUp(self):
        super().setUp()
        self.init_registry()
        tasks = self.root / "DOCs" / "PHASE9_demo.tasks"
        tasks.mkdir()
        (tasks / "HANDOFF.md").write_text(DOC, encoding="utf-8")

    def test_handoff_resume_prints_toc_and_last_section(self):
        r = run_tool(["handoff", "9", "--resume"], self.root, self.env)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("HANDOFF.md (", r.stdout.splitlines()[0])
        self.assertIn("## 목차", r.stdout)
        self.assertIn("latest " + "y" * 20, r.stdout)
        self.assertNotIn("old stuff", r.stdout)

    def test_handoff_without_resume_omits_last_section(self):
        r = run_tool(["handoff", "9"], self.root, self.env)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertNotIn("마지막 절", r.stdout)

    def test_handoff_missing_phase_exits_2(self):
        r = run_tool(["handoff", "8"], self.root, self.env)
        self.assertEqual(r.returncode, 2, r.stdout + r.stderr)
        self.assertIn("PHASE8_*.tasks", r.stderr)  # not argparse's own exit 2
        self.assertEqual(r.stdout, "")


if __name__ == "__main__":
    unittest.main()
