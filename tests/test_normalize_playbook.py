"""End-to-end test of converge/playbooks/20_normalize.yml's connections, offline.

Covers how a node that was admitted and then onboarded is reached: the user,
host key settings and become of every connection, that a refused login is
tried once, that its entry moves to the normalized stage unchanged, and that
robertdebock.rsyslog is given no server to forward logs to, and a mode that
closes new log files to other users. Two
nodes run together, so one's HostKeyAlias cannot pass for the other's.

Works in a temporary copy of the repository with a new client inventory, as
test_onboard_playbook.py does, with its stand-in ssh. The stand-in sudo only
accepts sudo without a password, and never becomes root. Every role is
replaced by a stub. "Nodes" are this machine, so three things in the copied
playbook are changed: the port checked is one this test listens on, 10-base
is a file in the temporary directory, and the SELinux policy is not installed.

Needs ansible-playbook on PATH; skipped otherwise. Linux and macOS.

    python3 tests/run_tests.py
"""
from __future__ import annotations

import json
import os
import re
import shutil
import socket
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_onboard_playbook import FAKE_SSH  # noqa: E402

REPO = Path(__file__).resolve().parent.parent
PLAYBOOK = "converge/playbooks/20_normalize.yml"
ONE, TWO = "dev.example.org", "stage.example.org"
# Both are this machine, where the test listens, under different names.
ADDRESS = {ONE: "127.0.0.1", TWO: "localhost"}

FAKE_SUDO = r'''#!/usr/bin/env python3
"""Stand-in sudo, as NOPASSWD gives: refuses to prompt. Never becomes root."""
import os, sys

args, i = sys.argv[1:], 0
while args[i].startswith("-"):
    if args[i] == "-p":
        sys.stderr.write("a become password was given\n"); sys.exit(1)
    i += 2 if args[i] == "-u" else 1
os.environ["FAKE_BECAME"] = "yes"
os.execvp(args[i], args[i:])
'''

STUB = """---
- name: Require become
  ansible.builtin.command: printenv FAKE_BECAME
  changed_when: false
  check_mode: false
"""

# The role's own defaults forward every log to a server in its example, and
# make new log files readable by every user.
RSYSLOG_STUB = STUB + """- name: Require that no logs are forwarded, and new ones are closed to others
  ansible.builtin.assert:
    that:
      - rsyslog_remotes == []
      - rsyslog_filecreatemode == '0640'
"""


@unittest.skipUnless(shutil.which("ansible-playbook"), "Ansible not on PATH")
@unittest.skipUnless(os.name == "posix", "Ansible runs on Linux and macOS")
class NormalizePlaybook(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name).resolve()
        self.repo, self.client, self.log = root / "repo", root / "example.org", root / "ssh.log"
        for item in ("scripts", "shared", "inventory-defaults", "inventory-template"):
            shutil.copytree(REPO / item, self.repo / item)

        listener = socket.create_server(("127.0.0.1", 0))
        self.addCleanup(listener.close)
        base = root / "10-base.conf"
        base.write_text("")
        plays = yaml.safe_load((REPO / PLAYBOOK).read_text())
        tasks = {task["name"]: task for play in plays
                 for task in play.get("tasks", []) + play.get("pre_tasks", [])}
        tasks["confirm reachability"]["wait_for"]["port"] = listener.getsockname()[1]
        tasks["Look for onboard's firewall fragment"]["ansible.builtin.stat"]["path"] = str(base)
        tasks["install the SELinux policy the selinux role configures"]["when"] = False
        (self.repo / PLAYBOOK).parent.mkdir(parents=True)
        (self.repo / PLAYBOOK).write_text(yaml.safe_dump(plays, sort_keys=False))

        # Only the stubs are on roles_path, and every role is one.
        stubs = root / "stubs"
        for role in (role for play in plays for role in play.get("roles") or []):
            (stubs / role["role"] / "tasks").mkdir(parents=True)
            (stubs / role["role"] / "tasks/main.yml").write_text(
                RSYSLOG_STUB if role["role"] == "robertdebock.rsyslog" else STUB)
        config = (REPO / "ansible.cfg").read_text()
        for key, value in (("roles_path", stubs), ("fact_caching_connection", root / "facts")):
            config, count = re.subn(rf"(?m)^{key} = .*$", f"{key} = {value}", config)
            self.assertEqual(count, 1)
        (self.repo / "ansible.cfg").write_text(config)

        # promote_node.py writes the onboard entries, as onboarding does.
        self.script("new-inventory", str(self.client))
        (self.client / "raw/admitted.yml").write_text(yaml.safe_dump({"admitted": {"hosts": {
            name: {"ansible_host": address, "ansible_port": 22,
                   "raw_node_batch": "raw-1970-01-01-01"}
            for name, address in ADDRESS.items()}}}))
        key = root / "key"
        key.write_text("not used by the stand-in ssh\n")
        for name in ADDRESS:
            self.script("promote_node.py", "--inventory", str(self.client), "--from", "raw",
                        "--to", "onboard/dev", "--host", name, "--key-file", str(key),
                        "--no-commit")
        (self.client / "ssh/known_hosts").write_text(
            "".join(f"{name} ssh-ed25519 AAAA\n" for name in ADDRESS))

        (root / "bin").mkdir()
        for name, body in (("ssh", FAKE_SSH), ("sudo", FAKE_SUDO)):
            (root / "bin" / name).write_text(body)
            (root / "bin" / name).chmod(0o755)
        self.env = dict(os.environ, PATH=f"{root / 'bin'}{os.pathsep}{os.environ['PATH']}",
                        ANSIBLE_NOCOLOR="1", FAKE_LOG=str(self.log))
        for name in ("ANSIBLE_CONFIG", "ANSIBLE_ROLES_PATH"):
            self.env.pop(name, None)

    def script(self, name: str, *args: str) -> str:
        return subprocess.run([sys.executable, str(self.repo / "scripts" / name), *args],
                              capture_output=True, text=True, check=True).stdout

    def normalize(self, *extra, **env):
        args = self.script("inventory-args", str(self.client), "onboard/dev", "normalized/dev")
        return subprocess.run(
            ["ansible-playbook", *args.split(), PLAYBOOK,
             "-e", "ansible_python_interpreter=" + sys.executable, *extra],
            cwd=self.repo, env=dict(self.env, **env), capture_output=True, text=True)

    def connections(self, name: str) -> list[dict]:
        lines = self.log.read_text().splitlines() if self.log.exists() else []
        return [c for c in map(json.loads, lines) if c["host"] == ADDRESS[name]]

    def hosts(self, stage: str, group: str) -> dict:
        data = yaml.safe_load((self.client / stage / "hosts.yml").read_text())
        return data[group].get("hosts") or {}

    def assert_strict(self, name: str):
        connections = self.connections(name)
        self.assertTrue(any(c["become"] for c in connections))
        for opts in (c["opts"] for c in connections):
            self.assertEqual(opts["User"], "initial")
            self.assertEqual(opts["StrictHostKeyChecking"], "yes")
            self.assertEqual(opts["HostKeyAlias"], name)
            self.assertEqual(opts["UserKnownHostsFile"], str(self.client / "ssh/known_hosts"))
            self.assertEqual(opts["GlobalKnownHostsFile"], "/dev/null")
            self.assertEqual(opts["IdentitiesOnly"], "yes")

    def test_normalized_over_the_strict_connection_and_again(self):
        before = self.hosts("onboard/dev", "onboarded")
        self.assertIn("UserKnownHostsFile={{ uc_known_hosts_file }}",
                      before[ONE]["ansible_ssh_common_args"])
        # The second run reads the entries from normalized/dev/.
        for run in ("first", "again"):
            with self.subTest(run=run):
                self.log.unlink(missing_ok=True)
                result = self.normalize()
                self.assertEqual(result.returncode, 0,
                                 result.stdout[-4000:] + result.stderr[-2000:])
                for name in ADDRESS:
                    self.assert_strict(name)
                self.assertEqual(self.hosts("onboard/dev", "onboarded"), {})
                self.assertEqual(self.hosts("normalized/dev", "normalized"), before)

    def not_promoted_after_one_try(self, result):
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(len(self.connections(ONE)), 1, result.stdout[-3000:])
        self.assertIn(ONE, self.hosts("onboard/dev", "onboarded"))
        self.assertNotIn(ONE, self.hosts("normalized/dev", "normalized"))

    def test_a_refused_login_is_tried_once(self):
        self.not_promoted_after_one_try(
            self.normalize("-l", f"{ONE},localhost", FAKE_REFUSE=ADDRESS[ONE]))

    def test_a_host_key_not_in_known_hosts_is_tried_once(self):
        (self.client / "ssh/known_hosts").write_text(f"{TWO} ssh-ed25519 AAAA\n")
        self.not_promoted_after_one_try(self.normalize("-l", f"{ONE},localhost"))

    def test_check_mode_writes_nothing(self):
        before = self.hosts("onboard/dev", "onboarded")
        result = self.normalize("-l", f"{ONE},localhost", "--check", "--diff")
        self.assertEqual(result.returncode, 0, result.stdout[-4000:] + result.stderr[-2000:])
        self.assertEqual(self.hosts("onboard/dev", "onboarded"), before)
        self.assertEqual(self.hosts("normalized/dev", "normalized"), {})


if __name__ == "__main__":
    unittest.main()
