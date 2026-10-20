"""opencode serve 제어 스크립트의 격리 실행 테스트."""
import base64
import fcntl
import http.server
import json
import os
import stat
import subprocess
import tempfile
import threading
import time
import unittest
from pathlib import Path


KIT = Path(__file__).resolve().parents[1]
SCRIPT = KIT / "core/scripts/opencode-serve-ctl.sh"


class ServeCtlTest(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)
        self.bin_dir = self.root / "bin"
        self.bin_dir.mkdir()
        self.env_file = self.root / "serve.env"
        self.state_dir = self.root / "state"
        self.health_file = self.root / "healthy"
        self.write_stub("curl", """#!/usr/bin/env bash
cat >/dev/null
if [ -f \"$FAKE_HEALTH_FILE\" ]; then
  printf '200'
else
  printf '000'
  exit 7
fi
""")
        self.write_stub("opencode", """#!/usr/bin/env bash
printf '%s\\n' \"$*\" >> \"$FAKE_OPENCODE_LOG\"
touch \"$FAKE_HEALTH_FILE\"
""")
        self.env_file.write_text(
            "OPENCODE_SERVE_PORT=4096\nOPENCODE_SERVER_PASSWORD=test-secret\n"
        )
        self.env_file.chmod(0o600)

    def tearDown(self):
        self.temp_dir.cleanup()

    def write_stub(self, name, content):
        path = self.bin_dir / name
        path.write_text(content)
        path.chmod(path.stat().st_mode | stat.S_IXUSR)

    def run_ctl(self, action, extra_env=None):
        env = os.environ.copy()
        env.update(
            {
                "PATH": f"{self.bin_dir}:{env['PATH']}",
                "OPENCODE_SERVE_ENV_FILE": str(self.env_file),
                "OPENCODE_SERVE_STATE_DIR": str(self.state_dir),
                "OPENCODE_SERVE_START_TIMEOUT": "2",
                "OPENCODE_SERVE_POLL_INTERVAL": "0",
                "FAKE_HEALTH_FILE": str(self.health_file),
                "FAKE_OPENCODE_LOG": str(self.root / "opencode.log"),
            }
        )
        if extra_env:
            env.update(extra_env)
        return subprocess.run(
            ["bash", str(SCRIPT), action], capture_output=True, text=True, env=env, timeout=10
        )

    def test_ensure_starts_server_when_down(self):
        result = self.run_ctl("ensure")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertTrue(self.health_file.exists())
        self.assertIn("serve --port 4096", (self.root / "opencode.log").read_text())

    def test_ensure_noop_when_healthy(self):
        self.health_file.touch()
        result = self.run_ctl("ensure")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertFalse((self.root / "opencode.log").exists())

    def test_status_reports_down_without_password_leak(self):
        result = self.run_ctl("status")
        self.assertEqual(result.returncode, 1)
        self.assertIn("down", result.stdout)
        self.assertNotIn("test-secret", result.stdout + result.stderr)

    def test_start_fails_without_password(self):
        self.env_file.write_text("OPENCODE_SERVE_PORT=4096\n")
        result = self.run_ctl("start")
        self.assertEqual(result.returncode, 64)
        self.assertIn("OPENCODE_SERVER_PASSWORD", result.stderr)

    def test_password_with_quote_rejected(self):
        curl_calls = self.root / "curl.calls"
        self.write_stub("curl", """#!/usr/bin/env bash
printf 'called\\n' >> "$FAKE_CURL_CALLS"
cat >/dev/null
printf '200'
""")
        self.env_file.write_text(
            'OPENCODE_SERVE_PORT=4096\nOPENCODE_SERVER_PASSWORD=bad\\"password\n'
        )
        self.env_file.chmod(0o600)
        result = self.run_ctl("status", {"FAKE_CURL_CALLS": str(curl_calls)})
        self.assertEqual(result.returncode, 64)
        self.assertIn("OPENCODE_SERVER_PASSWORD", result.stderr)
        self.assertFalse(curl_calls.exists())

    def test_password_with_backslash_rejected(self):
        curl_calls = self.root / "curl.calls"
        self.write_stub("curl", """#!/usr/bin/env bash
printf 'called\\n' >> "$FAKE_CURL_CALLS"
cat >/dev/null
printf '200'
""")
        self.env_file.write_text(
            "OPENCODE_SERVE_PORT=4096\nOPENCODE_SERVER_PASSWORD='trail\\'\n"
        )
        self.env_file.chmod(0o600)
        result = self.run_ctl("status", {"FAKE_CURL_CALLS": str(curl_calls)})
        self.assertEqual(result.returncode, 64)
        self.assertIn("OPENCODE_SERVER_PASSWORD", result.stderr)
        self.assertFalse(curl_calls.exists())

    def test_session_actions_happy_path(self):
        # 스텁은 curl 의 출력 모드(code / bodycode / body)를 구분해야 한다.
        # 모드를 뭉뚱그리면 abort 응답 코드가 무시되어(뒤에 붙는 조각만 살아남아)
        # 엔드포인트가 500을 줘도 통과하는 공허한 happy-path 가 된다.
        self.write_stub("curl", """#!/usr/bin/env bash
CONFIG=$(cat)
case "$CONFIG" in
  *'/session/ses_test/abort"'*) BODY=''; CODE=204 ;;
  *'/session/ses_test"'*) BODY='{"id":"ses_test"}'; CODE=200 ;;
  *'/session"'*) BODY='[{"id":"ses_test"}]'; CODE=200 ;;
  *) BODY=''; CODE=200 ;;
esac
case " $* " in
  *' --output /dev/null '*) printf '%s' "$CODE" ;;
  *' --write-out '*) printf '%s' "$BODY"; printf '\\n%s' "$CODE" ;;
  *) printf '%s' "$BODY" ;;
esac
""")
        listed = self.run_ctl("sessions")
        self.assertEqual(listed.returncode, 0, listed.stderr)
        self.assertEqual(listed.stdout, '[{"id":"ses_test"}]')
        detail = self.run_ctl("session", {"OPENCODE_SERVE_ACTION_ID": "ses_test"})
        self.assertEqual(detail.returncode, 0, detail.stderr)
        self.assertEqual(detail.stdout, '{"id":"ses_test"}')
        aborted = self.run_ctl("abort", {"OPENCODE_SERVE_ACTION_ID": "ses_test"})
        self.assertEqual(aborted.returncode, 0, aborted.stderr)
        self.assertEqual(aborted.stdout, "aborted\n")

    def test_session_actions_reject_invalid_credentials(self):
        curl_calls = self.root / "curl.calls"
        self.write_stub("curl", """#!/usr/bin/env bash
printf 'called\\n' >> "$FAKE_CURL_CALLS"
cat >/dev/null
printf '200'
""")
        for password in ("'bad\\\"password'", "'bad\\\\password'", "'bad\npassword'"):
            self.env_file.write_text(
                "OPENCODE_SERVE_PORT=4096\nOPENCODE_SERVER_PASSWORD=%s\n" % password
            )
            self.env_file.chmod(0o600)
            for action in ("sessions", "session", "abort"):
                result = self.run_ctl(action, {"FAKE_CURL_CALLS": str(curl_calls), "OPENCODE_SERVE_ACTION_ID": "ses_test"})
                self.assertEqual(result.returncode, 64, result.stderr)
                self.assertIn("OPENCODE_SERVER_PASSWORD", result.stderr)
        self.assertFalse(curl_calls.exists())

    def test_sessions_action_fails_on_error_http_code(self):
        """`sessions` 도 HTTP 코드를 봐야 한다 — 401 본문이 세션 목록으로 흐르면 안 된다.

        health_check(code)·session(bodycode)·abort(code)는 코드를 검사하는데 sessions 만
        본문을 그대로 stdout 으로 흘리고 exit 0 이었다. 하류 `snapshot_server_sessions()` 가
        jq 파싱 실패로 걸러지는 것은 설계된 방어가 아니라 우연이다.
        """
        self.write_stub("curl", """#!/usr/bin/env bash
cat >/dev/null
printf '{"error":"unauthorized"}'
case " $* " in *' --write-out '*) printf '\\n401' ;; esac
""")
        result = self.run_ctl("sessions")
        self.assertNotEqual(result.returncode, 0, "401 응답이 성공으로 처리됐다: %r" % result.stdout)
        self.assertNotIn("unauthorized", result.stdout)

    def test_abort_action_fails_when_http_code_missing(self):
        """빈 HTTP 코드는 실패로 처리돼야 한다.

        `[ "" -lt 200 ]` 는 exit 2(정수 아님)라 `||` 체인 전체가 거짓이 되어
        `aborted` 를 출력하고 exit 0 으로 빠진다. session 액션은 `case ... 2??` 라 안전하다.
        """
        self.write_stub("curl", """#!/usr/bin/env bash
cat >/dev/null
""")
        result = self.run_ctl("abort", {"OPENCODE_SERVE_ACTION_ID": "ses_test"})
        self.assertNotEqual(result.returncode, 0, "빈 HTTP 코드가 성공으로 처리됐다")
        self.assertNotIn("aborted", result.stdout)

    def test_world_readable_env_rejected(self):
        self.env_file.chmod(0o644)
        result = self.run_ctl("status")
        self.assertEqual(result.returncode, 64)
        self.assertIn("권한", result.stderr)
        self.env_file.chmod(0o600)
        self.health_file.touch()
        result = self.run_ctl("status")
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_group_writable_env_rejected(self):
        self.health_file.touch()
        self.env_file.chmod(0o622)
        result = self.run_ctl("status")
        self.assertEqual(result.returncode, 64)
        self.assertIn("권한", result.stderr)
        self.env_file.chmod(0o600)
        result = self.run_ctl("status")
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_unrecognized_ls_format_fails_closed(self):
        self.health_file.touch()
        self.write_stub("ls", """#!/usr/bin/env bash
printf '%s\\n' '인식할 수 없는 권한 형식'
""")
        result = self.run_ctl("status")
        self.assertEqual(result.returncode, 64)
        self.assertIn("권한 형식 인식 실패", result.stderr)

    def test_env_permission_suffix_rejected(self):
        curl_calls = self.root / "curl.calls"
        self.write_stub("curl", """#!/usr/bin/env bash
printf 'called\\n' >> "$FAKE_CURL_CALLS"
cat >/dev/null
printf '200'
""")
        self.write_stub("ls", """#!/usr/bin/env bash
printf '%s\\n' '-rw-r--r--@ 1 test test 0 Jan 1 00:00 serve.env'
""")
        result = self.run_ctl("status", {"FAKE_CURL_CALLS": str(curl_calls)})
        self.assertEqual(result.returncode, 64)
        self.assertIn("권한", result.stderr)
        self.assertFalse(curl_calls.exists())

    def test_start_fails_when_server_dies(self):
        self.write_stub("opencode", """#!/usr/bin/env bash
printf '즉사 로그\\n' >&2
exit 1
""")
        result = self.run_ctl("start")
        self.assertEqual(result.returncode, 1)
        self.assertIn("즉사 로그", result.stderr)

    def test_stop_verifies_termination(self):
        self.write_stub("opencode", """#!/usr/bin/env bash
touch "$FAKE_HEALTH_FILE"
trap '' TERM
while :; do sleep 1; done
""")
        started = self.run_ctl("start")
        self.assertEqual(started.returncode, 0, started.stderr)
        result = self.run_ctl("stop")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("stopped", result.stdout)
        self.assertFalse((self.state_dir / "serve.pid").exists())

    # Phase 21 task1 — host sync: create budget + one retry, ACTION_DIR whitelist, usage lists reload.
    CREATE_STUB = """#!/usr/bin/env bash
printf '%s\\n' "$*" >> "$FAKE_CURL_CALLS"
cat >/dev/null
N=$(wc -l < "$FAKE_CURL_CALLS")
if [ "$N" -le "${FAKE_CREATE_FAILS:-0}" ]; then exit 28; fi
printf '{"id":"ses_new"}'
printf '\\n200'
"""

    def test_create_retries_once_after_curl_failure(self):
        curl_calls = self.root / "curl.calls"
        self.write_stub("curl", self.CREATE_STUB)
        self.write_stub("sleep", "#!/usr/bin/env bash\nexit 0\n")
        result = self.run_ctl("create", {
            "FAKE_CURL_CALLS": str(curl_calls), "FAKE_CREATE_FAILS": "1",
            "OPENCODE_SERVE_ACTION_DIR": str(self.root),
        })
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, "ses_new\n")
        calls = curl_calls.read_text().splitlines()
        self.assertEqual(len(calls), 2, calls)
        # Default per-attempt budget is 30 s, not the generic 5 s read timeout.
        self.assertTrue(all("--max-time 30" in call for call in calls), calls)

    def test_create_gives_up_after_second_failure(self):
        curl_calls = self.root / "curl.calls"
        self.write_stub("curl", self.CREATE_STUB)
        self.write_stub("sleep", "#!/usr/bin/env bash\nexit 0\n")
        result = self.run_ctl("create", {
            "FAKE_CURL_CALLS": str(curl_calls), "FAKE_CREATE_FAILS": "9",
            "OPENCODE_SERVE_ACTION_DIR": str(self.root),
        })
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertEqual(result.stdout, "")
        self.assertEqual(len(curl_calls.read_text().splitlines()), 2)

    def test_create_timeout_override_and_validation(self):
        curl_calls = self.root / "curl.calls"
        self.write_stub("curl", self.CREATE_STUB)
        result = self.run_ctl("create", {
            "FAKE_CURL_CALLS": str(curl_calls), "OPENCODE_SERVE_CREATE_TIMEOUT": "7",
            "OPENCODE_SERVE_ACTION_DIR": str(self.root),
        })
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("--max-time 7", curl_calls.read_text())
        curl_calls.unlink()
        bad = self.run_ctl("create", {
            "FAKE_CURL_CALLS": str(curl_calls), "OPENCODE_SERVE_CREATE_TIMEOUT": "7s",
            "OPENCODE_SERVE_ACTION_DIR": str(self.root),
        })
        self.assertEqual(bad.returncode, 64, bad.stderr)
        self.assertFalse(curl_calls.exists())

    def test_create_timeout_zero_rejected(self):
        # Review of 5d9dce8: curl treats `--max-time 0` as no limit — create could hang forever.
        curl_calls = self.root / "curl.calls"
        self.write_stub("curl", self.CREATE_STUB)
        result = self.run_ctl("create", {
            "FAKE_CURL_CALLS": str(curl_calls), "OPENCODE_SERVE_CREATE_TIMEOUT": "0",
            "OPENCODE_SERVE_ACTION_DIR": str(self.root),
        })
        self.assertEqual(result.returncode, 64, result.stderr)
        self.assertFalse(curl_calls.exists())

    def test_action_dir_with_url_metacharacters_rejected(self):
        curl_calls = self.root / "curl.calls"
        self.write_stub("curl", self.CREATE_STUB)
        for bad_dir in ("/x/a#b", "/x/a&b", "/x/a%20b", "/x/a b", '/x/a"b'):
            result = self.run_ctl("create", {
                "FAKE_CURL_CALLS": str(curl_calls), "OPENCODE_SERVE_ACTION_DIR": bad_dir,
            })
            self.assertEqual(result.returncode, 64, (bad_dir, result.stderr))
        self.assertFalse(curl_calls.exists())

    def test_usage_lists_reload(self):
        result = self.run_ctl("no-such-action")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("reload", result.stderr)


class _FakeServeHandler(http.server.BaseHTTPRequestHandler):
    def _handle(self):
        length = int(self.headers.get("Content-Length") or 0)
        if length:
            self.rfile.read(length)
        self.server.requests.append((self.command, self.path, self.headers.get("Authorization")))
        route = self.path.split("?", 1)[0]
        code, body = self.server.routes.get(route, (404, ""))
        payload = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)

    do_GET = _handle
    do_POST = _handle

    def log_message(self, *args):
        pass


class ServeCtlReloadTest(unittest.TestCase):
    """`reload` against a local stdlib HTTP fake (real curl, real jq) — no live serve."""

    PASSWORD = "reload-secret"

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        self.root = Path(self.temp_dir.name)
        self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _FakeServeHandler)
        self.server.requests = []
        self.server.routes = {
            "/instance/dispose": (200, "true"),
            "/agent": (200, json.dumps([{"name": "build"}, {"name": "part-orchestrator"}, {"name": "plan"}])),
        }
        thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(thread.join, 5)
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)
        self.env_file = self.root / "serve.env"
        self.env_file.write_text(
            "OPENCODE_SERVE_PORT=%d\nOPENCODE_SERVER_PASSWORD=%s\n"
            % (self.server.server_address[1], self.PASSWORD)
        )
        self.env_file.chmod(0o600)
        self.project = self.root / "proj"
        (self.project / ".orchestrate").mkdir(parents=True)
        (self.project / ".opencode/agent").mkdir(parents=True)
        (self.project / ".opencode/agent/part-orchestrator.md").write_text("---\n---\n")
        self.real = os.path.realpath(self.project)

    def run_reload(self, action_dir):
        env = os.environ.copy()
        env.update({
            "OPENCODE_SERVE_ENV_FILE": str(self.env_file),
            "OPENCODE_SECRETS_ENV_FILE": str(self.root / "no-secrets.env"),
            "OPENCODE_SERVE_STATE_DIR": str(self.root / "state"),
            "OPENCODE_SERVE_ACTION_DIR": action_dir,
        })
        return subprocess.run(
            ["bash", str(SCRIPT), "reload"], capture_output=True, text=True, env=env, timeout=30
        )

    def test_reload_disposes_the_canonical_directory_and_verifies_agents(self):
        link = self.root / "link"
        link.symlink_to(self.project)
        result = self.run_reload(str(link) + "/")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(
            [(method, path) for method, path, _ in self.server.requests],
            [("POST", "/instance/dispose?directory=" + self.real),
             ("GET", "/agent?directory=" + self.real)],
        )
        expected_auth = "Basic " + base64.b64encode(
            ("opencode:" + self.PASSWORD).encode()).decode()
        self.assertTrue(all(auth == expected_auth for _, _, auth in self.server.requests))
        self.assertEqual(result.stdout, "reloaded %s agents: build part-orchestrator plan\n" % self.real)
        self.assertNotIn(self.PASSWORD, result.stdout + result.stderr)

    def test_reload_canonicalizes_dotdot_segments(self):
        (self.project / "sub").mkdir()
        result = self.run_reload(str(self.project / "sub") + "/..")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(self.server.requests[0][1], "/instance/dispose?directory=" + self.real)

    def test_reload_refuses_while_a_part_result_is_empty(self):
        (self.project / ".orchestrate/part21-1.json").write_text("")
        result = self.run_reload(str(self.project))
        self.assertEqual(result.returncode, 65, result.stderr)
        self.assertEqual(self.server.requests, [])

    def test_reload_refuses_when_started_marker_is_newer_than_result(self):
        result_json = self.project / ".orchestrate/part21-2.json"
        result_json.write_text("{}")
        started = self.project / ".orchestrate/part21-2.opencode.started"
        started.write_text("")
        os.utime(result_json, (1_000_000_000, 1_000_000_000))
        result = self.run_reload(str(self.project))
        self.assertEqual(result.returncode, 65, result.stderr)
        self.assertEqual(self.server.requests, [])

    def test_reload_ignores_finished_parts_and_usage_files(self):
        (self.project / ".orchestrate/part21-1.json").write_text('{"result":"done"}')
        (self.project / ".orchestrate/part21-1.opencode-usage.json").write_text("")
        (self.project / ".orchestrate/part21-1.review-a.json").write_text("")
        result = self.run_reload(str(self.project))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(len(self.server.requests), 2)

    def test_reload_fails_on_non_2xx_dispose(self):
        self.server.routes["/instance/dispose"] = (500, '{"error":"boom"}')
        result = self.run_reload(str(self.project))
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertEqual([path for _, path, _ in self.server.requests],
                         ["/instance/dispose?directory=" + self.real])
        self.assertNotIn("reloaded", result.stdout)

    def test_reload_fails_when_part_orchestrator_is_not_loaded(self):
        self.server.routes["/agent"] = (200, json.dumps([{"name": "build"}, {"name": "plan"}]))
        result = self.run_reload(str(self.project))
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertIn("part-orchestrator", result.stderr)
        self.assertNotIn("reloaded", result.stdout)

    def test_reload_without_part_orchestrator_file_does_not_require_it(self):
        (self.project / ".opencode/agent/part-orchestrator.md").unlink()
        self.server.routes["/agent"] = (200, json.dumps([{"name": "build"}]))
        result = self.run_reload(str(self.project))
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, "reloaded %s agents: build\n" % self.real)

    def test_reload_fails_on_empty_agent_list(self):
        (self.project / ".opencode/agent/part-orchestrator.md").unlink()
        self.server.routes["/agent"] = (200, "[]")
        result = self.run_reload(str(self.project))
        self.assertEqual(result.returncode, 1, result.stderr)

    def test_reload_rechecks_whitelist_after_symlink_resolution(self):
        # Review of 5d9dce8 (bash/security): `pwd -P` can resolve a whitelisted symlink to a target whose name has
        # `#` (URL fragment → a different directory is disposed) or `"`/newline (curl config injection).
        for name in ("we#ird", 'qu"ote', "new\nline", "sp ace"):
            target = self.root / name
            (target / ".orchestrate").mkdir(parents=True)
            link = self.root / ("link-%d" % len(self.server.requests))
            if link.exists() or link.is_symlink():
                link.unlink()
            link.symlink_to(target)
            result = self.run_reload(str(link))
            self.assertEqual(result.returncode, 64, (name, result.stderr))
            link.unlink()
        self.assertEqual(self.server.requests, [])

    def test_reload_rejects_relative_or_missing_directory(self):
        for bad in ("proj", "", str(self.root / "missing")):
            result = self.run_reload(bad)
            self.assertEqual(result.returncode, 64, (bad, result.stderr))
        self.assertEqual(self.server.requests, [])


class ServeCtlFreshnessTest(unittest.TestCase):
    """Phase 21 task2 — `freshness` / `recycle` against a fake proc tree, fake config dir and a real dummy pid.

    Seams (contract with task3): OPENCODE_SERVE_PROC_ROOT, OPENCODE_SERVE_CONFIG_DIR, OPENCODE_SERVE_CONFIG_FILES,
    OPENCODE_SERVE_START_EPOCH, OPENCODE_SERVE_STATE_DIR (pidfile + delegation locks).
    """

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp_dir.cleanup)
        self.root = Path(self.temp_dir.name)
        self.now = int(time.time())
        self.start_epoch = self.now - 100
        self.old = self.now - 1000
        self.bin_dir = self.root / "bin"
        self.bin_dir.mkdir()
        self.env_file = self.root / "serve.env"
        # Port 1: any accidental HTTP call fails fast instead of reaching a live serve.
        self.env_file.write_text("OPENCODE_SERVE_PORT=1\nOPENCODE_SERVER_PASSWORD=fresh-secret\n")
        self.env_file.chmod(0o600)
        self.state_dir = self.root / "state"
        self.state_dir.mkdir()
        self.proc_root = self.root / "proc"
        self.proc_root.mkdir()
        self.config_dir = self.root / "config"
        self.config_dir.mkdir()
        for name in ("opencode.json", "model-policy.json", "provider-models.json"):
            self.write_old(self.config_dir / name, "{}\n")
        # A resolvable `opencode` older than the serve start: binary-mtime comparison stays fresh by default.
        self.write_stub("opencode", "#!/usr/bin/env bash\nexit 0\n", mtime=self.old)
        self.pid = self.spawn_dummy()
        self.addCleanup(self.kill_dummy)

    # --- helpers ---------------------------------------------------------------------------------------------------
    def write_old(self, path, content, mtime=None):
        path.write_text(content)
        os.utime(path, (mtime or self.old, mtime or self.old))

    def write_stub(self, name, content, mtime=None):
        path = self.bin_dir / name
        path.write_text(content)
        path.chmod(path.stat().st_mode | stat.S_IXUSR)
        if mtime is not None:
            os.utime(path, (mtime, mtime))
        return path

    def spawn_dummy(self):
        # Detached (reparented) so `stop` sees it disappear — a child of this test would linger as a zombie
        # and keep `kill -0` true.
        out = subprocess.run(
            ["bash", "-c", "setsid sleep 300 >/dev/null 2>&1 </dev/null & echo $!"],
            capture_output=True, text=True, check=True, timeout=10,
        )
        return int(out.stdout.strip())

    def kill_dummy(self):
        try:
            os.kill(self.pid, 9)
        except ProcessLookupError:
            pass

    def alive(self):
        for _ in range(20):
            try:
                os.kill(self.pid, 0)
            except ProcessLookupError:
                return False
            # A reparented zombie still answers kill -0 until init reaps it; give it a moment.
            stat_file = Path(f"/proc/{self.pid}/stat")
            if stat_file.exists() and stat_file.read_text().split(") ", 1)[-1].startswith("Z"):
                time.sleep(0.1)
                continue
            return True
        return False

    def write_pidfile(self, pid=None):
        (self.state_dir / "serve.pid").write_text(f"{pid or self.pid}\n")

    def fake_proc(self, start_epoch=None, deleted=False, pid=None, stat=True):
        # Linux shape: start = btime (/proc/stat) + field 22 of /proc/<pid>/stat / CLK_TCK.
        # Review of 0d7f0e3: the /proc/<pid> directory mtime is when the kernel instantiated the inode, not the
        # process start, so the fake dir mtime is set to NOW — an implementation reading it sees the wrong start.
        pid = pid or self.pid
        entry = self.proc_root / str(pid)
        entry.mkdir()
        target = "/opt/opencode/bin/opencode" + (" (deleted)" if deleted else "")
        (entry / "exe").symlink_to(target)
        epoch = self.start_epoch if start_epoch is None else start_epoch
        btime = epoch - 5000
        ticks = 5000 * os.sysconf("SC_CLK_TCK")
        (self.proc_root / "stat").write_text(f"cpu  1 2 3 4\nbtime {btime}\nprocesses 9\n")
        if stat:
            # comm with a space and a ')' — parse from the LAST ") ".
            fields_4_to_21 = " ".join(["0"] * 18)
            (entry / "stat").write_text(f"{pid} (open) code) S {fields_4_to_21} {ticks} 0 0 0\n")
        os.utime(entry, (self.now, self.now))
        return entry

    def run_ctl(self, action, extra_env=None):
        env = os.environ.copy()
        for key in ("OPENCODE_SERVE_START_EPOCH", "OPENCODE_SERVE_CONFIG_FILES", "ORCHESTRATE_STATE_DIR"):
            env.pop(key, None)
        env.update({
            "PATH": f"{self.bin_dir}:{env['PATH']}",
            "OPENCODE_SERVE_ENV_FILE": str(self.env_file),
            "OPENCODE_SECRETS_ENV_FILE": str(self.root / "no-secrets.env"),
            "OPENCODE_SERVE_STATE_DIR": str(self.state_dir),
            "OPENCODE_SERVE_PROC_ROOT": str(self.proc_root),
            "OPENCODE_SERVE_CONFIG_DIR": str(self.config_dir),
        })
        if extra_env:
            env.update(extra_env)
        return subprocess.run(
            ["bash", str(SCRIPT), action], capture_output=True, text=True, env=env, timeout=30
        )

    def first_word(self, result):
        words = result.stdout.split()
        return words[0] if words else ""

    def assert_outcome(self, result, code, word):
        self.assertEqual(result.returncode, code, (result.stdout, result.stderr))
        self.assertEqual(self.first_word(result), word, (result.stdout, result.stderr))

    def hold_flock(self, name):
        handle = open(self.state_dir / name, "w")
        self.addCleanup(handle.close)
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return handle

    def fail_ps(self):
        self.write_stub("ps", "#!/usr/bin/env bash\necho 'ps: unsupported' >&2\nexit 1\n")

    # --- freshness ---------------------------------------------------------------------------------------------------
    def test_not_running_without_pidfile(self):
        self.assert_outcome(self.run_ctl("freshness"), 0, "NOT_RUNNING")

    def test_not_running_with_dead_pid(self):
        dead = subprocess.Popen(["true"])
        dead.wait()
        self.write_pidfile(dead.pid)
        self.assert_outcome(self.run_ctl("freshness"), 0, "NOT_RUNNING")

    def test_fresh_when_start_is_newer_than_config_and_exe_present(self):
        self.write_pidfile()
        self.fake_proc()
        self.assert_outcome(self.run_ctl("freshness"), 0, "FRESH")

    def test_stale_when_exe_is_deleted(self):
        self.write_pidfile()
        self.fake_proc(deleted=True)
        result = self.run_ctl("freshness")
        self.assert_outcome(result, 1, "STALE")
        self.assertRegex(result.stdout, r"(?i)binary|바이너리|deleted")

    def test_stale_when_a_config_file_is_newer_than_start(self):
        self.write_pidfile()
        self.fake_proc()
        os.utime(self.config_dir / "model-policy.json", (self.now, self.now))
        result = self.run_ctl("freshness")
        self.assert_outcome(result, 1, "STALE")
        self.assertIn("model-policy.json", result.stdout)
        self.assertNotIn("opencode.json", result.stdout)

    def test_config_files_override_selects_which_files_count(self):
        self.write_pidfile()
        self.fake_proc()
        self.write_old(self.config_dir / "other.json", "{}\n", mtime=self.now)
        self.assert_outcome(self.run_ctl("freshness"), 0, "FRESH")
        result = self.run_ctl("freshness", {"OPENCODE_SERVE_CONFIG_FILES": "opencode.json other.json"})
        self.assert_outcome(result, 1, "STALE")
        self.assertIn("other.json", result.stdout)

    def test_missing_config_files_are_skipped(self):
        self.write_pidfile()
        self.fake_proc()
        (self.config_dir / "provider-models.json").unlink()
        self.assert_outcome(self.run_ctl("freshness"), 0, "FRESH")

    def test_unknown_when_start_time_cannot_be_determined(self):
        # No proc entry, no OPENCODE_SERVE_START_EPOCH, `ps` fails: must be UNKNOWN (exit 3), never FRESH.
        self.write_pidfile()
        self.fail_ps()
        result = self.run_ctl("freshness")
        self.assert_outcome(result, 3, "UNKNOWN")
        self.assertNotIn("FRESH", result.stdout)

    def test_unknown_when_start_epoch_override_is_not_numeric(self):
        self.write_pidfile()
        self.fail_ps()
        self.assert_outcome(self.run_ctl("freshness", {"OPENCODE_SERVE_START_EPOCH": "yesterday"}), 3, "UNKNOWN")

    def test_start_epoch_override_without_proc_tree(self):
        self.write_pidfile()
        self.fail_ps()
        fresh = self.run_ctl("freshness", {"OPENCODE_SERVE_START_EPOCH": str(self.start_epoch)})
        self.assert_outcome(fresh, 0, "FRESH")
        os.utime(self.config_dir / "opencode.json", (self.now, self.now))
        stale = self.run_ctl("freshness", {"OPENCODE_SERVE_START_EPOCH": str(self.start_epoch)})
        self.assert_outcome(stale, 1, "STALE")
        self.assertIn("opencode.json", stale.stdout)

    def test_newer_opencode_binary_is_stale_without_proc_tree(self):
        self.write_pidfile()
        self.fail_ps()
        os.utime(self.bin_dir / "opencode", (self.now, self.now))
        result = self.run_ctl("freshness", {"OPENCODE_SERVE_START_EPOCH": str(self.start_epoch)})
        self.assert_outcome(result, 1, "STALE")
        self.assertRegex(result.stdout, r"(?i)binary|바이너리|opencode")

    def test_ps_lstart_fallback_gives_the_start_time(self):
        self.write_pidfile()
        lstart = time.strftime("%a %b %e %H:%M:%S %Y", time.localtime(self.start_epoch))
        self.write_stub("ps", "#!/usr/bin/env bash\nprintf '%s\\n' '" + lstart + "'\n")
        self.assert_outcome(self.run_ctl("freshness"), 0, "FRESH")
        os.utime(self.config_dir / "opencode.json", (self.now, self.now))
        self.assert_outcome(self.run_ctl("freshness"), 1, "STALE")

    def test_freshness_does_not_stop_a_stale_serve(self):
        self.write_pidfile()
        self.fake_proc(deleted=True)
        self.assert_outcome(self.run_ctl("freshness"), 1, "STALE")
        self.assertTrue(self.alive())
        self.assertTrue((self.state_dir / "serve.pid").exists())

    # --- recycle -----------------------------------------------------------------------------------------------------
    def test_recycle_leaves_a_fresh_serve_alone(self):
        self.write_pidfile()
        self.fake_proc()
        self.assert_outcome(self.run_ctl("recycle"), 0, "FRESH")
        self.assertTrue(self.alive())
        self.assertTrue((self.state_dir / "serve.pid").exists())

    def test_recycle_not_running(self):
        self.assert_outcome(self.run_ctl("recycle"), 0, "NOT_RUNNING")

    def test_recycle_stops_a_stale_idle_serve(self):
        self.write_pidfile()
        self.fake_proc(deleted=True)
        # Leftover (unheld) lock files and the serve-ctl's own lock are not in-flight delegations.
        (self.state_dir / "opencode-other-def456.lock").write_text("")
        (self.state_dir / "opencode.lock").write_text("")
        (self.state_dir / "opencode-serve.lock").write_text("")
        result = self.run_ctl("recycle")
        self.assert_outcome(result, 0, "RECYCLED")
        self.assertFalse(self.alive())
        self.assertFalse((self.state_dir / "serve.pid").exists())

    def test_recycle_refuses_while_a_project_delegation_lock_is_held(self):
        self.write_pidfile()
        self.fake_proc(deleted=True)
        self.hold_flock("opencode-proj-abc123.lock")
        self.assert_outcome(self.run_ctl("recycle"), 1, "STALE_BUSY")
        self.assertTrue(self.alive())
        self.assertTrue((self.state_dir / "serve.pid").exists())

    def test_recycle_refuses_while_the_global_delegation_lock_is_held(self):
        self.write_pidfile()
        self.fake_proc()
        os.utime(self.config_dir / "opencode.json", (self.now, self.now))
        self.hold_flock("opencode.lock")
        self.assert_outcome(self.run_ctl("recycle"), 1, "STALE_BUSY")
        self.assertTrue(self.alive())

    def test_recycle_refuses_while_a_mkdir_delegation_lock_exists(self):
        # macOS shape from run-delegation.sh: "$LOCK_FILE.d" directory holding the owner's pid.
        self.write_pidfile()
        self.fake_proc(deleted=True)
        lock_dir = self.state_dir / "opencode-proj-abc123.lock.d"
        lock_dir.mkdir()
        (lock_dir / "pid").write_text(f"{os.getpid()}\n")
        self.assert_outcome(self.run_ctl("recycle"), 1, "STALE_BUSY")
        self.assertTrue(self.alive())

    @unittest.skipIf(os.geteuid() == 0, "root ignores directory permissions")
    def test_recycle_refuses_when_in_flight_state_is_unknown(self):
        self.write_pidfile()
        self.fake_proc(deleted=True)
        # Search-only state dir: the pidfile is readable by name, but the lock files cannot be listed.
        self.state_dir.chmod(0o300)
        self.addCleanup(self.state_dir.chmod, 0o700)
        result = self.run_ctl("recycle")
        self.assertEqual(result.returncode, 3, (result.stdout, result.stderr))
        self.assertNotEqual(self.first_word(result), "RECYCLED")
        self.assertTrue(self.alive())

    def test_recycle_refuses_when_freshness_is_unknown(self):
        self.write_pidfile()
        self.fail_ps()
        result = self.run_ctl("recycle")
        self.assert_outcome(result, 3, "UNKNOWN")
        self.assertTrue(self.alive())
        self.assertTrue((self.state_dir / "serve.pid").exists())

    # --- review of 0d7f0e3 (silent-failure-hunter 🔴 R1 + 🟠 shared by bash/security/silent-failure) ----------------
    def test_start_time_comes_from_proc_stat_not_directory_mtime(self):
        # Config edited after the real start but before the proc inode was instantiated: must be STALE.
        self.write_pidfile()
        self.fake_proc()
        between = self.start_epoch + 50
        os.utime(self.config_dir / "opencode.json", (between, between))
        result = self.run_ctl("freshness")
        self.assert_outcome(result, 1, "STALE")
        self.assertIn("opencode.json", result.stdout)

    def test_unparsable_proc_stat_is_unknown(self):
        self.write_pidfile()
        self.fake_proc(stat=False)
        self.fail_ps()
        self.assert_outcome(self.run_ctl("freshness"), 3, "UNKNOWN")
        (self.proc_root / str(self.pid) / "stat").write_text("garbage\n")
        self.assert_outcome(self.run_ctl("freshness"), 3, "UNKNOWN")

    def test_empty_ps_output_is_unknown(self):
        # GNU `date -d ""` succeeds (today 00:00) — an empty lstart must not become a start time.
        self.write_pidfile()
        self.write_stub("ps", "#!/usr/bin/env bash\nexit 0\n")
        self.assert_outcome(self.run_ctl("freshness"), 3, "UNKNOWN")

    def test_symlinked_binary_uses_the_target_mtime(self):
        self.write_pidfile()
        self.fail_ps()
        real = self.root / "real-bin"
        real.mkdir()
        target = real / "opencode"
        target.write_text("#!/usr/bin/env bash\nexit 0\n")
        target.chmod(0o755)
        (self.bin_dir / "opencode").unlink()
        link = self.bin_dir / "opencode"
        link.symlink_to(target)
        os.utime(link, (self.old, self.old), follow_symlinks=False)
        result = self.run_ctl("freshness", {"OPENCODE_SERVE_START_EPOCH": str(self.start_epoch)})
        self.assert_outcome(result, 1, "STALE")

    def test_symlinked_config_uses_the_target_mtime(self):
        self.write_pidfile()
        self.fake_proc()
        target = self.root / "dotfiles-model-policy.json"
        target.write_text("{}\n")
        cfg = self.config_dir / "model-policy.json"
        cfg.unlink()
        cfg.symlink_to(target)
        os.utime(cfg, (self.old, self.old), follow_symlinks=False)
        result = self.run_ctl("freshness")
        self.assert_outcome(result, 1, "STALE")
        self.assertIn("model-policy.json", result.stdout)

    def test_pid_zero_or_one_is_never_acted_on(self):
        for bad in ("0", "1"):
            (self.state_dir / "serve.pid").write_text(bad + "\n")
            fresh = self.run_ctl("freshness", {"OPENCODE_SERVE_START_EPOCH": "1"})
            self.assertEqual(fresh.returncode, 3, (bad, fresh.stdout, fresh.stderr))
            self.assertEqual(self.first_word(fresh), "UNKNOWN", (bad, fresh.stdout))
            recycled = self.run_ctl("recycle", {"OPENCODE_SERVE_START_EPOCH": "1"})
            self.assertEqual(recycled.returncode, 3, (bad, recycled.stdout, recycled.stderr))
            self.assertTrue((self.state_dir / "serve.pid").exists(), bad)

    def test_existing_but_unsignalable_pid_is_unknown(self):
        # kill -0 fails (EPERM in real life; here: a dead pid) while the proc entry exists → cannot tell → UNKNOWN.
        dead = subprocess.Popen(["true"])
        dead.wait()
        self.write_pidfile(dead.pid)
        self.fake_proc(pid=dead.pid)
        self.assert_outcome(self.run_ctl("freshness"), 3, "UNKNOWN")
        self.assert_outcome(self.run_ctl("recycle"), 3, "UNKNOWN")

    def test_mkdir_lock_with_dead_owner_is_not_in_flight(self):
        self.write_pidfile()
        self.fake_proc(deleted=True)
        dead = subprocess.Popen(["true"])
        dead.wait()
        lock_dir = self.state_dir / "opencode-proj-abc123.lock.d"
        lock_dir.mkdir()
        (lock_dir / "pid").write_text(f"{dead.pid}\n")
        self.assert_outcome(self.run_ctl("recycle"), 0, "RECYCLED")
        self.assertFalse(self.alive())

    def test_mkdir_lock_without_pid_file_is_in_flight(self):
        # mkdir and the pid write are not atomic: a missing pid file may be a lock being created.
        self.write_pidfile()
        self.fake_proc(deleted=True)
        (self.state_dir / "opencode-proj-abc123.lock.d").mkdir()
        self.assert_outcome(self.run_ctl("recycle"), 1, "STALE_BUSY")
        self.assertTrue(self.alive())

    def test_recycle_probes_the_delegation_lock_dir_too(self):
        # run-delegation.sh locks under ORCHESTRATE_STATE_DIR; when it differs from OPENCODE_SERVE_STATE_DIR, probe both.
        self.write_pidfile()
        self.fake_proc(deleted=True)
        other = self.root / "delegation-state"
        other.mkdir()
        handle = open(other / "opencode-proj-abc123.lock", "w")
        self.addCleanup(handle.close)
        fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        result = self.run_ctl("recycle", {"ORCHESTRATE_STATE_DIR": str(other)})
        self.assert_outcome(result, 1, "STALE_BUSY")
        self.assertTrue(self.alive())

    def test_usage_lists_freshness_and_recycle(self):
        result = self.run_ctl("no-such-action")
        self.assertEqual(result.returncode, 64)
        self.assertIn("freshness", result.stderr)
        self.assertIn("recycle", result.stderr)
        self.assertIn("reload", result.stderr)


if __name__ == "__main__":
    unittest.main()
