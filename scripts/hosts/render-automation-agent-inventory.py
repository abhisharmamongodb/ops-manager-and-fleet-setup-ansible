#!/usr/bin/env python3
"""Render an SSH Ansible inventory from an inclusive IPv4 range manifest."""

from __future__ import annotations

import argparse
import ipaddress
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Final


SUPPORTED_ARCHITECTURES: Final[frozenset[str]] = frozenset({"x86_64", "aarch64", "s390x"})
YamlValue = str | dict[str, "YamlValue"]
YamlMap = dict[str, YamlValue]


@dataclass(frozen=True, slots=True)
class ConfigurationError(Exception):
    """Raised when the constrained operator manifest is invalid."""

    message: str

    def __str__(self) -> str:
        return self.message


def parse_manifest(path: Path) -> YamlMap:
    """Parse the mapping-only YAML subset used by the operator manifest."""
    root: YamlMap = {}
    stack: list[tuple[int, YamlMap]] = [(-1, root)]
    for line_number, raw_line in enumerate(path.read_text().splitlines(), start=1):
        stripped = raw_line.strip()
        if not stripped or stripped == "---" or stripped.startswith("#"):
            continue
        if "#" in stripped:
            stripped = stripped.split("#", maxsplit=1)[0].rstrip()
        indentation = len(raw_line) - len(raw_line.lstrip(" "))
        if raw_line[:indentation] != " " * indentation or "\t" in raw_line:
            raise ConfigurationError(f"{path}:{line_number}: use space-indented mappings")
        if stripped.startswith("- ") or ":" not in stripped:
            raise ConfigurationError(f"{path}:{line_number}: expected a YAML mapping entry")
        key, raw_value = stripped.split(":", maxsplit=1)
        key = key.strip().strip('"').strip("'")
        value = raw_value.strip()
        if not key:
            raise ConfigurationError(f"{path}:{line_number}: mapping key is empty")
        while indentation <= stack[-1][0]:
            stack.pop()
        parent = stack[-1][1]
        if key in parent:
            raise ConfigurationError(f"{path}:{line_number}: duplicate key {key!r}")
        if value:
            parent[key] = value.strip('"').strip("'")
            continue
        child: YamlMap = {}
        parent[key] = child
        stack.append((indentation, child))
    return root


def required_map(values: YamlMap, key: str) -> YamlMap:
    """Return a required mapping value from a parsed manifest."""
    value = values.get(key)
    if not isinstance(value, dict):
        raise ConfigurationError(f"{key} must be a mapping")
    return value


def optional_map(values: YamlMap, key: str) -> YamlMap:
    """Return an optional mapping value, treating an absent map as empty."""
    value = values.get(key, {})
    if not isinstance(value, dict):
        raise ConfigurationError(f"{key} must be a mapping")
    return value


def required_text(values: YamlMap, key: str) -> str:
    """Return a nonempty scalar from a manifest mapping."""
    value = values.get(key)
    if not isinstance(value, str) or not value:
        raise ConfigurationError(f"{key} must be a nonempty scalar")
    return value


def inclusive_addresses(range_config: YamlMap) -> list[ipaddress.IPv4Address]:
    """Expand an inclusive IPv4 range after validating both endpoints."""
    try:
        start = ipaddress.ip_address(required_text(range_config, "start"))
        end = ipaddress.ip_address(required_text(range_config, "end"))
    except ValueError as error:
        raise ConfigurationError("range start and end must be IPv4 addresses") from error
    if not isinstance(start, ipaddress.IPv4Address) or not isinstance(end, ipaddress.IPv4Address):
        raise ConfigurationError("range start and end must be IPv4 addresses")
    if int(start) > int(end):
        raise ConfigurationError("range start must not be after range end")
    return [ipaddress.IPv4Address(address) for address in range(int(start), int(end) + 1)]


def architecture_for_host(
    address: ipaddress.IPv4Address,
    architecture_by_host: YamlMap,
    default_architecture: str | None,
) -> str:
    """Return a supported architecture for an expanded host."""
    configured = architecture_by_host.get(str(address), default_architecture)
    if not isinstance(configured, str) or not configured:
        raise ConfigurationError(f"missing architecture mapping for {address}")
    if configured not in SUPPORTED_ARCHITECTURES:
        raise ConfigurationError(f"unsupported architecture {configured!r} for {address}")
    return configured


def validate_architecture_map(architecture_by_host: YamlMap) -> None:
    """Reject invalid address keys and unsupported mapped architectures."""
    for address, architecture in architecture_by_host.items():
        try:
            parsed_address = ipaddress.ip_address(address)
        except ValueError as error:
            raise ConfigurationError(f"architecture mapping key {address!r} is not IPv4") from error
        if not isinstance(parsed_address, ipaddress.IPv4Address):
            raise ConfigurationError(f"architecture mapping key {address!r} is not IPv4")
        if not isinstance(architecture, str) or architecture not in SUPPORTED_ARCHITECTURES:
            raise ConfigurationError(f"unsupported architecture mapping for {address}")


def render_mapping(values: YamlMap, indentation: int) -> list[str]:
    """Render a scalar/mapping tree as conservative Ansible-compatible YAML."""
    lines: list[str] = []
    prefix = " " * indentation
    for key, value in values.items():
        quoted_key = json.dumps(key)
        if isinstance(value, dict):
            lines.append(f"{prefix}{quoted_key}:")
            lines.extend(render_mapping(value, indentation + 2))
        else:
            lines.append(f"{prefix}{quoted_key}: {json.dumps(value)}")
    return lines


def render_inventory(config: YamlMap) -> str:
    """Build the automation_agents inventory from a validated operator manifest."""
    addresses = inclusive_addresses(required_map(config, "range"))
    common_ssh = required_map(config, "common_ssh")
    architecture_by_host = optional_map(config, "architecture_by_host")
    host_ssh = optional_map(config, "host_ssh")
    artifacts = required_map(config, "automation_agent_artifacts")
    default_architecture_value = config.get("default_architecture")
    if default_architecture_value is not None and not isinstance(default_architecture_value, str):
        raise ConfigurationError("default_architecture must be a scalar")
    if default_architecture_value and default_architecture_value not in SUPPORTED_ARCHITECTURES:
        raise ConfigurationError("default_architecture is unsupported")
    validate_architecture_map(architecture_by_host)

    hosts: YamlMap = {}
    for address in addresses:
        host_variables = dict(common_ssh)
        per_host = host_ssh.get(str(address), {})
        if not isinstance(per_host, dict):
            raise ConfigurationError(f"host_ssh entry for {address} must be a mapping")
        host_variables.update(per_host)
        host_variables["ansible_host"] = str(address)
        host_variables["agent_architecture"] = architecture_for_host(
            address, architecture_by_host, default_architecture_value
        )
        hosts[str(address)] = host_variables

    inventory: YamlMap = {
        "all": {
            "children": {
                "automation_agents": {
                    "vars": {"automation_agent_artifacts": artifacts},
                    "hosts": hosts,
                }
            }
        }
    }
    return "---\n" + "\n".join(render_mapping(inventory, 0)) + "\n"


def main() -> int:
    """Parse CLI arguments and write the requested inventory without overwriting it."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("config", type=Path, help="operator range manifest")
    parser.add_argument("output", type=Path, help="generated Ansible inventory")
    parser.add_argument("--force", action="store_true", help="replace an existing output file")
    arguments = parser.parse_args()
    if not arguments.config.is_file():
        parser.error(f"config file is unavailable: {arguments.config}")
    if arguments.output.exists() and not arguments.force:
        parser.error(f"output already exists: {arguments.output}; use --force to replace it")
    try:
        rendered = render_inventory(parse_manifest(arguments.config))
    except ConfigurationError as error:
        parser.error(str(error))
    arguments.output.parent.mkdir(parents=True, exist_ok=True)
    arguments.output.write_text(rendered)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
