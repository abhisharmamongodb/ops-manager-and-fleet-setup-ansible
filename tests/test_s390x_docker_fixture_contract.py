from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]


def test_s390x_overlay_is_opt_in_and_uses_the_fixture_contract() -> None:
    compose = (PROJECT_ROOT / "containers/compose.yml").read_text()
    overlay = (PROJECT_ROOT / "containers/compose.s390x.yml").read_text()

    assert "automation-agent-s390x" not in compose
    assert "2224" not in compose
    for value in (
        "automation-agent-s390x:",
        "automation-agent-s390x-2:",
        "automation-agent-s390x-3:",
        "automation-agent-s390x-4:",
        "platform: linux/s390x",
        "context: rhel9",
        "cgroup: host",
        "/sys/fs/cgroup:/sys/fs/cgroup:rw",
        '"2224:22"',
        '"2225:22"',
        '"2226:22"',
        '"2227:22"',
        "om_fixture:",
    ):
        assert value in overlay


def test_s390x_range_inventory_expands_four_static_ips() -> None:
    inventory = (PROJECT_ROOT / "inventory/docker/automation_agents.s390x.range.example.yml").read_text()
    assert '"172.20.0.[10:13]"' in inventory
    assert "ansible_port: 22" in inventory
    assert "agent_architecture: s390x" in inventory


def test_s390x_inventory_uses_paramiko_and_requires_an_operator_artifact() -> None:
    inventory = (PROJECT_ROOT / "inventory/docker/automation_agents.s390x.example.yml").read_text()

    for value in (
        "automation_agents:",
        "ansible_connection: paramiko",
        "ansible_user: ansible",
        "ansible_password: ansible",
        "ansible_host: 127.0.0.1",
        "ansible_port: 2224",
        "agent_architecture: s390x",
        "s390x:\n        source: http://172.20.0.3:8081/download/agent/automation/mongodb-mms-automation-agent-manager-109.0.2.9380-1.s390x.rpm\n        gpg_check: false",
        "x86_64: {}",
        "aarch64: {}",
    ):
        assert value in inventory
    assert "appdb:" not in inventory
    assert "ops_manager:" not in inventory


def test_s390x_config_secret_path_is_ignored_and_fixture_has_no_docker_exec() -> None:
    ignored = (PROJECT_ROOT / ".gitignore").read_text()
    config = (PROJECT_ROOT / "inventory/docker/automation_agent_config.s390x.example.yml").read_text()
    fixture_paths = (
        "containers/compose.s390x.yml",
        "inventory/docker/automation_agents.s390x.example.yml",
        "inventory/docker/automation_agent_config.s390x.example.yml",
        "scripts/docker/install-automation-agents.sh",
        "playbooks/automation_agents.yml",
    )
    fixture_text = "\n".join((PROJECT_ROOT / path).read_text() for path in fixture_paths)

    assert "inventory/docker/automation_agent_config.s390x.yml" in ignored
    assert 'mmsGroupId: ""' in config
    assert 'mmsApiKey: ""' in config
    assert "mmsBaseUrl: https://ops-manager.example.invalid" in config
    assert fixture_text.lower().count("docker exec") == 0
