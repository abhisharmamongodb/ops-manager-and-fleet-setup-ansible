from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

import pytest


PROJECT_ROOT = Path(__file__).resolve().parents[1]

SHELL_ALIASES = {
    "scripts/start-docker.sh": "scripts/docker/start.sh",
    "scripts/install.sh": "scripts/hosts/install-ops-manager.sh",
    "scripts/install-docker-network.sh": "scripts/docker/install-ops-manager.sh",
    "scripts/install-automation-agents.sh": "scripts/hosts/install-automation-agents.sh",
    "scripts/install-docker-automation-agents.sh": "scripts/docker/install-automation-agents.sh",
}

PYTHON_ALIASES = {
    "scripts/render-docker-network-inventory.py": "scripts/docker/render-network-inventory.py",
    "scripts/render-automation-agent-inventory.py": "scripts/hosts/render-automation-agent-inventory.py",
}


def test_flat_compatibility_aliases_delegate_to_canonical_workflows() -> None:
    for alias, canonical in SHELL_ALIASES.items():
        alias_text = (PROJECT_ROOT / alias).read_text()
        assert alias_text.count("exec ") == 1
        assert canonical.removeprefix("scripts/") in alias_text
        assert '"$@"' in alias_text
    for alias, canonical in PYTHON_ALIASES.items():
        alias_text = (PROJECT_ROOT / alias).read_text()
        assert "os.execv" in alias_text
        assert canonical.removeprefix("scripts/") in alias_text
        assert "sys.argv[1:]" in alias_text


def test_host_wrappers_have_no_docker_or_compose_dependencies() -> None:
    for relative_path in (
        "scripts/hosts/install-ops-manager.sh",
        "scripts/hosts/install-automation-agents.sh",
        "scripts/hosts/render-automation-agent-inventory.py",
    ):
        wrapper = (PROJECT_ROOT / relative_path).read_text().lower()
        assert "docker" not in wrapper
        assert "compose" not in wrapper
        assert "/workspace" not in wrapper


def test_docker_wrappers_use_controller_not_operator_ansible() -> None:
    for relative_path in (
        "scripts/docker/install-ops-manager.sh",
        "scripts/docker/install-automation-agents.sh",
    ):
        wrapper = (PROJECT_ROOT / relative_path).read_text()
        assert "docker compose --profile controller" in wrapper
        assert "/workspace/scripts/hosts/" in wrapper
        assert ".venv/bin/ansible-playbook" not in wrapper


@pytest.mark.parametrize(
    "relative_path, executable_name, usage",
    (
        ("scripts/hosts/install-ops-manager.sh", "install-ops-manager.sh", "INVENTORY"),
        ("scripts/install.sh", "install-ops-manager.sh", "INVENTORY"),
        ("scripts/hosts/install-automation-agents.sh", "install-automation-agents.sh", "INVENTORY CONFIG_MANIFEST"),
        ("scripts/install-automation-agents.sh", "install-automation-agents.sh", "INVENTORY CONFIG_MANIFEST"),
    ),
)
def test_host_wrappers_reject_missing_required_arguments(
    relative_path: str, executable_name: str, usage: str
) -> None:
    result = subprocess.run(
        [str(PROJECT_ROOT / relative_path)],
        cwd=PROJECT_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 2
    assert f"Usage: {executable_name} {usage}" in result.stderr


@pytest.mark.parametrize(
    "relative_path",
    (
        "scripts/docker/render-network-inventory.py",
        "scripts/render-docker-network-inventory.py",
        "scripts/hosts/render-automation-agent-inventory.py",
        "scripts/render-automation-agent-inventory.py",
    ),
)
def test_renderer_paths_expose_help(relative_path: str) -> None:
    result = subprocess.run(
        [str(PROJECT_ROOT / relative_path), "--help"],
        cwd=PROJECT_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0, result.stderr
    assert "usage:" in result.stdout


def test_host_install_alias_forwards_exact_arguments(tmp_path: Path) -> None:
    project_root = tmp_path / "project"
    shutil.copytree(PROJECT_ROOT, project_root, ignore=shutil.ignore_patterns(".venv", "__pycache__", ".pytest_cache"))
    fake_ansible = project_root / ".venv/bin/ansible-playbook"
    fake_ansible.parent.mkdir(parents=True)
    fake_ansible.write_text('#!/usr/bin/env bash\nprintf "%s\\n" "$@" > "$CAPTURE_PATH"\n')
    fake_ansible.chmod(0o755)
    inventory = project_root / "inventory.yml"
    inventory.write_text("---\nall: {}\n")
    capture_path = project_root / "arguments.txt"

    result = subprocess.run(
        [str(project_root / "scripts/install.sh"), str(inventory), "--limit", "value with spaces", ""],
        cwd=project_root.parent,
        env=os.environ | {"CAPTURE_PATH": str(capture_path)},
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0, result.stderr
    assert capture_path.read_text().splitlines() == [
        "-i", str(inventory), str(project_root / "playbooks/ops_manager.yml"),
        "--limit", "value with spaces", "",
    ]
