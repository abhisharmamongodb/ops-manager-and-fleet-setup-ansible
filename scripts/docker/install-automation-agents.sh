#!/usr/bin/env bash
set -euo pipefail

root_dir=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
compose_file="$root_dir/containers/compose.yml"
overlay_file="$root_dir/containers/compose.s390x.yml"
inventory_path="/workspace/inventory/docker/automation_agents.s390x.range.example.yml"
config_path="/workspace/inventory/docker/automation_agent_config.s390x.yml"

if [[ ! -f "$root_dir/inventory/docker/automation_agent_config.s390x.yml" ]]; then
  printf 'Config manifest is unavailable: %s\n' \
    "$root_dir/inventory/docker/automation_agent_config.s390x.yml" >&2
  exit 1
fi

docker compose --profile controller -f "$compose_file" -f "$overlay_file" \
  run --rm --no-deps controller \
  env ANSIBLE_PLAYBOOK=/opt/venv/bin/ansible-playbook \
  /workspace/scripts/hosts/install-automation-agents.sh \
  "$inventory_path" "$config_path" "$@"
