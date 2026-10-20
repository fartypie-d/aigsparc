"""`phase-tools.py event` — 워크트리에서 돌려도 메인 체크아웃 .orchestrate/events.jsonl 에 ts 를 도구가 찍어 append 한다.

Phase 21 task1: 호스트 판(phase_tools_event_test.py)을 키트 테스트 배치로 옮겼다 — 임시 저장소에
스크립트 사본을 찍어 부르고(Phase 19 의 스크립트 위치 앵커), ORCH_STATE_DIR 도 임시로 격리한다.
"""
import json
import os
import shutil
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime
from pathlib import Path

KIT_SCRIPTS = Path(__file__).resolve().parents[1] / "core/scripts"
STAMPED_SCRIPTS = ("phase-tools.py", "supervisor-state.sh")


def git(cwd, *args):
    return subprocess.run(
        ["git", "-C", str(cwd), *args], check=True, capture_output=True, text=True, timeout=60
    ).stdout


class PhaseToolsEventTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        root = Path(self.tmp.name)
        self.main = root / "main"
        (self.main / "scripts").mkdir(parents=True)
        for name in STAMPED_SCRIPTS:
            shutil.copy2(KIT_SCRIPTS / name, self.main / "scripts" / name)
        git(self.main, "init", "-q")
        git(self.main, "add", ".")
        git(self.main, "-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "init")
        self.wt = root / "wt"
        git(self.main, "worktree", "add", "-q", str(self.wt), "-b", "feature/x")
        self.env = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}
        self.env["ORCH_STATE_DIR"] = str(root / "state")
        self.events = self.main / ".orchestrate/events.jsonl"

    def run_event(self, cwd, *args):
        return subprocess.run(
            [sys.executable, str(cwd / "scripts" / "phase-tools.py"), "event", *args],
            cwd=cwd, env=self.env, capture_output=True, text=True, timeout=60,
        )

    def assert_rejected(self, r, label=None):
        """Non-zero **from the event command itself** — argparse's unknown-subcommand exit 2 does not count."""
        self.assertNotEqual(r.returncode, 0, label)
        self.assertNotIn("invalid choice", r.stderr, label)

    def test_appends_to_main_checkout_with_tool_timestamp(self):
        before = datetime.now().astimezone()
        r = self.run_event(
            self.wt, "delegation_done", "--phase", "121", "--part", "121-1", "--task", "1",
            "-f", "agent=console-ui", "-f", "files=14", "--json", '{"tests":2539}',
        )
        self.assertEqual(r.returncode, 0, r.stderr)
        rows = [json.loads(line) for line in self.events.read_text().splitlines()]
        self.assertEqual(len(rows), 1)
        row = rows[0]
        self.assertEqual(
            (row["event"], row["phase"], row["part"], row["task"], row["agent"], row["files"], row["tests"]),
            ("delegation_done", 121, "121-1", 1, "console-ui", 14, 2539),
        )
        ts = datetime.fromisoformat(row["ts"])
        self.assertIsNotNone(ts.tzinfo)
        self.assertLess(abs((ts - before).total_seconds()), 30)
        self.assertEqual(json.loads(r.stdout.strip()), row)
        self.assertFalse((self.wt / ".orchestrate/events.jsonl").exists())

    def test_second_event_appends_not_overwrites(self):
        self.assertEqual(self.run_event(self.wt, "part_start").returncode, 0)
        self.assertEqual(self.run_event(self.main, "part_done").returncode, 0)
        rows = [json.loads(line) for line in self.events.read_text().splitlines()]
        self.assertEqual([row["event"] for row in rows], ["part_start", "part_done"])

    def test_rejects_hand_written_ts_and_bad_names(self):
        self.assert_rejected(self.run_event(self.wt, "part_start", "-f", "ts=2026-01-01T00:00:00+09:00"))
        self.assert_rejected(self.run_event(self.wt, "Part Start"))
        self.assert_rejected(self.run_event(self.wt, "part_start", "--json", "[1]"))
        self.assertFalse(self.events.exists())

    def test_field_precedence_json_only_and_reserved_keys(self):
        r = self.run_event(
            self.wt, "review_verdict", "--json", '{"verdict":"pass","n":1}',
            "-f", "n=2", "-f", 'meta={"a":1}', "-f", "note=abc",
        )
        self.assertEqual(r.returncode, 0, r.stderr)
        row = json.loads(r.stdout)
        self.assertEqual((row["verdict"], row["n"], row["meta"], row["note"]), ("pass", 2, {"a": 1}, "abc"))
        for bad in (["-f", "event=zzz"], ["-f", "phase=abc"], ["--json", '{"part":"9-9"}'], ["-f", "x=NaN"]):
            self.assert_rejected(self.run_event(self.wt, "part_start", *bad), bad)
        self.assertEqual(len(self.events.read_text().splitlines()), 1)

    def test_outside_git_exits_nonzero_and_writes_nothing(self):
        out = Path(self.tmp.name) / "outside"
        out.mkdir()
        r = subprocess.run(
            [sys.executable, str(self.main / "scripts" / "phase-tools.py"), "event", "part_start"],
            cwd=out, env=self.env, capture_output=True, text=True, timeout=60,
        )
        self.assert_rejected(r)
        self.assertFalse(self.events.exists())


if __name__ == "__main__":
    unittest.main()
