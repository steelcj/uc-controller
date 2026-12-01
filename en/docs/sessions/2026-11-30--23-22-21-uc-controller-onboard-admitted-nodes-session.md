---
title: Onboard Admitted Nodes for uc-controller, Session
description: The session that made 10_onboard.yml onboard nodes admitted by 05_admit.yml, what its check run and its real run on a Linux Mint 22.3 laptop showed, the second run still to do, and the follow-ups.
version: 0.1.0
status: provisional
date: 2026-11-30
language: en-CA
---

# Onboard Admitted Nodes for uc-controller, Session

## Abstract

`10_onboard.yml` now onboards nodes admitted by `05_admit.yml`. It was run once on a real node, a Linux Mint 22.3 laptop that uc-node built on its ssh platform. The run succeeded, and the laptop is in its client inventory's `onboard/dev` stage. **Step 4, onboarding it a second time, has not been run**, so it is not yet shown that a second run changes nothing. The work is on the branch `feat/onboard-admitted-nodes`, not pushed or merged.

In this record the node is `dev.example.org`, its client inventory is `~/.private/uc/example-org/uc-inventory`, and its batch is `raw-YYYY-MM-DD-NN`. The full output of both runs, and the step 4 commands with their real values, are kept privately by the operator.

## Contents

- [What changed](#what-changed)
- [What the runs showed](#what-the-runs-showed)
- [Not checked](#not-checked)
- [Step 4, not yet run](#step-4-not-yet-run)
- [Left for normalize](#left-for-normalize)
- [Follow-ups](#follow-ups)
- [Changelog](#changelog)

## What changed

| Commit | Change |
| :-- | :-- |
| `100924f` | `10_onboard.yml` onboards the `admitted` group, with `tests/test_onboard_playbook.py` |
| `349b1c7` | The README, the changelog and the admit and onboard guide follow |
| `84dc3da` | The openssh service name, and `users_cron_allow: false`. Both runs used this commit |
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

- That a second run changes nothing: step 4.
- That `initial`'s batch password still works. The role was given no password to set, but `initial` now has `NOPASSWD`, so the final sudo check does not test it.
- That the clock synchronizes under `ntpsec`.
- What the firewall blocks. Only SSH through it was shown to work.
- Whether automatic upgrades are on. The packages say they are by default: see the follow-ups.

## Step 4, not yet run

It needs the operator's go-ahead. Running `10_onboard.yml` again as things stand would not touch the node, which is no longer in `raw`, so it would show nothing. The node is demoted, admitted again and onboarded again. The promotion from step 3 is already committed.

**No `known_hosts` entry needs removing.** After the demotion, admission treats the node as new. It checks the scanned keys against the node's confirmation and its candidate's fingerprint, and rewrites the same marked block. With unchanged keys, `ssh/known_hosts` should show no diff.

Run these one part at a time, from the root of the checkout with this work. Report after each playbook run, and stop if one fails:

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

Expect `changed=1`, not 0: the task that writes the promotion, on the workstation, always reports a change. Any other change needs explaining. New package upgrades would count too, and reboot the node again.

## Left for normalize

Normalize has not been run on this node. These are the ROADMAP's items, unchanged by this work:

- Create the automation and administrator users, switch to the automation user, then remove `initial`. That removes the batch password too. Until then, `initial` keeps it.
- Settle `initial`'s `NOPASSWD: ALL`, when `initial` is removed.

OE-ACC-03 is to be retired in uc-contracts, as separate work.

## Follow-ups

1. **A server baseline on desktops.** Onboarding applies a server baseline (umask, locale, `ntpsec`, cron, `unattended-upgrades`) to desktops too. Desktops may need their own onboard baseline options, like the `NOPASSWD` question. The changelog gives the effect of each, and of the Foomuuri firewall.
2. **Automatic upgrades.** The auto_update role's `10periodic` sets `APT::Periodic::Unattended-Upgrade "0"`. The package's own `20auto-upgrades` is read later and sets `"1"` by default, so the role's value probably has no effect. Check with `apt-config dump APT::Periodic` on the node, then decide which is wanted.
3. **The ntp role, left as it is.** It replaces `systemd-timesyncd` with `ntpsec` and writes `/etc/ntp.conf`, but Ubuntu 24.04's `ntpsec` reads `/etc/ntpsec/ntp.conf`, or one made from DHCP. The role's configuration has no effect. The service name it manages, `ntp`, is an alias that exists only while `ntpsec.service` is enabled. The role also stops a first `--check` run.
4. **The onboarded guard, left as it is.** The probe in `10_onboard.yml` that skips a node already onboarded is commented out, so the guard never runs. Turned back on as written, it would skip every admitted node, since each already has `initial`. Remove it, or replace it with another test.
5. **The reboot.** A failure after the upgrades and before the handlers run loses the reboot, and a rerun with nothing left to upgrade does not ask for it again. The reboot also reconnects repeatedly, against the rule of never retrying a login on an admitted node. Look at both again before onboarding a node with OpenSSH 10.
6. **The inventory header.** `promote_node.py` drops the comment header of `onboard/<env>/hosts.yml` when it writes the file. It did so before this work.
7. **The ROADMAP.** Its Onboard admitted nodes item still describes the old behaviour, and asks for the Python bootstrap to be skipped, which was decided against. Close it once step 4 passes.
8. **The kickoff.** It is not in this branch. It names a real node, address and client, so replace those with safe values before committing it.

## Changelog

| Version | Date | Change |
| :-- | :-- | :-- |
| 0.1.0 | 2026-11-30 | First version, after step 3. Step 4 has not been run |
