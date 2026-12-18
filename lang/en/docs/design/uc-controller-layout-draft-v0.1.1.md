# uc-controller layout, draft 1

Frozen on 2026-12-17. Superseded the same day by `uc-overview-v0.1.2.md`, which moves admission and onboarding into uc-node's `new-node.yml` and drops the step groups. Kept as a record.

A conventional Ansible layout: uc-controller holds no roles of its own, only playbooks, configuration and one inventory per customer.

## Layout

```yaml
uc-controller/:
  - ansible.cfg                  # inventory and roles_path
  - requirements.yml             # roles and collections, installed into ~/.ansible/
  - site.yml                     # imports playbooks/admit.yml ... playbooks/specialize.yml, in order
  - README.md
  - playbooks/:
      - admit.yml
      - onboard.yml
      - normalize.yml
      - specialize.yml
  - inventory/:
      - <customer-name>/:
          - hosts.yml            # every host, with its groups
          - group_vars/:
              - all.yml          # the customer's settings, such as locale and SSH key
              - admitted.yml
              - onboarded.yml
              - normalized.yml
              - webservers.yml   # websites and firewall services for web servers
          - host_vars/:
              - <host>.yml       # anything that applies to one host only
```

## site.yml

```yaml
- ansible.builtin.import_playbook: playbooks/admit.yml
- ansible.builtin.import_playbook: playbooks/onboard.yml
- ansible.builtin.import_playbook: playbooks/normalize.yml
- ansible.builtin.import_playbook: playbooks/specialize.yml
```

## Running

```sh
ansible-playbook -i inventory/<customer-name> site.yml              # every step
ansible-playbook -i inventory/<customer-name> playbooks/onboard.yml # one step
```

## Decisions behind it

- A customer is the person or organisation whose machines these are, named `<customer-name>`, such as `chris-steel` or `vishpala`.
- A node's step is a group it belongs to (`admitted`, `onboarded`, `normalized`), and its job is a group too (`webservers`).
- Roles come from `requirements.yml`, each from its own repository. Anything no role covers yet is a few tasks in a playbook.
- Defaults live in each role's `defaults/`, not in a separate inventory tree.
