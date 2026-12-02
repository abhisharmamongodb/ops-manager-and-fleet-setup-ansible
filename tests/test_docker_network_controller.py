from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]


def write_fake_docker(directory: Path) -> Path:
    executable = directory / "docker"
    executable.write_text(
        """#!/usr/bin/env bash
set -euo pipefail

if [[ "$1" == "compose" && "$2" == "-f" && "${3##*/}" == "compose.yml" && "$4" == "ps" && "$5" == "-q" ]]; then
  case "$6" in
    appdb) printf 'appdb-id\\n' ;;
    ops-manager) printf 'ops-manager-id\\n' ;;
    *) exit 12 ;;
  esac
  exit 0
fi

if [[ "$1" == "inspect" ]]; then
  case "${@: -1}" in
    appdb-id) printf '%s\\n' "${APPDB_IP-172.29.0.2}" ;;
    ops-manager-id) printf '%s\\n' "${OPS_MANAGER_IP-172.29.0.3}" ;;
    *) exit 13 ;;
  esac
  exit 0
fi

if [[ "$1" == "compose" && " $* " == *" --profile controller "* && " $* " == *" run "* ]]; then
  printf '%s\\n' "$@" > "$DOCKER_CAPTURE_PATH"
  exit 0
fi

exit 14
"""
    )
    executable.chmod(0o755)
    return executable


def docker_environment(tmp_path: Path, **overrides: str) -> dict[str, str]:
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir(parents=True)
    write_fake_docker(bin_dir)
    return os.environ | {"PATH": f"{bin_dir}:{os.environ['PATH']}"} | overrides


def test_network_renderer_writes_ip_inventory_with_paramiko_credentials(tmp_path: Path) -> None:
    output = tmp_path / "hosts.network.generated.yml"
    renderer = PROJECT_ROOT / "scripts/docker/render-network-inventory.py"

    result = subprocess.run(
        [str(renderer), str(output), "--print-addresses"],
        cwd=PROJECT_ROOT,
        env=docker_environment(tmp_path),
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0, result.stderr
    assert result.stdout == "appdb_ip=172.29.0.2\nops_manager_ip=172.29.0.3\n"
    rendered = output.read_text()
    for required_value in (
        "appdb:", "ops_manager:", "om_targets:", "appdb-docker:", "ops-manager-docker:",
        "ansible_connection: paramiko", "ansible_user: ansible", "ansible_password: ansible",
        "ansible_paramiko_host_key_auto_add: true", "ansible_paramiko_look_for_keys: false",
        "ansible_host: 172.29.0.2", "ansible_host: 172.29.0.3", "ansible_port: 22",
        "appdb_host: 172.29.0.2", "ops_manager_host: 172.29.0.3",
    ):
        assert required_value in rendered
    assert rendered.count("ansible_port: 22") == 2
    assert not any(forbidden in rendered for forbidden in ("localhost", "127.0.0.1", "2222", "2223"))


def test_network_renderer_rejects_missing_or_malformed_service_ips(tmp_path: Path) -> None:
    renderer = PROJECT_ROOT / "scripts/docker/render-network-inventory.py"
    missing = subprocess.run(
        [str(renderer), str(tmp_path / "missing.yml")],
        cwd=PROJECT_ROOT,
        env=docker_environment(tmp_path / "missing", APPDB_IP=""),
        capture_output=True,
        text=True,
        check=False,
    )
    malformed = subprocess.run(
        [str(renderer), str(tmp_path / "malformed.yml")],
        cwd=PROJECT_ROOT,
        env=docker_environment(tmp_path / "malformed", OPS_MANAGER_IP="not-an-ip"),
        capture_output=True,
        text=True,
        check=False,
    )
    ipv6 = subprocess.run(
        [str(renderer), str(tmp_path / "ipv6.yml")],
        cwd=PROJECT_ROOT,
        env=docker_environment(tmp_path / "ipv6", OPS_MANAGER_IP="2001:db8::3"),
        capture_output=True,
        text=True,
        check=False,
    )

    assert missing.returncode != 0
    assert "no valid om_fixture IPv4 address" in missing.stderr
    assert malformed.returncode != 0
    assert "no valid om_fixture IPv4 address" in malformed.stderr
    assert ipv6.returncode != 0
    assert "address is not IPv4" in ipv6.stderr


def test_network_renderer_refuses_overwrite_without_force(tmp_path: Path) -> None:
    output = tmp_path / "hosts.network.generated.yml"
    renderer = PROJECT_ROOT / "scripts/docker/render-network-inventory.py"
    environment = docker_environment(tmp_path)

    initial = subprocess.run([str(renderer), str(output)], cwd=PROJECT_ROOT, env=environment, capture_output=True, text=True, check=False)
    protected = subprocess.run([str(renderer), str(output)], cwd=PROJECT_ROOT, env=environment, capture_output=True, text=True, check=False)
    replaced = subprocess.run([str(renderer), "--force", str(output)], cwd=PROJECT_ROOT, env=environment, capture_output=True, text=True, check=False)

    assert initial.returncode == 0, initial.stderr
    assert protected.returncode != 0
    assert "use --force" in protected.stderr
    assert replaced.returncode == 0, replaced.stderr


def test_network_wrapper_renders_then_runs_attached_controller_with_ip_overrides(tmp_path: Path) -> None:
    project_root = tmp_path / "project"
    shutil.copytree(PROJECT_ROOT, project_root, ignore=shutil.ignore_patterns(".venv", "__pycache__", ".pytest_cache"))
    capture_path = tmp_path / "docker-arguments.txt"

    result = subprocess.run(
        [str(project_root / "scripts/docker/install-ops-manager.sh"), "--limit", "ops_manager", "-e", "custom=value with spaces", ""],
        cwd=project_root.parent,
        env=docker_environment(tmp_path / "docker", DOCKER_CAPTURE_PATH=str(capture_path)),
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0, result.stderr
    assert (project_root / "inventory/docker/hosts.network.generated.yml").is_file()
    assert capture_path.read_text().splitlines() == [
        "compose", "--profile", "controller", "-f", str(project_root / "containers/compose.yml"),
        "run", "--rm", "--no-deps", "controller", "env", "ANSIBLE_PLAYBOOK=/opt/venv/bin/ansible-playbook",
        "/workspace/scripts/hosts/install-ops-manager.sh", "/workspace/inventory/docker/hosts.network.generated.yml", "-e",
        "appdb_host=172.29.0.2", "-e", "ops_manager_host=172.29.0.3", "--limit", "ops_manager", "-e",
        "custom=value with spaces", "",
    ]


def test_automation_agent_wrapper_runs_overlay_controller_and_forwards_arguments(tmp_path: Path) -> None:
    project_root = tmp_path / "project"
    shutil.copytree(PROJECT_ROOT, project_root, ignore=shutil.ignore_patterns(".venv", "__pycache__", ".pytest_cache"))
    manifest = project_root / "inventory/docker/automation_agent_config.s390x.yml"
    manifest.write_text("---\nmmsGroupId: group\nmmsApiKey: key\nmmsBaseUrl: https://example.invalid\n")
    capture_path = tmp_path / "docker-arguments.txt"

    result = subprocess.run(
        [str(project_root / "scripts/docker/install-automation-agents.sh"), "--limit", "automation_agents", ""],
        cwd=project_root.parent,
        env=docker_environment(tmp_path / "docker", DOCKER_CAPTURE_PATH=str(capture_path)),
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0, result.stderr
    assert capture_path.read_text().splitlines() == [
        "compose", "--profile", "controller", "-f", str(project_root / "containers/compose.yml"),
        "-f", str(project_root / "containers/compose.s390x.yml"), "run", "--rm", "--no-deps",
        "controller", "env", "ANSIBLE_PLAYBOOK=/opt/venv/bin/ansible-playbook",
        "/workspace/scripts/hosts/install-automation-agents.sh",
        "/workspace/inventory/docker/automation_agents.s390x.range.example.yml",
        "/workspace/inventory/docker/automation_agent_config.s390x.yml", "--limit", "automation_agents", "",
    ]


def test_controller_compose_and_wrapper_keep_network_only_ssh_contract() -> None:
    compose = (PROJECT_ROOT / "containers/compose.yml").read_text()
    dockerfile = (PROJECT_ROOT / "containers/controller/Dockerfile").read_text()
    renderer = (PROJECT_ROOT / "scripts/docker/render-network-inventory.py").read_text()
    wrapper = (PROJECT_ROOT / "scripts/docker/install-ops-manager.sh").read_text()

    assert "controller:" in compose
    assert "profiles: [controller]" in compose
    assert "- ..:/workspace:ro" in compose
    assert "om_fixture:" in compose
    assert "name: om_fixture" in compose
    assert "ports:" not in compose[compose.index("  controller:"):]
    assert "requirements.txt" in dockerfile
    assert '{{(index .NetworkSettings.Networks \\"om_fixture\\").IPAddress}}' in renderer
    assert "docker.sock" not in compose + dockerfile + wrapper
    assert "docker exec" not in wrapper
    assert "ansible_connection: local" not in compose + dockerfile + wrapper
    assert "run --rm --no-deps" in wrapper
    assert "/workspace/scripts/hosts/install-ops-manager.sh" in wrapper
