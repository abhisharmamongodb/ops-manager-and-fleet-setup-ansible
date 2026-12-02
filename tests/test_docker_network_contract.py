from __future__ import annotations

import importlib.util
from pathlib import Path

import pytest


PROJECT_ROOT = Path(__file__).resolve().parents[1]
SCRIPT_PATH = PROJECT_ROOT / "scripts/render-docker-network-inventory.py"
SPEC = importlib.util.spec_from_file_location("docker_network_inventory", SCRIPT_PATH)
assert SPEC is not None and SPEC.loader is not None
MODULE = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(MODULE)


def test_render_inventory_uses_internal_addresses_and_ssh_port() -> None:
    rendered = MODULE.render_inventory("172.30.0.2", "172.30.0.3")
    assert "ansible_host: 172.30.0.2" in rendered
    assert "ansible_host: 172.30.0.3" in rendered
    assert "ansible_port: 22" in rendered
    assert "appdb_host: 172.30.0.2" in rendered
    assert "ops_manager_host: 172.30.0.3" in rendered
    assert "ops_manager_http_port: 8081" in rendered
    assert "127.0.0.1" not in rendered
    assert "2222" not in rendered
    assert "2223" not in rendered
    assert "8080" not in rendered


def test_container_ip_rejects_invalid_address(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        MODULE,
        "_run",
        lambda command: '{"containers_om_fixture":{"IPAddress":"not-an-ip"}}',
    )
    with pytest.raises(MODULE.DockerInventoryError):
        MODULE._container_ip("container-id")


def test_wrapper_and_controller_contract() -> None:
    wrapper = (PROJECT_ROOT / "scripts/install-docker-network.sh").read_text()
    compose = (PROJECT_ROOT / "containers/compose.yml").read_text()
    controller = (PROJECT_ROOT / "containers/controller/Dockerfile").read_text()
    assert "render-docker-network-inventory.py" in wrapper
    assert "appdb_host=$appdb_ip" in wrapper
    assert "ops_manager_host=$ops_manager_ip" in wrapper
    assert "docker exec" not in wrapper
    assert "ansible_connection: local" not in wrapper
    assert "controller:" in compose
    assert "om_fixture:" in compose
    assert "/workspace" in controller
