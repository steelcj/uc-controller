# Staged Strategy for Post Quantum SSH

Here's the strategy I'd use. The idea is to make the SSH connections we already have, automation and publishers, post-quantum through the same roles and variables. That means no second SSH daemon, no extra port and no source builds, only Debian's own packages.

### Stage 1: hybrid key exchange, which we already have

Neither guide is needed for this part. Debian 13's OpenSSH 10.0 offers `mlkem768x25519-sha256` first. flow's Mint client is 9.6, so it should settle on `sntrup761x25519` instead, which is also hybrid. Every session from flow to `web1` should therefore already be protected against record-now-decrypt-later attacks. A one-line check would confirm it:

sh

```sh
ssh -v -i ~/.ssh/christopher-steel-automation automation@10.119.134.69 true 2>&1 | grep 'kex: algorithm'
```

Output example:

```sh
debug1: kex: algorithm: sntrup761x25519-sha512@openssh.com
```

Enforcing it, so `sshd` refuses classical-only clients, is a `KexAlgorithms` line. robertdebock.openssh has no setting for that, so the conventional route is a pull request adding `openssh_kex_algorithms` to his role. We'd then set it in normalize, or in `all.yml` per customer.

### Stage 2: composite keys, when both ends have 10.6

- **Servers:** `new-node.yml` installs `openssh-server` from `trixie-backports`. The guide says backports has 10.6p2, but I couldn't confirm it because Debian's package page blocked me. The host key gets added to `openssh_host_keys`, which robertdebock.openssh already has, plus one `ssh-keygen` task with `creates:`.
- **Controller:** this is the real obstacle. flow's client is 9.6, and even Ubuntu 26.04 only reaches 10.2. Ansible signs with the controller's `ssh`, so the simplest route is to run uc-controller from a Debian 13 Incus container on flow, with the backports client and its own `ssh-agent`. Everything else stays as it is.
- **Keys:** the automation and publisher keys are made with `-t mldsa44-ed25519`. `all.yml` and `publishers` don't change shape, only the key files do. The customer's `known_hosts` is filled the same way as now.

### Stage 3: enforcing composite keys

`HostKeyAlgorithms` and `PubkeyAcceptedAlgorithms` in `sshd`, again through role variables. This waits until every publisher's machine can make composite keys too. A publisher on Windows or an older Mac would otherwise be locked out of rsync.

### Things to test before relying on Stage 2

- Whether `ansible.posix.authorized_key`, which robertdebock.users uses, accepts the new key type.
- Whether `ssh-add` and the desktop agent understand it.
- Whether `ssh-keyscan` and fingerprint checks work the same way.

Both guides you shared say they were never run, so their version tables need the same check.