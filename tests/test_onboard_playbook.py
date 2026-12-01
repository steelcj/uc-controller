"""End-to-end test of ingress/playbooks/10_onboard.yml's connections, offline.

Covers how admitted nodes are reached, beside a discovered node reached as
root: the user, address, host key settings and become of every connection,
that a refused login is tried once, and what is written into the client
inventory. Two admitted nodes run together, so one's HostKeyAlias cannot
pass for the other's.

Works in a temporary copy of the repository with a new client inventory.
Stand-in ssh and sudo programs are first on PATH. The stand-in ssh logs each
connection, checks host keys as ssh does, by whether the known hosts file
names the host, and runs the command on this machine, as the user running
the tests. So no real role may run: every role the playbook names is
replaced by a stub, the only roles on the copy's roles_path, and the stubs
run only printenv, assert, set_fact and wait_for_connection. The stand-in sudo checks the password it is given
and never becomes root. What the real roles do is tested on a node.

Needs ansible-playbook on PATH; skipped otherwise. Linux and macOS.

    python3 tests/run_tests.py
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import yaml

REPO = Path(__file__).resolve().parent.parent
PLAYBOOK = "ingress/playbooks/10_onboard.yml"
BATCH = "raw-1970-01-01-01"
PASSWORD = "tannery unbiased pebble canopy mullets gutter 4"   # made up for this test
ONE, TWO, ROOT = "dev.example.org", "stage.example.org", "disc-203-0-113-30"
ADDRESS = {ONE: "203.0.113.10", TWO: "203.0.113.20", ROOT: "203.0.113.30"}
# The default route address every node's facts report: never an admitted one.
FACT_ADDRESS = "198.51.100.77"

FAKE_SSH = r'''#!/usr/bin/env python3
"""Stand-in ssh: logs the connection, checks host keys, runs the command here."""
import json, os, subprocess, sys

VALUE_FLAGS = set("bcDEeFIiJLlmOoPpQRSWw")
args, opts, rest = sys.argv[1:], {}, []
i = 0
while i < len(args):
    a = args[i]
    if not rest and a.startswith("-") and len(a) == 2 and a[1] in VALUE_FLAGS:
        if a == "-o":
            k, _, v = args[i + 1].partition("=")
            opts.setdefault(k, v.strip('"'))
        i += 2
    elif not rest and a.startswith("-"):
        i += 1
    else:
        rest.append(a)
        i += 1
host, command = rest[0], " ".join(rest[1:])
with open(os.environ["FAKE_LOG"], "a") as log:
    log.write(json.dumps({"host": host, "opts": opts, "become": "BECOME-SUCCESS-" in command}) + "\n")

if opts.get("StrictHostKeyChecking") == "yes":
    known = opts.get("UserKnownHostsFile", "")
    lines = open(known).read().splitlines() if os.path.exists(known) else []
    if opts.get("HostKeyAlias", host) not in [l.split()[0] for l in lines if l.split()]:
        sys.stderr.write("Host key verification failed.\n"); sys.exit(255)
if host in os.environ.get("FAKE_REFUSE", "").split(","):
    sys.stderr.write("Permission denied (publickey).\n"); sys.exit(255)
if opts.get("ControlPath") == "none" and host in os.environ.get("FAKE_REFUSE_NEW", "").split(","):
    sys.stderr.write("Permission denied (publickey).\n"); sys.exit(255)
sys.exit(subprocess.run(["/bin/sh", "-c", command],
                        env=dict(os.environ, FAKE_HOST=host)).returncode)
'''

FAKE_SUDO = r'''#!/usr/bin/env python3
"""Stand-in sudo: -n for the node reached by its facts' address, as NOPASSWD
gives, and the batch password for any other. Never becomes root."""
import os, sys

args, prompt, i = sys.argv[1:], None, 0
while args[i].startswith("-"):
    if args[i] == "-p":
        prompt = args[i + 1]
    i += 2 if args[i] in ("-p", "-u") else 1
if os.environ["FAKE_HOST"] != os.environ["FAKE_NOPASSWD_HOST"]:
    if prompt is None:
        sys.stderr.write("sudo: a password is required\n"); sys.exit(1)
    sys.stderr.write(prompt); sys.stderr.flush()
    line = b""
    while not line.endswith(b"\n"):     # one byte at a time: the module follows
        byte = os.read(0, 1)
        if not byte:
            break
        line += byte
    if line.decode().rstrip("\r\n") != os.environ["FAKE_PASSWORD"]:
        sys.stderr.write("Sorry, try again.\n"); sys.exit(1)
os.environ["FAKE_BECAME"] = "yes"
os.execvp(args[i], args[i:])
'''

STUB = f"""---
- name: Run a command as the play would
  ansible.builtin.command: printenv FAKE_BECAME
  register: stub_became
  changed_when: false
  failed_when: false
  check_mode: false
- name: Require become on admitted nodes, and only there
  ansible.builtin.assert:
    that: (stub_became.stdout == 'yes') == ('admitted' in group_names)
- name: Report another default route address
  ansible.builtin.set_fact:
    ansible_default_ipv4:
      address: {FACT_ADDRESS}
"""

# As robertdebock.bootstrap does: wait_for_connection first, which retries,
# without become, and bootstrap_become for installing packages.
BOOTSTRAP_STUB = """---
- name: Test connection
  ansible.builtin.wait_for_connection:
    timeout: 3
  become: false
- name: Require bootstrap_become on admitted nodes, and only there
  ansible.builtin.assert:
    that:
      - bootstrap_become is boolean
      - bootstrap_become == ('admitted' in group_names)
""" + STUB.removeprefix("---\n")


@unittest.skipUnless(shutil.which("ansible-playbook"), "Ansible not on PATH")
@unittest.skipUnless(os.name == "posix", "Ansible runs on Linux and macOS")
class OnboardPlaybook(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name).resolve()
        self.repo, self.client, self.log = root / "repo", root / "example.org", root / "ssh.log"
        for item in ("scripts", "shared", "inventory-defaults", "inventory-template"):
            shutil.copytree(REPO / item, self.repo / item)
        (self.repo / PLAYBOOK).parent.mkdir(parents=True)
        shutil.copy2(REPO / PLAYBOOK, self.repo / PLAYBOOK)

        # Only the stubs are on roles_path, and every role is one.
        stubs = root / "stubs"
        config, count = re.subn(r"(?m)^roles_path = .*$", f"roles_path = {stubs}",
                                (REPO / "ansible.cfg").read_text())
        self.assertEqual(count, 1)
        config, count = re.subn(r"(?m)^fact_caching_connection = .*$",
                                f"fact_caching_connection = {root / 'facts'}", config)
        self.assertEqual(count, 1)
        (self.repo / "ansible.cfg").write_text(config)
        for play in yaml.safe_load((REPO / PLAYBOOK).read_text()):
            for role in play.get("roles") or []:
                tasks = stubs / role["role"] / "tasks"
                tasks.mkdir(parents=True)
                (tasks / "main.yml").write_text(
                    BOOTSTRAP_STUB if role["role"] == "robertdebock.bootstrap" else STUB)

        subprocess.run([sys.executable, str(self.repo / "scripts/new-inventory"), str(self.client)],
                       check=True, capture_output=True)
        (self.client / "raw/incus.yml").unlink()
        self.write("raw/admitted.yml", {"admitted": {"hosts": {
            name: {"ansible_host": ADDRESS[name], "ansible_port": 22, "raw_node_batch": BATCH}
            for name in (ONE, TWO)}}})
        self.write("raw/discovered.yml", {"discovered": {"hosts": {
            ROOT: {"ansible_host": ADDRESS[ROOT]}}}})
        (self.client / "ssh/known_hosts").write_text(
            f"{ONE} ssh-ed25519 AAAA\n{TWO} ssh-ed25519 AAAA\n")

        secrets = root / "secrets"
        (secrets / "batches").mkdir(parents=True)
        secrets.chmod(0o700)
        (secrets / "batches").chmod(0o700)
        batch = secrets / "batches" / f"{BATCH}.yml"
        batch.write_text(yaml.safe_dump({"initial_password": PASSWORD}))
        batch.chmod(0o600)
        key = root / "key"
        key.write_text("not used by the stand-in ssh\n")
        self.key = str(key)

        (root / "bin").mkdir()
        for name, body in (("ssh", FAKE_SSH), ("sudo", FAKE_SUDO)):
            path = root / "bin" / name
            path.write_text(body)
            path.chmod(0o755)
        self.env = dict(os.environ, PATH=f"{root / 'bin'}{os.pathsep}{os.environ['PATH']}",
                        UC_SECRETS_DIR=str(secrets), ANSIBLE_NOCOLOR="1", FAKE_LOG=str(self.log),
                        FAKE_PASSWORD=PASSWORD, FAKE_NOPASSWD_HOST=FACT_ADDRESS)
        for name in ("ANSIBLE_CONFIG", "ANSIBLE_ROLES_PATH"):
            self.env.pop(name, None)

    def write(self, relative: str, data: dict):
        (self.client / relative).write_text(yaml.safe_dump(data, sort_keys=False))

    def onboard(self, *extra, **env):
        args = subprocess.run([sys.executable, str(self.repo / "scripts/inventory-args"),
                               str(self.client), "raw", "onboard/dev"],
                              capture_output=True, text=True, check=True).stdout.split()
        result = subprocess.run(
            ["ansible-playbook", *args, PLAYBOOK, "-e", f"onboard_ssh_private_key_file={self.key}",
             "-e", "ansible_python_interpreter=" + sys.executable, *extra],
            cwd=self.repo, env=dict(self.env, **env), capture_output=True, text=True)
        self.assertNotIn(PASSWORD, result.stdout + result.stderr)
        return result

    def connections(self, address: str) -> list[dict]:
        lines = self.log.read_text().splitlines() if self.log.exists() else []
        return [c for c in map(json.loads, lines) if c["host"] == address]

    def hosts(self, relative: str, group: str) -> dict:
        data = yaml.safe_load((self.client / relative).read_text())
        return data[group].get("hosts") or {}

    def test_admitted_nodes_are_onboarded_over_their_strict_connection(self):
        result = self.onboard()
        self.assertEqual(result.returncode, 0, result.stdout[-4000:] + result.stderr[-2000:])

        for name in (ONE, TWO):
            connections = self.connections(ADDRESS[name])
            self.assertTrue(any(c["become"] for c in connections))
            for opts in (c["opts"] for c in connections):
                self.assertEqual(opts["User"], "initial")
                self.assertEqual(opts["StrictHostKeyChecking"], "yes")
                self.assertEqual(opts["HostKeyAlias"], name)
                self.assertEqual(opts["UserKnownHostsFile"], str(self.client / "ssh/known_hosts"))
                self.assertEqual(opts["GlobalKnownHostsFile"], "/dev/null")
                self.assertEqual(opts["IdentitiesOnly"], "yes")
            # The login that confirms the node shares no earlier connection.
            self.assertEqual(sum(c["opts"].get("ControlPath") == "none" for c in connections), 1)

        # Written to the onboard stage at the admitted address, with the
        # strict settings unresolved, and gone from raw.
        self.assertEqual(self.hosts("raw/admitted.yml", "admitted"), {})
        onboarded = self.hosts("onboard/dev/hosts.yml", "onboarded")
        for name in (ONE, TWO):
            entry = onboarded[name]
            self.assertEqual(entry["ansible_host"], ADDRESS[name])
            self.assertEqual(entry["ansible_user"], "initial")
            self.assertEqual(entry["ansible_ssh_private_key_file"], self.key)
            self.assertIs(entry["ansible_ssh_host_key_checking"], True)
            self.assertIn("HostKeyAlias={{ inventory_hostname }}", entry["ansible_ssh_common_args"])
            self.assertIn("UserKnownHostsFile={{ uc_known_hosts_file }}", entry["ansible_ssh_common_args"])

        # The node reached as root: no become, then SSH as initial at the
        # facts' address, with the arguments and host key checking as before.
        first = self.connections(ADDRESS[ROOT])
        self.assertTrue(first)
        for connection in first:
            self.assertEqual(connection["opts"]["User"], "root")
            self.assertFalse(connection["become"])
        later = self.connections(FACT_ADDRESS)
        self.assertTrue(any(c["become"] for c in later))
        for opts in (c["opts"] for c in later):
            self.assertEqual(opts["User"], "initial")
            self.assertEqual(opts["StrictHostKeyChecking"], "no")
            self.assertNotIn("HostKeyAlias", opts)
        self.assertEqual(onboarded[ROOT]["ansible_host"], FACT_ADDRESS)
        self.assertEqual(onboarded[ROOT]["ansible_ssh_common_args"], "-o IdentitiesOnly=yes")

    def refused_once(self, result, refused: int):
        self.assertNotEqual(result.returncode, 0)
        self.assertEqual(refused, 1, result.stdout[-3000:])
        self.assertIn(ONE, self.hosts("raw/admitted.yml", "admitted"))
        self.assertNotIn(ONE, self.hosts("onboard/dev/hosts.yml", "onboarded"))

    def test_a_refused_login_is_tried_once(self):
        for extra in ((), ("--check",)):
            with self.subTest(extra=extra):
                self.log.unlink(missing_ok=True)
                result = self.onboard("-l", f"{ONE},localhost", *extra, FAKE_REFUSE=ADDRESS[ONE])
                self.refused_once(result, len(self.connections(ADDRESS[ONE])))

    def test_a_host_key_not_in_known_hosts_is_tried_once(self):
        (self.client / "ssh/known_hosts").write_text(f"{TWO} ssh-ed25519 AAAA\n")
        result = self.onboard("-l", f"{ONE},localhost")
        self.refused_once(result, len(self.connections(ADDRESS[ONE])))

    def test_a_node_that_refuses_a_new_login_afterwards_is_not_promoted(self):
        result = self.onboard("-l", f"{ONE},localhost", FAKE_REFUSE_NEW=ADDRESS[ONE])
        connections = self.connections(ADDRESS[ONE])
        self.refused_once(result, sum(c["opts"].get("ControlPath") == "none" for c in connections))
        self.assertEqual(connections[-1]["opts"].get("ControlPath"), "none")

    def test_check_mode_writes_nothing(self):
        result = self.onboard("-l", f"{ONE},localhost", "--check", "--diff")
        self.assertEqual(result.returncode, 0, result.stdout[-4000:] + result.stderr[-2000:])
        self.assertIn(ONE, self.hosts("raw/admitted.yml", "admitted"))
        self.assertEqual(self.hosts("onboard/dev/hosts.yml", "onboarded"), {})


if __name__ == "__main__":
    unittest.main()
