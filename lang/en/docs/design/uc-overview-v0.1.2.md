# uc-node and uc-controller: overview

Version 0.1.2, 2026-12-17. A starting point for building both repositories from scratch, as conventional Ansible projects that any systems administrator who knows Ansible can read and run.

## What we are building

Two small Ansible projects that take a machine from a fresh operating system install to a server doing its job for a customer, and keep it there.

- **uc-node** makes a new machine ready for production. It runs once per machine.
- **uc-controller** keeps every production machine in its intended state. It runs as often as needed.

A customer is the person or organisation whose machines these are, named `<customer-name>`, such as `chris-steel` or `vishpala`. Each customer has one inventory, held in its own private git repository.

## How it works

1. A machine is installed with an operating system, Debian 13 for our initial tests, reachable over SSH as a temporary initial user, set by `initial_user`.
2. The operator adds the machine to the customer's `hosts.yml`, in the groups for the jobs it will do, such as `webservers`.
3. uc-node's `new-node.yml` runs once against that machine. Afterwards, the machine has Python, the automation user with the controller's key, key-only SSH and a base firewall, and the initial user is gone, with its group and home directory.
4. uc-controller's playbooks run against the customer's inventory as often as needed. `normalize.yml` applies the baseline every machine gets. `specialize.yml` gives each machine the jobs its groups name.

## Layout

```yaml
uc-node/:
  - ansible.cfg
  - requirements.yml
  - README.md
  - playbooks/:
      - new-node.yml

uc-controller/:
  - ansible.cfg
  - requirements.yml
  - site.yml                     # imports playbooks/normalize.yml, then playbooks/specialize.yml
  - README.md
  - playbooks/:
      - normalize.yml
      - specialize.yml
  - inventory/:                  # in .gitignore; each customer is its own private repository
      - <customer-name>/:
          - hosts.yml
          - known_hosts
          - group_vars/:
              - all.yml          # users, connection, SSH sources, locale
              - webservers.yml   # websites, and the firewall services web servers need
          - host_vars/:
              - <host>.yml
```

## The customer's settings

The settings both projects need live in the customer's `group_vars/all.yml`. Passwords are read from files under `~/.secrets/uc/<customer-name>/`, outside every repository. When the passwords move to OpenBao, each password line changes from the `file` lookup to `community.hashi_vault.vault_kv2_get`, and nothing else changes.

```yaml
# inventory/<customer-name>/group_vars/all.yml

initial_user: initial
initial_user_comment: Initial User
initial_user_password: "{{ lookup('ansible.builtin.file', '~/.secrets/uc/<customer-name>/initial-password') }}"

automation_user: automation
automation_user_comment: Automation User
automation_user_password: "{{ lookup('ansible.builtin.file', '~/.secrets/uc/<customer-name>/automation-password') }}"
automation_ssh_public_key: "{{ lookup('ansible.builtin.file', '~/.ssh/<customer-name>-automation.pub') }}"

ssh_sources:
  - 192.168.1.0/24

locale: en_CA.UTF-8
timezone: America/Toronto

ansible_user: "{{ automation_user }}"
ansible_become_password: "{{ automation_user_password }}"
ansible_ssh_common_args: "-o UserKnownHostsFile={{ inventory_dir }}/known_hosts -o StrictHostKeyChecking=yes"
```

## uc-node

`new-node.yml` connects as the initial user, set in the play with `remote_user: "{{ initial_user }}"`, and becomes root with `initial_user_password`. In order, it:

1. installs Python 3 and sudo, with robertdebock.bootstrap;
2. creates the automation user, with `automation_ssh_public_key` and `automation_user_password`, with robertdebock.users;
3. turns off cloud-init, where the machine has it, since Ansible configures the machine from then on;
4. applies the base firewall, SSH from `ssh_sources` only, with the firewall role;
5. sets SSH to keys only, with root login refused, with robertdebock.openssh;
6. logs in as the automation user over a new connection, then removes the initial user, its group and its home directory.

The machine's host key is checked against the customer's `known_hosts` on every connection. The operator adds it there once, after comparing its fingerprint with the one shown at the machine's console.

```sh
cd uc-controller
ansible-playbook -i inventory/<customer-name> -l <host> ../uc-node/playbooks/new-node.yml
```

## uc-controller

Every play connects as the automation user, with the settings in `group_vars/all.yml`.

- **`normalize.yml`** targets every host, and applies the baseline with robertdebock roles: updates, time and locale, logging, fail2ban, sysctl, umask.
- **`specialize.yml`** has one play per job group. The `webservers` play applies steelcj.caddy, then adds one folder under `/srv/www/` and one site fragment per website in `caddy_sites`.

Both playbooks can be run again at any time, and a run changes only what differs from the intended state.

```sh
cd uc-controller
ansible-playbook -i inventory/<customer-name> site.yml                   # everything
ansible-playbook -i inventory/<customer-name> playbooks/specialize.yml   # one playbook
```

## The firewall

Each group that needs open ports sets its own list, named `firewall_services_<group>`, such as `firewall_services_webservers` with `http` and `https`. Wherever a playbook applies the firewall, it collects every `firewall_services_*` list the host has and applies them together, with SSH from `ssh_sources` always included. When a machine joins another group, the next run opens that group's ports. When it leaves, the next run closes them.

The firewall role is one of two, still to be chosen.

### Firewall option 1

robertdebock.firewall. It opens each port to every address, so as it stands it cannot limit SSH to `ssh_sources`.

### Firewall option 2

steelcj.foomuuri. It limits SSH to a list of sources, and adds a fragment per layer.

## Roles

Every role comes from `requirements.yml` in each project, each from its own repository: robertdebock's roles, the firewall role and steelcj.caddy. They are installed into `~/.ansible/roles` with `ansible-galaxy install -r requirements.yml`. A task that no role covers yet stays in the playbook, until it is worth a role of its own in its own repository.

## Testing

Machines for testing are Incus containers and virtual machines on the operator's workstation, set up like a fresh install. A change is done when `new-node.yml`, then `site.yml` twice, run cleanly on a fresh test machine, and the second run of `site.yml` changes nothing.

## Notes for Claude

These notes are for Claude, working on these repositories.

- Start from the conventional Ansible layout and Ansible's own features. Add a file, script, variable or folder only when a real run needs it, and say which run.
- Use existing roles, robertdebock's first. Do not write a role, wrapper or script where a role or a few playbook tasks will do.
- Answer the question asked before changing anything, and change only what was asked. Do not add options, extras or future work to an answer unless asked.
- Work one step at a time, and keep replies short.
- Nothing is in production. Do not write migration code or guard against lockouts that a console fixes.
- Settled terms: "customer", `<customer-name>`, `inventory/<customer-name>/`, `playbooks/`, `site.yml` in the project root, `firewall_services_<group>`, `initial_user`, `initial_user_comment`, `initial_user_password`, `automation_user`, `automation_user_comment`, `automation_user_password`, `automation_ssh_public_key`, `ssh_sources`.
