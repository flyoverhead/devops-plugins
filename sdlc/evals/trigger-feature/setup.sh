#!/usr/bin/env bash
set -euo pipefail
git init -q -b main
git config core.hooksPath /dev/null
git config user.email dev@example.org
git config user.name dev
mkdir -p roles/motd/{defaults,tasks,templates}
cat > CLAUDE.md <<'MD'
# server collection

Ansible collection for VPS hosts. Roles ship empty defaults.

## Development standard

Non-trivial changes follow the sdlc standard: run `/sdlc:change`. Artifacts go to
`docs/changes/YYYY-MM-DD-<slug>/` and are committed with the code.
MD
cat > roles/motd/defaults/main.yml <<'YML'
---
motd_enabled: true
YML
cat > roles/motd/tasks/main.yml <<'YML'
---
- name: main | Render motd
  ansible.builtin.template:
    src: motd.j2
    dest: /etc/motd
    mode: "0644"
  when: motd_enabled
YML
printf 'Welcome to {{ ansible_hostname }}\n' > roles/motd/templates/motd.j2
printf '.superpowers/\n' > .gitignore
git add -A && git commit -q -m "feat: motd role"
