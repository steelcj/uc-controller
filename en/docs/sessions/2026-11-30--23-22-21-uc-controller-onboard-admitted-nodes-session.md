---
title: Onboard Admitted Nodes for uc-controller, Session
description: The session that made 10_onboard.yml onboard nodes admitted by 05_admit.yml, what its check run and its two real runs on a Linux Mint 22.3 laptop showed, the one known exception, and the follow-ups.
version: 0.1.3
status: provisional
date: 2026-12-01
language: en-CA
---

# Onboard Admitted Nodes for uc-controller, Session

## Abstract

`10_onboard.yml` now onboards nodes admitted by `05_admit.yml`. It was run twice on a real node, a Linux Mint 22.3 laptop that uc-node built on its ssh platform. Both runs succeeded, and the laptop is in its client inventory's `onboard/dev` stage. **Step 4, onboarding it a second time, passed with one known exception**: on Mint, the locale task changes after every reboot, because of a systemd symlink. Package updates, and the reboot they caused, also counted as changes. The work is on the branch `feat/onboard-admitted-nodes`, for the operator to review and merge.

In this record the node is `dev.example.org`, its client inventory is `~/.private/uc/example-org/uc-inventory`, and its batch is `raw-YYYY-MM-DD-NN`. The full output of every run, and the step 4 commands with their real values, are kept privately by the operator.

## Contents

- [What changed](#what-changed)
- [What the runs showed](#what-the-runs-showed)
- [Not checked](#not-checked)
- [Step 4, the second onboarding](#step-4-the-second-onboarding)
- [Left for normalize](#left-for-normalize)
- [Follow-ups](#follow-ups)
- [Changelog](#changelog)

## What changed

| Commit | Change |
| :-- | :-- |
| `100924f` | `10_onboard.yml` onboards the `admitted` group, with `tests/test_onboard_playbook.py` |
| `349b1c7` | The README, the changelog and the admit and onboard guide follow |
| `84dc3da` | The openssh service name, and `users_cron_allow: false`. Steps 2 and 3 used this commit |
| `a529858` | The changelog lists what onboarding now applies to admitted nodes |

For an admitted node:

- **The same roles run**, as root, through the batch password. No path skips a role.
- **Strict host key checking holds throughout.** Removing `:!admitted` alone would have broken it. `uc_known_hosts_file` is built from `inventory_dir`, which stays `raw/` for the whole run. Once the host joins `onboarded`, that group's value applies, which expects `onboard/<env>/`, one level deeper, and so gives a path outside the client inventory. The playbook resolves the SSH arguments before the host joins and sets them on the host. `promote_node.py` writes them unresolved, which is right once the host is in `onboard/<env>/hosts.yml`.
- **The switch to SSH leaves it out.** It is already reached as `initial`. The switch would replace its strict arguments, and its address with that of the default route, which may be another interface.
- **The playbook's own login checks try once.** The last is a new connection, not the shared one opened before sshd was configured. A node that refuses it is not promoted. The wait after the update role's reboot is the exception: `ansible.builtin.reboot` reconnects until the node answers. The operator chose to keep that reboot.

Nodes reached as root keep their connection behaviour. The two settings in `84dc3da` apply to every node that is onboarded:

- `openssh_service` is `ssh` on the Debian family, as in uc-node. It is set on the role entry, because the role's own vars win over the inventory.
- `users_cron_allow` is `false`, as in uc-node. The role then removes `/etc/cron.allow` if it exists, rather than leaving it alone.

The tests replace every role with a stub, and use a stand-in `ssh` and a `sudo` that never becomes root. Removing the main safeguards one at a time, in a scratch copy, made them fail. At `84dc3da`, all 123 tests passed with none skipped, the converge boundary check passed, and every playbook passed `--syntax-check`.

## What the runs showed

### Step 2, the check run

`--check --diff`, limited to the node and `localhost`, exited 2: `ok=73 changed=14 failed=1 unreachable=0`. The strict connection and become with the batch password both worked. It stopped at `robertdebock.ntp`, `Could not find the requested service ntp`, because check mode had not installed the package. openssh, fail2ban, foomuuri and users were not reached. It made no configuration changes to the node.

### Step 3, the real run

Run once, without `--check`, in just under three minutes. It exited 0: `ok=198 changed=28 failed=0 unreachable=0`.

- The update role upgraded packages. Its reboot ran when the openssh role flushed the handlers, before fail2ban, foomuuri and users, and took 25 seconds.
- The `ntp` and `ssh` services were found and restarted.
- foomuuri replaced `10-base` and reloaded. The one login over a new connection came after that and succeeded, and so did sudo.
- The users role changed `initial` and wrote its sudo rule. Its key was already there. `/etc/cron.allow` did not exist.
- The host moved from `raw/admitted.yml` to `onboard/dev/hosts.yml`, with its address, port, user, key file and strict host key settings. An offline check resolved its arguments to the client inventory's own `ssh/known_hosts`, and `check_inventory.py` passed. Only this promotion was then committed in the client inventory.

## Not checked

- The cause of the locale change, on the node itself: see step 4.
- That `initial`'s batch password still works. The role was given no password to set, but `initial` now has `NOPASSWD`, so the final sudo check does not test it.
- That the clock synchronizes under `ntpsec`.
- What the firewall blocks. Only SSH through it was shown to work.
- Whether automatic upgrades are on. The packages say they are by default: see the follow-ups.

## Step 4, the second onboarding

Run on 2026-12-01, at `61c05b8`. **Passed, with one known exception**: the locale task, below. Running `10_onboard.yml` again by itself would not have touched the node, which was no longer in `raw`, so it was demoted, admitted again and onboarded again:

```sh
inv=~/.private/uc/example-org/uc-inventory
batch=raw-YYYY-MM-DD-NN
export UC_CONTROLLER="$PWD"

# 1. Nothing may be uncommitted in the client inventory
git -C "$inv" status --short

# 2. Demote: inventory only, and the script makes its own commit
python3 scripts/demote_node.py --inventory "$inv" \
  --from onboard/dev --to raw --host dev.example.org

# 3. Admit again: contacts the node. It must be the batch's only candidate,
#    since every candidate of the batch is contacted. Review, then commit.
ansible-playbook $(scripts/inventory-args "$inv" raw onboard/dev) \
  ingress/playbooks/05_admit.yml \
  -e admit_from_candidates=true -e admit_batch_id="$batch"
git -C "$inv" diff
git -C "$inv" add raw/admitted.yml ssh/known_hosts
git -C "$inv" commit -m "Admit dev.example.org again, to test onboarding twice"

# 4. Onboard again: contacts the node. Review, then commit.
ansible-playbook $(scripts/inventory-args "$inv" raw onboard/dev) \
  ingress/playbooks/10_onboard.yml -l dev.example.org,localhost
git -C "$inv" diff
git -C "$inv" add raw/admitted.yml onboard/dev/hosts.yml
git -C "$inv" commit -m "Onboard dev.example.org again"
```

Before the last commit, set `UC_CONTROLLER` as above in the same shell: the client inventory's pre-commit hook needs it.

**Admission took two attempts.**

- The first ran once, at 08:50. SSH as `initial` was refused, and the node was reported as `not-contract`. Nothing was written to the client inventory, yet the playbook exited 0. It was not retried at once.
- A local signing test on the controller then failed with `agent refused operation`: the agent listed the batch key but would not sign with it. The first attempt had checked only that the key was listed. That run kept only SSH's last error line, so the agent's refusal is the likely cause and not a proven one.
- With the operator's go-ahead, the signing test was repeated and passed, and admission ran once more, at 08:52. The node was admitted as new. Only `raw_node_admitted` differed from the first admission, and `ssh/known_hosts` did not change.

**The onboarding** ran once, from 08:53 to 09:00, after another signing test passed. It exited 0: `ok=192 changed=5 failed=0 unreachable=0`. The last login, over a new connection, and sudo both succeeded.

| Change | Reason |
| :-- | :-- |
| The promotion, written on the workstation | Always reports a change |
| Package upgrades | New updates. The log does not list them |
| The update role's reboot, 24 seconds | The upgrades |
| `robertdebock.locale`, `Configure locale.conf` | The known exception |
| `robertdebock.locale`, `Localectl set-locale` | The handler of the task above |

The openssh, fail2ban, foomuuri and users tasks reported no change. The bootstrap package task took 4 minutes 49 seconds. Its first refresh of the package lists failed on a file of unexpected size from the Ubuntu archive, and it succeeded after a retry. The log does not show how much of that time the failure cost.

In `onboard/dev/hosts.yml`, only `raw_node_admitted` differs from step 3. The promotion is committed in the client inventory.

### The known exception: locale

On Mint, the locale task changes after every reboot, because of a systemd symlink:

1. `/usr/lib/tmpfiles.d/debian.conf` has the rule `L+ /etc/default/locale - - - - ../locale.conf`, which makes that path a symlink to `/etc/locale.conf` at each boot.
2. `robertdebock.locale` writes its template to `/etc/default/locale`. Ansible replaces the symlink with a regular file, and reports a change.
3. The next boot makes the symlink again, so the next onboarding changes it again.

The handler's `update-locale` writes to `/etc/locale.conf` by default, so the language setting probably survives a reboot.

The cause was reproduced on the controller, which also runs Linux Mint 22.3, in a scratch directory, with the role's own template and the systemd rule above. `systemd-tmpfiles --create --root=<scratch>` stood in for each boot:

| Step | Template task | `/etc/default/locale` |
| :-- | :-- | :-- |
| First boot | | Symlink |
| First onboarding | changed | Regular file |
| Again, without a boot | ok | Regular file |
| Second boot, no package updates | | Symlink |
| Onboarding after it | changed | Regular file |
| Again, without a boot | ok | Regular file |

Between the two boots, `update-locale` was run on the scratch `/etc/locale.conf`. It set `LANG`, and the symlink gave that value after the second boot.

This shows that the mechanism works as described, not that it is what happened on the node, where neither the rule nor the symlink was checked. A whole onboarding after a reboot with no package updates was not run on it.

**Debian 13 is probably affected too.** The Incus container `dev-example-org` has the same rule and symlink. `10_onboard.yml` was run on it once, with the code of `0d56301` and a scratch copy of its client inventory. `Configure locale.conf` reported a change, the run rebooted the container after its updates, and afterwards `/etc/default/locale` was a symlink again. The run then failed at the users role, for another reason: see follow-up 12. The onboardings meant to follow it, one of them straight after a restart, were not run. The container was restored to a snapshot taken before the test, and stopped. Its real client inventory was not changed.

## Left for normalize

Normalize has not been run on this node. These are the ROADMAP's items, unchanged by this work:

- Create the automation and administrator users, switch to the automation user, then remove `initial`. That removes the batch password too. Until then, `initial` keeps it.
- Settle `initial`'s `NOPASSWD: ALL`, when `initial` is removed.

OE-ACC-03 is to be retired in uc-contracts, as separate work.

## Follow-ups

1. **A server baseline on desktops.** Onboarding applies a server baseline (umask, locale, `ntpsec`, cron, `unattended-upgrades`) to desktops too. Desktops may need their own onboard baseline options, like the `NOPASSWD` question. The changelog gives the effect of each, and of the Foomuuri firewall.
   - **Locale, step 4's known exception.** On Mint, `robertdebock.locale` changes `/etc/default/locale` after every reboot, because systemd makes it a symlink to `/etc/locale.conf` again. Decide how desktops set their locale, for example by writing `/etc/locale.conf`, without editing the installed role. The cause is reproduced on the controller. Check on the node that it has the systemd rule and the symlink first. Debian 13 has both, so this is probably not only a desktop question. Test whole onboardings on a new node with a new key, with and without a restart between them.
2. **Automatic upgrades.** The auto_update role's `10periodic` sets `APT::Periodic::Unattended-Upgrade "0"`. The package's own `20auto-upgrades` is read later and sets `"1"` by default, so the role's value probably has no effect. Check with `apt-config dump APT::Periodic` on the node, then decide which is wanted.
3. **The ntp role, left as it is.** It replaces `systemd-timesyncd` with `ntpsec` and writes `/etc/ntp.conf`, but Ubuntu 24.04's `ntpsec` reads `/etc/ntpsec/ntp.conf`, or one made from DHCP. The role's configuration has no effect. The service name it manages, `ntp`, is an alias that exists only while `ntpsec.service` is enabled. The role also stops a first `--check` run.
4. **The onboarded guard, left as it is.** The probe in `10_onboard.yml` that skips a node already onboarded is commented out, so the guard never runs. Turned back on as written, it would skip every admitted node, since each already has `initial`. Remove it, or replace it with another test.
5. **The reboot.** A failure after the upgrades and before the handlers run loses the reboot, and a rerun with nothing left to upgrade does not ask for it again. The reboot also reconnects repeatedly, against the rule of never retrying a login on an admitted node. Look at both again before onboarding a node with OpenSSH 10.
6. **The inventory header.** `promote_node.py` drops the comment header of `onboard/<env>/hosts.yml` when it writes the file. It did so before this work.
7. **The ROADMAP.** Done: its Onboard admitted nodes item is closed, by removing it, now that step 4 has passed. What it recorded that is still open has its own items: Replace dev.example.org with a new node, and Try the later fragments on an admitted node.
8. **The kickoff.** It is not in this branch. It names a real node, address and client, so replace those with safe values before committing it.
9. **Admission exits 0 on `not-contract`.** A candidate of the batch, from `candidates/`, that cannot be admitted should fail the run. Its exit code alone reads as success.
10. **Admission hides SSH's errors.** It reports only the last line SSH wrote, which hides an earlier line such as `agent refused operation`. Report them all.
11. **Test the key before connecting.** A key that the agent lists may still not sign. Test it locally, with `ssh-keygen -Y sign`, before a login that is tried only once.
12. **Check public keys before onboarding.** In example-org's client inventory, the key in `onboard_initial_authorized_keys` for `onboard/dev` starts with `sh-ed25519`, not `ssh-ed25519`. Nothing refused it until the users role, after the updates, the reboot and the firewall. Have `check_inventory.py` or the start of `10_onboard.yml` refuse a key that `ssh-keygen -l` cannot read. The inventory is left as it is: the operator thinks the key is deprecated, so a new node would have a new key.

## Changelog

| Version | Date | Change |
| :-- | :-- | :-- |
| 0.1.3 | 2026-12-01 | One onboarding on a Debian 13 container, which failed at a mistyped public key. Debian 13 is probably affected by the locale change too. Follow-up 12 added |
| 0.1.2 | 2026-12-01 | The cause of the locale change, reproduced on the controller. What was still open in the closed ROADMAP item has its own items |
| 0.1.1 | 2026-12-01 | Step 4 passed, with the locale task as a known exception. Follow-ups 9 to 11 added, and 7 done |
| 0.1.0 | 2026-11-30 | First version, after step 3. Step 4 has not been run |
