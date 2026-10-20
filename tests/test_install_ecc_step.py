"""install.sh 3/7 ECC 단계의 --no-hooks · dry-run settings.json 게이트 계약을 검증한다 (Phase 22)."""
import unittest
from pathlib import Path

from _install_helpers import KIT, run_install, temporary_directory


# 가짜 ECC 설치기: 호출마다 "<cwd>|<argv>" 한 줄을 남기고, ECC_FAKE_MODE 에 따라
# --dry-run 호출의 출력·종료코드를 바꾼다.
FAKE_ECC_INSTALL = """#!/bin/bash
printf '%s|%s\\n' "$(pwd -P)" "$*" >> "$ECC_FAKE_LOG"
dry=0
for a in "$@"; do
  [ "$a" = --dry-run ] && dry=1
done
if [ "$dry" = 1 ]; then
  case "${ECC_FAKE_MODE:-clean}" in
    clean)
      echo "Install plan: copy rules -> ~/.claude/rules"
      ;;
    settings)
      echo "Install plan: copy rules -> ~/.claude/rules"
      echo "  merge hooks -> $HOME/.claude/settings.json"
      ;;
    settings_stderr)
      echo "Install plan: copy rules -> ~/.claude/rules"
      echo "  merge hooks -> $HOME/.claude/settings.json" >&2
      ;;
    dryfail)
      echo "fatal: unknown option" >&2
      exit 3
      ;;
  esac
  exit 0
fi
echo "installed: $*"
exit 0
"""

SEAM_MARKER = "SELFTEST ECC_STEP_DONE"


class InstallEccStepTest(unittest.TestCase):
    def setUp(self):
        # 시임이 없는 install.sh 에 INSTALL_SELFTEST_ECC=1 을 주면 실제 설치 흐름 전체가
        # 임시 HOME 에서 돌아간다(네트워크·패키지 설치). 그 전에 끊는다.
        if "INSTALL_SELFTEST_ECC" not in (KIT / "install.sh").read_text():
            self.fail("seam missing: install.sh has no INSTALL_SELFTEST_ECC")

    def run_ecc_step(self, *langs, mode="clean"):
        """임시 HOME 의 가짜 ECC 체크아웃으로 3/7 단계만 실행한다."""
        with temporary_directory() as home:
            ecc_dir = Path(home) / "everything-claude-code"
            ecc_dir.mkdir()
            fake = ecc_dir / "install.sh"
            fake.write_text(FAKE_ECC_INSTALL)
            fake.chmod(0o755)
            log = Path(home) / "ecc-argv.log"
            result = run_install(
                ("--claude", *langs),
                env={
                    "HOME": home,
                    "INSTALL_SELFTEST_ECC": "1",
                    "ECC_FAKE_LOG": str(log),
                    "ECC_FAKE_MODE": mode,
                },
            )
            calls = log.read_text().splitlines() if log.exists() else []
            return result, calls, str(ecc_dir.resolve())

    def warning_lines(self, stderr):
        return [line for line in stderr.splitlines() if "⚠️ ECC" in line]

    def test_clean_plan_runs_dry_run_then_install_with_no_hooks(self):
        """깨끗한 계획이면 dry-run 뒤 실제 설치가 둘 다 --no-hooks 로 ECC 체크아웃에서 돈다."""
        result, calls, ecc_dir = self.run_ecc_step("typescript", "python")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(
            calls,
            [
                f"{ecc_dir}|--dry-run typescript python --no-hooks",
                f"{ecc_dir}|typescript python --no-hooks",
            ],
        )
        self.assertEqual(self.warning_lines(result.stderr), [])
        self.assertIn(SEAM_MARKER, result.stdout)

    def test_settings_json_in_plan_skips_real_install(self):
        """dry-run 계획이 settings.json 을 건드리면 실제 설치를 하지 않고 경고 후 계속한다."""
        result, calls, ecc_dir = self.run_ecc_step("typescript", mode="settings")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(calls, [f"{ecc_dir}|--dry-run typescript --no-hooks"])
        warnings = self.warning_lines(result.stderr)
        self.assertTrue(
            any("settings.json" in line for line in warnings),
            f"no '⚠️ ECC … settings.json' warning in stderr:\n{result.stderr}",
        )
        # 문제의 계획 줄을 그대로 보여준다
        self.assertIn("merge hooks -> ", result.stderr)
        self.assertIn(SEAM_MARKER, result.stdout)

    def test_settings_json_on_dry_run_stderr_is_also_caught(self):
        """dry-run 이 stderr 로만 settings.json 을 언급해도 실제 설치를 막는다."""
        result, calls, ecc_dir = self.run_ecc_step("typescript", mode="settings_stderr")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(calls, [f"{ecc_dir}|--dry-run typescript --no-hooks"])
        self.assertTrue(
            any("settings.json" in line for line in self.warning_lines(result.stderr)),
            result.stderr,
        )
        self.assertIn(SEAM_MARKER, result.stdout)

    def test_failing_dry_run_skips_real_install_with_warning(self):
        """dry-run 이 실패하면 실제 설치 없이 경고하고 계속한다 (조용한 성공 금지)."""
        result, calls, ecc_dir = self.run_ecc_step("typescript", mode="dryfail")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(calls, [f"{ecc_dir}|--dry-run typescript --no-hooks"])
        self.assertTrue(
            any("dry-run" in line for line in self.warning_lines(result.stderr)),
            f"no '⚠️ ECC … dry-run' warning in stderr:\n{result.stderr}",
        )
        # 원인 진단을 위해 dry-run 이 낸 출력을 버리지 않는다
        self.assertIn("fatal: unknown option", result.stderr)
        self.assertIn(SEAM_MARKER, result.stdout)

    def test_no_languages_makes_no_calls(self):
        """언어가 없으면 ECC 설치기를 부르지 않고 기존 스킵 안내를 그대로 낸다."""
        result, calls, _ = self.run_ecc_step()
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(calls, [])
        self.assertIn("언어 인자 없음 — ECC 설치 스킵", result.stderr)
        self.assertEqual(self.warning_lines(result.stderr), [])
        self.assertIn(SEAM_MARKER, result.stdout)

    def test_every_ecc_installer_call_passes_no_hooks(self):
        """시임과 실제 흐름이 갈라지지 않도록: ECC 설치기를 부르는 모든 줄에 --no-hooks 가 있다."""
        lines = [
            line.strip()
            for line in (KIT / "install.sh").read_text().splitlines()
            if "./install.sh" in line and "ECC_LANGS" in line
            and not line.lstrip().startswith("#")
        ]
        self.assertTrue(lines, "no ECC installer invocation found in install.sh")
        for line in lines:
            self.assertIn("--no-hooks", line)

    def test_real_step_goes_through_the_gated_function(self):
        """ECC 설치기 호출은 run_ecc_install 본문에만 있고, 실제 3/7 단계와 시임이 둘 다 그 함수를 부른다."""
        source = (KIT / "install.sh").read_text().splitlines()
        start = source.index("run_ecc_install() {")
        end = source.index("}", start)
        body = range(start, end + 1)
        outside = [
            (number + 1, line.strip())
            for number, line in enumerate(source)
            if "./install.sh" in line and "ECC_LANGS" in line
            and not line.lstrip().startswith("#") and number not in body
        ]
        self.assertEqual(outside, [], "ECC installer invoked outside run_ecc_install")
        step = next(i for i, line in enumerate(source) if 'say "3/7 ECC' in line)
        step_end = next(i for i, line in enumerate(source) if 'say "4/7' in line)
        self.assertIn("run_ecc_install", [line.strip() for line in source[step:step_end]])
        seam = next(i for i, line in enumerate(source) if "INSTALL_SELFTEST_ECC:-0" in line)
        seam_end = source.index("fi", seam)  # 시임 블록을 닫는 들여쓰기 없는 fi
        self.assertIn("run_ecc_install", [line.strip() for line in source[seam:seam_end]])


if __name__ == "__main__":
    unittest.main()
