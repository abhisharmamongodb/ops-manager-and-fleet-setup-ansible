#!/usr/bin/env python3
"""Render an Ansible inventory from Docker-network container addresses."""

from __future__ import annotations

import argparse
import ipaddress
import subprocess
from pathlib import Path


class DockerInventoryError(RuntimeError):
    """Raised when Docker targets do not expose usable network addresses."""


def _run(command: list[str]) -> str:
    result = subprocess.run(command, capture_output=True, text=True, check=False)
    if result.returncode:
        raise DockerInventoryError(
            f"command failed ({result.returncode}): {' '.join(command)}\n"
            f"{result.stderr.strip()}"
        )
    return result.stdout.strip()


def _container_id(compose_file: Path, service: str) -> str:
    output = _run(["docker", "compose", "-f", str(compose_file), "ps", "-q", service])
    ids = [line for line in output.splitlines() if line]
    if len(ids) != 1:
        raise DockerInventoryError(
            f"expected one running {service} container, found {len(ids)}"
        )
    return ids[0]


def _container_ip(container_id: str) -> str:
    output = _run([
        "docker", "inspect", "--format",
        "{{(index .NetworkSettings.Networks \"om_fixture\").IPAddress}}",
        container_id,
    ])
    try:
        address = ipaddress.ip_address(output)
    except ValueError as error:
        raise DockerInventoryError(
            f"container {container_id} has no valid om_fixture IPv4 address"
        ) from error
    if not isinstance(address, ipaddress.IPv4Address):
        raise DockerInventoryError(f"container {container_id} address is not IPv4")
    return str(address)


def render_inventory(appdb_ip: str, ops_manager_ip: str) -> str:
    """Render the self-contained IP-based Docker inventory."""
    return f"""---
all:
  vars:
    ansible_connection: paramiko
    ansible_user: ansible
    ansible_password: ansible
    ansible_paramiko_host_key_auto_add: true
    ansible_paramiko_look_for_keys: false
    ansible_python_interpreter: /usr/bin/python3
    appdb_host: {appdb_ip}
    appdb_port: 27017
    ops_manager_host: {ops_manager_ip}
    ops_manager_http_port: 8080
    ops_manager_https_port: 8443
  children:
    appdb:
      hosts:
        appdb-docker:
          ansible_host: {appdb_ip}
          ansible_port: 22
    ops_manager:
      hosts:
        ops-manager-docker:
          ansible_host: {ops_manager_ip}
          ansible_port: 22
    om_targets:
      children:
        appdb:
        ops_manager:
"""


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--compose-file", type=Path, default=None)
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--print-addresses", action="store_true")
    args = parser.parse_args()

    root = Path(__file__).resolve().parents[1]
    compose_file = args.compose_file or root / "containers/compose.yml"
    if args.output.exists() and not args.force:
        parser.error(f"output already exists: {args.output}; use --force")
    try:
        appdb_ip = _container_ip(_container_id(compose_file, "appdb"))
        ops_manager_ip = _container_ip(_container_id(compose_file, "ops-manager"))
        rendered = render_inventory(appdb_ip, ops_manager_ip)
    except DockerInventoryError as error:
        parser.error(str(error))
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(rendered)
    if args.print_addresses:
        print(f"appdb_ip={appdb_ip}")
        print(f"ops_manager_ip={ops_manager_ip}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
