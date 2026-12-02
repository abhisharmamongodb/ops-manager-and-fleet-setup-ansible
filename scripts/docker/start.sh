#!/usr/bin/env bash
set -euo pipefail

root_dir=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)

docker compose -f "$root_dir/containers/compose.yml" config
docker compose -f "$root_dir/containers/compose.yml" up -d --build
