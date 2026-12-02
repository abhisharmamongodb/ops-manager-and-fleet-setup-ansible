#!/usr/bin/env bash
set -euo pipefail

if [[ $# -lt 1 ]]; then
  printf 'Usage: %s INVENTORY [ansible-playbook arguments...]\n' "${0##*/}" >&2
  exit 2
fi

root_dir=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
inventory_input=$1
if [[ "$inventory_input" = /* ]]; then
  inventory_path=$inventory_input
else
  inventory_path="$root_dir/$inventory_input"
fi

ansible_playbook=${ANSIBLE_PLAYBOOK:-"$root_dir/.venv/bin/ansible-playbook"}
if [[ ! -x "$ansible_playbook" ]]; then
  printf 'Ansible playbook executable is unavailable: %s\n' "$ansible_playbook" >&2
  exit 1
fi
if [[ ! -f "$inventory_path" ]]; then
  printf 'Inventory file is unavailable: %s\n' "$inventory_path" >&2
  exit 1
fi

exec "$ansible_playbook" -i "$inventory_path" "$root_dir/playbooks/ops_manager.yml" "${@:2}"
