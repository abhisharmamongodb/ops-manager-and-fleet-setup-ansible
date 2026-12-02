#!/usr/bin/env bash
set -euo pipefail

root_dir=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
compose_file="$root_dir/containers/compose.yml"
inventory_path="$root_dir/inventory/docker/hosts.network.generated.yml"

address_output=$("$root_dir/scripts/docker/render-network-inventory.py" "$inventory_path" --force --print-addresses)
appdb_ip=$(printf '%s\n' "$address_output" | awk -F= '$1 == "appdb_ip" {print $2}')
ops_manager_ip=$(printf '%s\n' "$address_output" | awk -F= '$1 == "ops_manager_ip" {print $2}')

if [[ -z "$appdb_ip" || -z "$ops_manager_ip" ]]; then
  printf 'Docker network inventory did not return both target addresses\n' >&2
  exit 1
fi

docker compose --profile controller -f "$compose_file" run --rm --no-deps \
  controller \
  env ANSIBLE_PLAYBOOK=/opt/venv/bin/ansible-playbook \
  /workspace/scripts/hosts/install-ops-manager.sh \
  /workspace/inventory/docker/hosts.network.generated.yml \
  -e "appdb_host=$appdb_ip" \
  -e "ops_manager_host=$ops_manager_ip" \
  "$@"
