---
title: Normalize Admitted Nodes for uc-controller, Session
description: The session that ran 20_normalize.yml on a node that was admitted and then onboarded, what its check run, its real run and a read-only check afterwards showed, the rsyslog findings, and the follow-ups.
version: 0.1.0
status: provisional
date: 2026-12-01
language: en-CA
---

# Normalize Admitted Nodes for uc-controller, Session

## Abstract

`20_normalize.yml` normalized a node that was admitted and then onboarded, the Linux Mint 22.3 laptop of the onboard admitted nodes session. It was run once, and the laptop is now in its client inventory's `normalized/dev`. **Its connection needed no change.** Reading the roles first showed that `robertdebock.rsyslog`'s defaults would have set up forwarding of every log to a server nobody chose. That was fixed before the run. A read-only check afterwards confirmed that nothing is forwarded, and found that logs are duplicated, that some are not rotated, and that rsyslog now runs as root. The last is not expected to be new on Debian 13. The `20-normalize` fragment was not written, because the client's list of services is empty, so writing it on an admitted node is still untested.

The work is on the branch `feat/normalize-admitted-nodes`, for the operator to review and merge. In this record the node is `dev.example.org`, and its client inventory is `~/.private/uc/example-org/uc-inventory`. The full output of every run on it, and the script of the read-only check, are kept privately by the operator.

## What changed

| Commit | Change |
| :-- | :-- |
| `6188cc5` | `tests/test_normalize_playbook.py`, with no change to the playbook |
| `2d6889c` | `rsyslog_remotes: []`, in the new `inventory-defaults/normalized/group_vars/all.yml`. Step 2 used this commit |
| `1caccf0` | `rsyslog_filecreatemode: "0640"`, in the same file. Step 3 used this commit |

- **The connection.** During the run, `inventory_dir` is `onboard/<env>/`, which is as deep as `normalized/<env>/`. When the host joins `normalized`, `uc_known_hosts_file` still gives the client inventory's `ssh/known_hosts`. Onboarding's problem came from `raw/`, which is one level less deep. This was checked offline with the node's real inventory, before the host joined the group and after. The playbook tries no SSH login again. A reboot, if the hostname role asks for one, would reconnect until the node answers.
- **The test.** It runs the playbook offline, with stubs for the roles and stand-ins for `ssh` and `sudo`. It covers two nodes normalized together and then again, a refused login and an unknown host key each tried once, check mode, and the two rsyslog values. With a wrong known hosts path, in a scratch copy, the main test fails.
- **The defaults.** Both apply to every client. A client with a log server sets its own `rsyslog_remotes`.

At `1caccf0`, all 127 tests passed with none skipped, the converge boundary check passed, and every playbook passed `--syntax-check`.

## What the runs showed

Each run was limited to the node and `localhost`, and made once. Before each, a local signing test with the batch key passed.

### Step 2, the check run

`--check --diff` exited 2: `ok=44 changed=4 failed=1 unreachable=0`. The strict connection and sudo without a password both worked. It stopped at `robertdebock.auditd`, `Could not find the requested service auditd`, because check mode had not installed the package. sysctl, hostname, rsyslog and foomuuri were not reached. It made no configuration changes to the node, and did not change the client inventory.

### Step 3, the real run

With `--diff`, it took 36 seconds and exited 0: `ok=101 changed=9 failed=0 unreachable=0`. There was no reboot.

| Part | Result |
| :-- | :-- |
| auditd | Installed. `auditd.conf` replaced and `custom.rules` written. Three handlers generated the rules, loaded them and restarted the service |
| sysctl | No change: `sysctl_items` is not set |
| hostname | No change |
| rsyslog | `/etc/rsyslog.conf` replaced, and the service restarted by its handler. The new file forwards nothing |
| foomuuri | No change. `20-normalize` is absent, because `firewall_normalize_services` is empty |
| Promotion | The entry moved from `onboard/dev` to `normalized/dev`, identical to before |

Loaded from `normalized/dev` alone, offline, the entry gives `initial`, strict host key checking and the client inventory's own `ssh/known_hosts`. The operator then committed the move in the client inventory.

### The read-only check

A script ran once as root, over one login, about 12 minutes after the run. It was first tried on the controller, which fixed how it would have reported log rotation if it could not read it. It printed statuses, modes and counts, and no log messages. It exited 0.

- `auditd`, `rsyslog`, `foomuuri` and `ssh` are active and enabled, and have not been restarted by systemd.
- Auditing is on, with a limit of 60 messages per second, no lost messages, and no rules. The journal has two entries from auditd at warning or worse since the run. The options `disp_qos` and `dispatcher` each appear once in auditd's journal. The messages were not read, so the link between them is likely and not proven.
- `rsyslogd -N1` accepts the configuration. Its journal has no entries at warning or worse, but holds the error codes 0 and 2040, once each. The messages with them were not read.

## The rsyslog findings

The role's template is the same on every distribution. What it replaces is not, so the findings are given for each. **Mint** is what was confirmed on the laptop. **Debian 13** is read from its `rsyslog` package, 8.2504.0-1+deb13u2, with its checksum verified, and not checked on a node.

| Finding | Mint, confirmed | Debian 13, from its package |
| :-- | :-- | :-- |
| Forwarding to `logging.server.net` | Fixed before the run. No active rule, and `rsyslogd` has no network sockets | The role's default was used on `dev-example-net`, a Debian 13 container, on 2026-11-27: see below |
| Duplicates within a file | Yes. The check's own login is in the journal once, and twice in each of `auth.log` and `messages` | Expected: the template loads both `imuxsock` and `imjournal`, and the package has `imjournal` |
| Duplicates between files | Yes, the same login is in both files. `50-default.conf` is still included, beside the role's rules | Not from the package: its rules are in `rsyslog.conf` itself. Replacing that file instead stops writing `syslog`, `auth.log`, `kern.log` and the others it names, unless something in `rsyslog.d` writes them |
| No rotation | `messages`, `secure`, `maillog`, `cron` and `spooler` are in no logrotate rule. `maillog` and `spooler` do not exist yet. `boot.log` is rotated | Expected: the package's rule names none of those five. Other packages' rules were not read |
| rsyslog runs as root | Yes. The packaged file switched to the `syslog` user, and the role's file does not | Not a change: the packaged file has no such switch, so rsyslog already runs as root |
| Owner of new files | `root:root` at 0640, so the `adm` group cannot read them. Existing files are still `syslog:adm` | Expected to change from `root:adm` to `root:root`: the template sets no group |

More about these:

- **What the forwarding was.** `rsyslog_remotes` defaults to the role's example, `*.*` to `logging.server.net`, port 514, over unencrypted TCP. The template writes it as a live rule, and nothing in the repository set another value. The logs of 2026-11-27 show the role validating that default on `dev-example-net`, and then changing `/etc/rsyslog.conf`. That node was made to be thrown away. Its file was not read, and whether the server exists or received anything was not checked. Any node normalized before `2d6889c` needs checking.
- **Duplicates.** The likely cause within a file is that each message arrives through both the log socket and the journal. Neither module was turned off to prove it.
- **Size.** `messages` had 18506 lines, about 2 MB, about 12 minutes after the run. 16073 of the lines were distinct. Repeated lines can be genuine, so the login is the evidence of duplicates, not these totals. rsyslog may have read older journal entries in when it first loaded `imjournal`. This was not checked.
- **SSH logins are in `messages`.** The login is not in `secure`. The role's rules send `authpriv` there, and leave `auth` in `messages`. The mode 0640 matters for both files. The comment on that default said `secure` only, and is corrected with this report.

## Not checked

- Which facilities other than SSH's login messages go to which file, and whether anything that reads the old files is affected.
- The messages behind auditd's two warnings and rsyslog's two codes.
- `/etc/rsyslog.conf` on any node normalized earlier.
- Any of the Debian 13 column on a node.
- A second normalize of this node, for whether it changes anything.
- A reboot after normalizing.

## Left for specialize, and for the users and initial

- **Specialize** has not been run on an admitted node, and neither has writing `30-specialize`. `NOPASSWD` hardening belongs there, for server groups.
- **The automation and administrator users** are still to be created. The connection then moves to the automation user, and `initial` is removed.
- **Until then**, `initial` keeps its `NOPASSWD: ALL` rule, which this run used. Removing it also removes the batch password.

## Follow-ups

1. **rsyslog's configuration.** Decide what the role should manage, on servers and desktops, without editing the installed role. It is an item of its own in the ROADMAP, Settle what rsyslog writes, under Roles.
2. **Nodes normalized earlier.** Look for the forwarding rule in `/etc/rsyslog.conf` on every node normalized before `2d6889c`, `dev-example-net` included if it still exists. A node keeps the rule until it is normalized again. If one has it, find out whether its logs could have left.
3. **`20-normalize` on an admitted node is untested.** This run only confirmed that an empty list leaves it absent. Test writing it with a client whose list has a service, and check that SSH still works. The ROADMAP's Try the later fragments on an admitted node is updated.
4. **Check the other role defaults.** The forwarding was an example left as a default. Read the defaults of every other role for values like it, above all hosts and addresses.
5. **auditd.** It adds no audit rules, so decide which are wanted. Read its two warnings, and see whether the options the role writes, such as `dispatcher` and `disp_qos`, suit the installed version. The role also stops a first `--check` run.
6. **The inventory header.** `promote_node.py` dropped the comment header of `normalized/<env>/hosts.yml`, as it does for `onboard/<env>/hosts.yml`.
7. **The kickoff** is not in this branch.

## Changelog

| Version | Date | Change |
| :-- | :-- | :-- |
| 0.1.0 | 2026-12-01 | First version, after step 3 and the read-only check |
