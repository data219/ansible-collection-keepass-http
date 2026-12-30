"""Isolated package-level tests; no connection to a vault."""

import base64
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from plugins.lookup.keepass_http import read_secret


UUID = "0123456789abcdef0123456789abcdef"
SECRET = "  fixture {{ 7 * 9 }}\nsecret  "
SENTINEL = "fixture-error-do-not-print"
ROOT = Path(__file__).resolve().parents[1]


class UnitTests(unittest.TestCase):
    def test_unmapped(self):
        with patch("shutil.which") as executable:
            self.assertEqual(read_secret({}, "optional"), "")
            with self.assertRaisesRegex(Exception, "not mapped"):
                read_secret({}, "optional", require_mapping=True)
            executable.assert_not_called()

    def test_invalid_inputs(self):
        with patch("shutil.which") as executable:
            with self.assertRaisesRegex(Exception, "UUID"):
                read_secret({"example": "not-a-uuid"}, "example")
            with self.assertRaisesRegex(Exception, "logical"):
                read_secret({}, "bad-name")
            with self.assertRaisesRegex(Exception, "field"):
                read_secret({}, "valid", field="notes")
            with self.assertRaisesRegex(Exception, "timeout"):
                read_secret({}, "valid", timeout=0)
            executable.assert_not_called()

    def test_timeout_output_not_exposed(self):
        with patch("shutil.which", return_value="/synthetic/cli"):
            with patch("subprocess.run", side_effect=subprocess.TimeoutExpired("cli", 1, output=SENTINEL)):
                with self.assertRaisesRegex(Exception, "could not complete") as error:
                    read_secret({}, UUID, by_uuid=True)
                self.assertNotIn(SENTINEL, str(error.exception))


class PackageTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(cls.temp.cleanup)
        cls.root = Path(cls.temp.name)
        cls.calls = cls.root / "calls"
        cls.collections = cls.root / "collections"
        cls.env = dict(os.environ, ANSIBLE_CONFIG=str(cls.root / "ansible.cfg"),
                       ANSIBLE_COLLECTIONS_PATH=str(cls.collections), ANSIBLE_NOCOLOR="1",
                       PATH=f"{cls.root}{os.pathsep}{os.environ['PATH']}")
        (cls.root / "ansible.cfg").write_text("[defaults]\nretry_files_enabled = False\n")
        cli = cls.root / "keepasshttp-cli"
        cli.write_text(f"""#!{sys.executable}
import json, os, sys
from pathlib import Path
args = sys.argv[1:]
assert args[:2] == ["get", "--uuid"]
assert args[2] == {UUID!r}
assert args[3] == "--json"
assert args[4:] in ([], ["--field", "username"])
with Path({str(cls.calls)!r}).open("a") as log:
    log.write(json.dumps(args) + "\\n")
mode = os.environ.get("TEST_CLI_MODE", "success")
if mode == "failure":
    print({SENTINEL!r})
    print({SENTINEL!r}, file=sys.stderr)
    sys.exit(1)
if mode == "malformed":
    print({SENTINEL!r})
elif mode == "empty":
    print(json.dumps(""))
else:
    print(json.dumps("fixture-user" if args[4:] else {SECRET!r}))
""")
        cli.chmod(0o755)
        subprocess.run(["ansible-galaxy", "collection", "build", "--output-path", str(cls.root)],
                       cwd=ROOT, env=cls.env, check=True, capture_output=True)
        subprocess.run(["ansible-galaxy", "collection", "install",
                        str(cls.root / "data219-keepass_http-1.0.0.tar.gz"),
                        "-p", str(cls.collections)], env=cls.env, check=True, capture_output=True)

    def setUp(self):
        self.calls.unlink(missing_ok=True)

    def play(self, expression, expected=None, mode="success", mapping=None, success=True):
        tasks = [{"ansible.builtin.set_fact": {"actual": expression}, "no_log": True}]
        if success:
            encoded = base64.b64encode(expected.encode()).decode()
            tasks.append({"ansible.builtin.assert": {"that": [f"actual | b64encode == '{encoded}'"]}, "no_log": True})
        playbook = self.root / "play.json"
        playbook.write_text(json.dumps([{"hosts": "localhost", "connection": "local",
                                         "gather_facts": False,
                                         "vars": {"keepass_http_entries": mapping or {}},
                                         "tasks": tasks}]))
        result = subprocess.run(["ansible-playbook", "-i", "localhost,", str(playbook)],
                                env=dict(self.env, TEST_CLI_MODE=mode), cwd=self.root,
                                capture_output=True, text=True, timeout=30, check=False)
        combined = result.stdout + result.stderr
        self.assertNotIn(SENTINEL, combined)
        self.assertNotIn(SECRET, combined)
        self.assertEqual(result.returncode == 0, success, "Unexpected playbook result (output withheld)")

    def test_mapping_preserves_literal(self):
        self.play("{{ lookup('data219.keepass_http.keepass_http', 'example') }}", SECRET,
                  mapping={"example": "01234567-89ab-cdef-0123-456789abcdef"})
        self.assertEqual(json.loads(self.calls.read_text())[2], UUID)

    def test_direct_username(self):
        self.play("{{ lookup('data219.keepass_http.keepass_http', '" + UUID
                  + "', by_uuid=true, field='username') }}", "fixture-user")
        self.assertEqual(json.loads(self.calls.read_text())[-2:], ["--field", "username"])

    def test_unmapped_no_call(self):
        self.play("{{ lookup('data219.keepass_http.keepass_http', 'optional') }}", "")
        self.assertFalse(self.calls.exists())

    def test_required_no_call(self):
        self.play("{{ lookup('data219.keepass_http.keepass_http', 'optional', require_mapping=true) }}",
                  success=False)
        self.assertFalse(self.calls.exists())

    def test_failed_mapped(self):
        for mode in ("failure", "malformed", "empty"):
            with self.subTest(mode=mode):
                self.play("{{ lookup('data219.keepass_http.keepass_http', 'example') }}",
                          mapping={"example": UUID}, mode=mode, success=False)


if __name__ == "__main__":
    unittest.main()
