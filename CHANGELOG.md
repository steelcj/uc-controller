# Changelog

All notable changes to this repository are recorded here, in the format of [Keep a Changelog](https://keepachangelog.com/en/1.1.0/). The repository follows [Semantic Versioning](https://semver.org/).

Write entries in the Unreleased section below as work happens. `scripts/cut-release.py` turns that section into a dated version section when a release is cut.

## [Unreleased]

## [0.2.0] - 2026-12-18

### Added

- `playbooks/normalize.yml`, the baseline every machine gets, with robertdebock.update, auto_update, locale, ntp, rsyslog, fail2ban and sysctl. Logs are not forwarded, and new log files are closed to other users.
- `playbooks/specialize.yml`, which opens the firewall for each machine's jobs, SSH plus every `firewall_services_<group>` list, with robertdebock.firewall, and serves the `websites` of `caddy` machines with steelcj.caddy: a `2750` folder per website under `/srv/www/` owned by the `caddy` group, a placeholder page, and a Caddy site with its aliases, checked before every reload.
- `playbooks/templates/website.caddy.j2`, with `tls` set to `auto`, `internal` or `none`.
- `site.yml`, which runs `normalize.yml`, then `specialize.yml`.
- `requirements.yml`, with each role pinned to its latest release, and steelcj.caddy v0.2.4.

### Changed

- `ansible.cfg` no longer reads `known_hosts` in a customer's inventory folder as an inventory.
- README: normalizing and specializing, web server software as groups inside `webservers`, and the `websites` settings.

## [0.1.0] - 2026-12-18

Created basic controller structure and tested with uc-node to spin up incus test container:
* modified:   .gitignore
* modified:   README.md
* new file:   ansible.cfg
* new file:   lang/en/docs/design/uc-controller-layout-draft-v0.1.1.md
* new file:   lang/en/docs/design/uc-overview-v0.1.2.md
