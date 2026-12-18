# uc-controller

Keeps every production machine of a customer in its intended state. A conventional Ansible project: `ansible.cfg`, and one inventory per customer in `inventory/<customer-name>/`. Playbooks, in `playbooks/`, and `requirements.yml` are added as they are written.

A customer is the person or organisation whose machines these are, such as `christopher-steel`. Each customer inventory is its own private git repository, so `inventory/` is in `.gitignore`.

New machines are made ready for production by uc-node first, with `new-node.yml`, run from here against the customer's inventory.

## Layout

```yaml
uc-controller/:
  - ansible.cfg
  - .gitignore                   # /inventory/
  - README.md
  - inventory/:
      - <customer-name>/:        # its own private git repository
          - hosts.yml
          - known_hosts
          - group_vars/:
              - all.yml
          - host_vars/: []
```

## Usage

If you are starting from the beginning by setting up a new customer with a new node, you will follow the **README.md** files in **uc-controller** and **uc-node** in this order:

1. **uc-controller, "Setting up a customer"**. For a partial setup skip what you already have. For example the secrets files and the automation key can stay.
2. **uc-node, "Testing on an Incus container"**. This builds a fresh `web1`, and shows its address and fingerprint.
3. **uc-controller, "Adding a machine"**. Put the address in `hosts.yml`, and the host key in `known_hosts`.
4. **uc-controller, "Making the machine ready for production"**. Load the automation key into the SSH agent, and run `new-node.yml`.
5. **uc-node, the checks after the run**, in "Testing on an Incus container".

## Setting up a customer

### The inventory

#### Move into the controllers directory

```bash
cd ~/areas/development/uc-controller
```

#### If recreating a customer from scratch

```bash
rm -rf inventory/christopher-steel
```

#### Setting up a new customer

```sh
mkdir -p inventory/christopher-steel/{group_vars,host_vars}
touch inventory/christopher-steel/known_hosts
git -C inventory/christopher-steel init -b main
```

Output example:

```text
Initialized empty Git repository in /home/initial/areas/development/uc-controller/inventory/christopher-steel/.git/
```

#### Create group_vars/all.yml

```bash
nano inventory/christopher-steel/group_vars/all.yml
```

Content example:

```yaml
---
# inventory/christopher-steel/group_vars/all.yml
#
initial_user: initial
initial_user_comment: Initial User
initial_user_password: "{{ lookup('ansible.builtin.file', '~/.secrets/uc/christopher-steel/initial-password') }}"

automation_user: automation
automation_user_comment: Automation User
automation_user_password: "{{ lookup('ansible.builtin.file', '~/.secrets/uc/christopher-steel/automation-password') }}"
automation_ssh_public_key: "{{ lookup('ansible.builtin.file', '~/.ssh/christopher-steel-automation.pub') }}"

ansible_user: "{{ automation_user }}"
ansible_become_password: "{{ automation_user_password }}"
ansible_ssh_private_key_file: ~/.ssh/christopher-steel-automation
ansible_ssh_common_args: "-o UserKnownHostsFile={{ inventory_dir }}/known_hosts -o StrictHostKeyChecking=yes"
```

Every connection uses the automation user, its key, and the customer's own `known_hosts`. uc-node's `new-node.yml` connects as the initial user instead, for its first play only.

### Secrets and the automation key

#### If recreating from scratch

```bash
rm -R ~/.secrets/uc/christopher-steel
```

#### Create the customer's secrets

We use passphrases rather than passwords, generally made up of five to seven words. Passphrases live outside every repository, one file each, readable only by your user:

```sh
mkdir -p -m 700 ~/.secrets/uc/christopher-steel
read -rs -p 'Initial password: ' p; echo; printf '%s' "$p" > ~/.secrets/uc/christopher-steel/initial-password
read -rs -p 'Automation password: ' p; echo; printf '%s' "$p" > ~/.secrets/uc/christopher-steel/automation-password
unset p; chmod 600 ~/.secrets/uc/christopher-steel/*
ssh-keygen -t ed25519 -f ~/.ssh/christopher-steel-automation -C christopher-steel-automation
```

Output example. The `already exists` and `Overwrite (y/n)?` lines appear only when recreating a customer, because removing the secrets leaves the key in `~/.ssh`:

```text
Initial password: 
Automation password: 
Generating public/private ed25519 key pair.
/home/initial/.ssh/christopher-steel-automation already exists.
Overwrite (y/n)? y
Enter passphrase (empty for no passphrase): 
Enter same passphrase again: 
Your identification has been saved in /home/initial/.ssh/christopher-steel-automation
Your public key has been saved in /home/initial/.ssh/christopher-steel-automation.pub
The key fingerprint is:
SHA256:ax154b4MLhMcTRlB4HPfGwrIUw6HZSDSjPxrLMZIC/g christopher-steel-automation
The key's randomart image is:
+--[ED25519 256]--+
|   ..+. o+*+     |
|    o.oo +o      |
|.    .  =o+ .    |
|o .   ...O.+ o   |
| + + . oS.= + o  |
|  E + + o+ = . o |
|   . o  o.o o .  |
|       .o. o .   |
|         o. o    |
+----[SHA256]-----+
```

## Adding a machine

Add the machine to `hosts.yml`, in the groups for the jobs it will do, with its own address. For an Incus container, `incus list <name> -c n4` shows it; each new container gets a new address.

```bash
incus list web1 -c n4
```

Output example:

```text
┌──────┬──────────────────────┐
│ NAME │         IPV4         │
├──────┼──────────────────────┤
│ web1 │ 10.119.134.69 (eth0) │
└──────┴──────────────────────┘
```

Using our example customer, the hosts.yml file goes here: `uc-controller/inventory/christopher-steel/hosts.yml` and **<address>** is replaced with the IP address from the previous command's output, in this case **10.119.134.69**

```bash
nano inventory/christopher-steel/hosts.yml
```

Content example:

```yaml
---
# uc-controller/inventory/christopher-steel/hosts.yml
#
webservers:
  hosts:
    web1:
      ansible_host: 10.119.134.69
```

Add its host key to `known_hosts`, after comparing its fingerprint with the one shown at the machine's console. SSH looks the key up by the address in `ansible_host`, so scan that address:

```bash
ssh-keyscan -t ed25519 10.119.134.69 >> inventory/christopher-steel/known_hosts
```

Output example:

```text
# 10.119.134.69:22 SSH-2.0-OpenSSH_10.0p2 Debian-7+deb13u4
```

and then:

```sh
ssh-keygen -lf inventory/christopher-steel/known_hosts
```

Output example:

```text
256 SHA256:QCojXhk11OSL9ZY8b4gnbOQD5jzE13O6hCu1QsOdvDQ 10.119.134.69 (ED25519)
```

Showing that the fingerprint from the container matches:

```sh
incus exec web1 -- ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub
```

Output example:

```text
256 SHA256:QCojXhk11OSL9ZY8b4gnbOQD5jzE13O6hCu1QsOdvDQ root@web1 (ED25519)
```

The `SHA256:` part has to be the same in both outputs. Only the comment at the end differs.

## Making the machine ready for production

Then make it ready for production with uc-node, as uc-node's README describes:

Activate the venv

```bash
source ~/.venvs/ansible/current/bin/activate
```

Install requirements for uc-node

```sh
ansible-galaxy install -r ../uc-node/requirements.yml
```

### Creating the new node

#### Add the automation key to the SSH agent

Ansible cannot type the key's passphrase, so load the key into the SSH agent before running playbooks. Here it stays in memory for four hours:

```sh
ssh-add -t 4h ~/.ssh/christopher-steel-automation
```

On a desktop, a passphrase prompt may appear without this, but it does not when working over SSH or without a desktop session.

#### Run `../uc-node/playbooks/new-node.yml` against our new node web1

```bash
ansible-playbook -i inventory/christopher-steel -l web1 ../uc-node/playbooks/new-node.yml
```

Example output tail:

```text
...

TASK [robertdebock.users : user | Place private key file for initial] ******************************************************************
skipping: [web1]

TASK [robertdebock.users : Manage cron permission] *************************************************************************************
skipping: [web1]

TASK [robertdebock.users : Check existence of /etc/cron.allow] *************************************************************************
ok: [web1]

TASK [Remove the initial user's home directory] ****************************************************************************************
changed: [web1]

PLAY RECAP *****************************************************************************************************************************
web1                       : ok=120  changed=15   unreachable=0    failed=0    skipped=67   rescued=1    ignored=0   
```

### Commit the customer's changes

If all goes well you can commit your changes to the customer's inventory repository:

```sh
git -C inventory/christopher-steel add -A
git -C inventory/christopher-steel commit -m "Add web1"
```
