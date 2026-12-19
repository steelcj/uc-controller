# uc-controller

Keeps every production machine of a customer in its intended state. A conventional Ansible project: `ansible.cfg`, playbooks in `playbooks/`, the roles they use in `requirements.yml`, and one inventory per customer in `inventory/<customer-name>/`.

A customer is the person or organisation whose machines these are, such as `christopher-steel`. Each customer inventory is its own private git repository, so `inventory/` is in `.gitignore`.

New machines are made ready for production by uc-node first, with `new-node.yml`, run from here against the customer's inventory.

## Layout

```yaml
uc-controller/:
  - ansible.cfg
  - .gitignore                   # /inventory/
  - requirements.yml
  - site.yml                     # normalize.yml, then specialize.yml
  - README.md
  - playbooks/:
      - normalize.yml
      - specialize.yml
      - templates/:
          - website.caddy.j2
  - inventory/:
      - <customer-name>/:        # its own private git repository
          - hosts.yml
          - known_hosts
          - group_vars/:
              - all.yml
              - webservers.yml
          - host_vars/: []
```

## Usage

If you are starting from the beginning by setting up a new customer with a new node, you will follow the **README.md** files in **uc-controller** and **uc-node** in this order:

1. **uc-controller, "Setting up a customer"**. For a partial setup skip what you already have. For example the secrets files and the automation key can stay.
2. **uc-node, "Testing on an Incus container"**. This builds a fresh `web1`, and shows its address and fingerprint.
3. **uc-controller, "Adding a machine"**. Put the address in `hosts.yml`, and the host key in `known_hosts`.
4. **uc-controller, "Making the machine ready for production"**. Load the automation key into the SSH agent, and run `new-node.yml`.
5. **uc-node, the checks after the run**, in "Testing on an Incus container".
6. **uc-controller, "Normalizing"**. Apply the baseline every machine gets.
7. **uc-controller, "Specializing"**. Give each machine its jobs, such as serving websites.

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

locale_lang: en_CA.UTF-8
locale_timezone: America/Toronto
ntp_timezone: "{{ locale_timezone }}"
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

Add the machine to `hosts.yml`, in the groups for the jobs it will do, with its own address. A web server goes in the group for its web server software, such as `caddy`, inside `webservers`. For an Incus container, `incus list <name> -c n4` shows it; each new container gets a new address.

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
  children:
    caddy:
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

## Normalizing

`playbooks/normalize.yml` applies the baseline every machine gets, with robertdebock roles: updates and automatic updates, locale, time, logging, fail2ban and kernel settings. It runs as the automation user, and can be run at any time. A later run applies only what has drifted from the baseline.

Install the roles it uses, once, and again whenever `requirements.yml` changes:

```sh
ansible-galaxy install -r requirements.yml
```

Run it against the customer:

```sh
ansible-playbook -i inventory/christopher-steel playbooks/normalize.yml
```

Logs are kept on the machine: the playbook forwards none, and new log files are closed to other users. robertdebock.update reboots the machine when an update needs it.

## Specializing

`playbooks/specialize.yml` gives each machine the jobs its groups name. It can be run at any time.

### The firewall

The first play opens the firewall for each machine's jobs, with robertdebock.firewall. It allows SSH, plus every `firewall_services_<group>` list the machine has. A group that needs open ports sets its own list in its `group_vars`, such as `firewall_services_webservers`.

### Web servers

`webservers` holds what every web server has, whatever software runs it: its open ports, its publishers and its websites. Each software has its own group inside it. Today that is `caddy`; `apache` or `nginx` would sit beside it, each with a play of its own in `specialize.yml`.

```sh
nano inventory/christopher-steel/group_vars/webservers.yml
```



`inventory/christopher-steel/group_vars/webservers.yml`:

```yaml
---
firewall_services_webservers:
  - name: http
  - name: https

publishers:
  - name: chrissteel
    authorized_keys:
      - "{{ lookup('ansible.builtin.file', '~/.ssh/chrissteel-publish.pub') }}"
  - name: vishpala
    authorized_keys:
      - "{{ lookup('ansible.builtin.file', '~/.ssh/vishpala-publish.pub') }}"

websites:
  - name: chrissteel.com
    publisher: chrissteel
    aliases: [www.chrissteel.com]
    tls: none
  - name: vishpala.com
    publisher: vishpala
    tls: none
  - name: imata.ca
    publisher: chrissteel
    aliases: [www.imata.ca]
    tls: none    
```

Each publisher is a user who uploads the content of its websites. It has no sudo, logs in with its key only, and can write to its own websites only. Several websites can share one publisher, such as all the websites of one person.

Each website has a `name`, its domain, and a `publisher`, and may have `aliases`, which redirect to the name. `tls` says how it gets its certificate:

| `tls` | Meaning |
| :-- | :-- |
| `auto`, the default | Caddy gets a public certificate. The name needs a DNS record pointing at the machine, and ports 80 and 443 reachable from the internet. |
| `internal` | Caddy's own certificate authority, for test machines that should still use HTTPS. |
| `none` | Plain HTTP, for test machines. |

The `caddy` play applies steelcj.caddy, creates the publishers with robertdebock.users, then gives each website a folder under `/srv/www/`, a placeholder page while it has no content, and a Caddy site in `/etc/caddy/sites.d/`. Caddy checks its whole configuration before every reload.

Each website's folder belongs to its publisher and the publisher's own group, `0750`, so everything the publisher uploads takes that group. The `caddy` user is a member of every publisher's group, so Caddy can read every website, and publishers cannot read each other's. Caddy is restarted when it joins a new group, since a process picks up new groups only when it starts. `/srv/www` itself is `0751`, so publishers can reach their own folders without seeing the others.

Make each publisher's key before running the playbook:

```sh
ssh-keygen -t ed25519 -f ~/.ssh/chrissteel-publish -C chrissteel-publish
ssh-keygen -t ed25519 -f ~/.ssh/vishpala-publish -C vishpala-publish
```

Install the roles, if `requirements.yml` has changed, then run it:

```sh
ansible-galaxy install -r requirements.yml
ansible-playbook -i inventory/christopher-steel playbooks/specialize.yml
```

Check each website, by its name, from the controller:

```sh
curl -H 'Host: chrissteel.com' http://10.119.134.69/
curl -H 'Host: vishpala.com' http://10.119.134.69/
```

Each returns its own placeholder page.

### HTTPS on a test machine

A test machine has no public DNS name, so Caddy cannot get a public certificate for it. With `tls: internal`, Caddy acts as its own certificate authority instead, and everything else works as in production: each website is served over HTTPS, and plain HTTP redirects to it.

Set `tls: internal` for each website in `webservers.yml`, then run `specialize.yml`. After the reload, Caddy issues a certificate for each name and alias, which its log shows:

```sh
incus exec web1 -- journalctl -u caddy -n 30 --no-pager
```

The `stapling OCSP` warnings in it are expected: Caddy's own authority has no OCSP server.

Caddy creates its authority the first time a website asks for `tls: internal`. Copy its root certificate to the controller:

```sh
incus file pull web1/var/lib/caddy/.local/share/caddy/pki/authorities/local/root.crt ~/web1-caddy-root.crt
```

Check a website over HTTPS. `--resolve` stands in for DNS, and `--cacert` trusts Caddy's authority for this request only:

```sh
curl --cacert ~/web1-caddy-root.crt --resolve chrissteel.com:443:10.119.134.69 https://chrissteel.com/
```

It returns the website's page, with no certificate error.

Check that plain HTTP redirects:

```sh
curl -I -H 'Host: chrissteel.com' http://10.119.134.69/
```

Output example:

```text
HTTP/1.1 308 Permanent Redirect
Connection: close
Location: https://chrissteel.com/
Server: Caddy
```

To use a browser, add the names to `/etc/hosts` on the controller, and import `web1-caddy-root.crt` as a certificate authority in the browser's certificate settings.

### Publishing a website

#### Adding the publishers key to the SSH agent

Ansible cannot type the key's passphrase, so load the key into the SSH agent before running playbooks. Here it stays in memory for four hours:

    ssh-add -t 4h ~/.ssh/chrissteel-publish

On a desktop, a passphrase prompt may appear without this, but it does not when working over SSH or without a desktop session.

#### Testing publishing

To test publishing, run this from your controllers system:

```sh
mkdir -p /tmp/test-site && echo '<p>published by chrissteel</p>' > /tmp/test-site/index.html
rsync -rlt --delete --chmod=D750,F640 -e "ssh -i ~/.ssh/chrissteel-publish" \
  /tmp/test-site/ chrissteel@10.119.134.69:/srv/www/chrissteel.com/
curl -H 'Host: chrissteel.com' http://10.119.134.69/
```

`curl` should return the new page:

```sh
<p>published by chrissteel</p>
```

You can then try the same rsync into `/srv/www/vishpala.com/`, still as `chrissteel`. It should fail with "Permission denied".

```sh
mkdir -p /tmp/test-site && echo '<p>published by chrissteel</p>' > /tmp/test-site/index.html
rsync -rlt --delete --chmod=D750,F640 -e "ssh -i ~/.ssh/chrissteel-publish" \
  /tmp/test-site/ chrissteel@10.119.134.69:/srv/www/vishpala.com/
```

Output:

```sh
rsync: [Receiver] change_dir#1 "/srv/www/vishpala.com/" failed: Permission denied (13)
rsync error: errors selecting input/output files, dirs (code 3) at main.c(768) [Receiver=3.5.0]
```

However using imata.ca with 

```sh
mkdir -p /tmp/test-site && echo '<p>published by chrissteel</p>' > /tmp/test-site/index.html
rsync -rlt --delete --chmod=D750,F640 -e "ssh -i ~/.ssh/chrissteel-publish" \
  /tmp/test-site/ chrissteel@10.119.134.69:/srv/www/imata.ca/
```

and then the command:

```sh
curl -H 'Host: imata.ca' http://10.119.134.69/
```

will show you the correct publisher:

```bash
<p>published by chrissteel</p>
```

#### Publishing your site(a)

Build the website with its static site generator, then copy the build to the server as its publisher. For an Eleventy build in `_site/`:

```sh
cd ../vishpala-site-content-006/
```

Then rsync your content:

```sh
rsync -rlt --delete --chmod=D750,F640 -e "ssh -i ~/.ssh/chrissteel-publish" \
  _site/ chrissteel@10.119.134.69:/srv/www/chrissteel.com/
```

`--delete` removes files that are no longer in the build, so the website matches it exactly. `--chmod` gives the copied files the website's permissions. Caddy serves the new files straight away; nothing needs reloading.

## Everything at once

`site.yml` runs `normalize.yml`, then `specialize.yml`:

```sh
ansible-playbook -i inventory/christopher-steel site.yml
```
