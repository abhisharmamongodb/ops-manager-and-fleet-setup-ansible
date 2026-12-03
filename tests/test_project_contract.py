from __future__ import annotations

import os
import shutil
import stat
import subprocess
from pathlib import Path

import pytest


PROJECT_ROOT = Path(__file__).resolve().parents[1]


def test_required_project_paths_exist() -> None:
    required_paths = (
        "ansible.cfg", ".gitignore", "README.md", "requirements.txt",
        "requirements-dev.txt",
        "scripts/docker/start.sh", "scripts/docker/install-ops-manager.sh",
        "scripts/docker/install-automation-agents.sh", "scripts/docker/render-network-inventory.py",
        "scripts/hosts/install-ops-manager.sh", "scripts/hosts/install-automation-agents.sh",
        "scripts/hosts/render-automation-agent-inventory.py",
        "scripts/start-docker.sh", "scripts/install.sh", "scripts/install-docker-network.sh",
        "scripts/install-automation-agents.sh", "scripts/install-docker-automation-agents.sh",
        "scripts/render-docker-network-inventory.py", "scripts/render-automation-agent-inventory.py",
        "containers/compose.yml",
        "containers/rhel9/Dockerfile", "containers/rhel9/entrypoint.sh",
        "containers/controller/Dockerfile",
        "inventory/docker/hosts.yml", "inventory/docker/group_vars/all.yml",
        "inventory/real/hosts.example.yml", "inventory/real/group_vars/all.yml",
        "inventory/real/automation_agent_config.example.yml",
        "inventory/real/automation_agents.example.yml",
        "playbooks/ping.yml", "playbooks/ops_manager.yml", "playbooks/automation_agents.yml",
        "roles/rhel_baseline/defaults/main.yml", "roles/rhel_baseline/tasks/main.yml",
        "roles/mongodb_appdb/defaults/main.yml", "roles/mongodb_appdb/tasks/main.yml",
        "roles/ops_manager/defaults/main.yml", "roles/ops_manager/tasks/main.yml",
        "roles/mongodb_automation_agent/defaults/main.yml",
        "roles/mongodb_automation_agent/tasks/main.yml",
        "roles/mongodb_automation_agent/handlers/main.yml",
        "roles/mongodb_automation_agent/templates/automation-agent.config.j2",
    )
    missing_paths = [path for path in required_paths if not (PROJECT_ROOT / path).is_file()]
    assert not missing_paths, f"Missing required project paths: {missing_paths}"


def test_inventory_declares_fixture_groups_and_ports() -> None:
    inventory = (PROJECT_ROOT / "inventory/docker/hosts.yml").read_text()
    for group_name in ("appdb", "ops_manager", "om_targets"):
        assert f"    {group_name}:" in inventory
    assert "ansible_port: 2222" in inventory
    assert "ansible_port: 2223" in inventory


def test_real_inventory_declares_groups_and_host_connection_variables() -> None:
    inventory = (PROJECT_ROOT / "inventory/real/hosts.example.yml").read_text()
    for group_name in ("appdb", "ops_manager", "om_targets"):
        assert f"    {group_name}:" in inventory
    for variable_name in (
        "ansible_host:",
        "ansible_port:",
    ):
        assert inventory.count(variable_name) == 2


def test_real_inventory_excludes_docker_connection_assumptions() -> None:
    inventory = (PROJECT_ROOT / "inventory/real/hosts.example.yml").read_text()
    forbidden_values = (
        "127.0.0.1",
        "2222",
        "2223",
        "appdb_host: appdb",
        "ops_manager_host: ops-manager",
        ".local/ssh",
        "StrictHostKeyChecking=no",
        "UserKnownHostsFile=/dev/null",
        "ansible_private_key_file:",
        "ansible_ssh_private_key_file:",
        "ansible_ssh_common_args:",
        "ssh_config",
        "ansible_connection:",
        "ansible_user:",
        "ansible_password:",
        "ansible_paramiko_look_for_keys:",
        "ansible_paramiko_host_key_auto_add: true",
    )
    assert not any(value in inventory for value in forbidden_values)


def test_real_group_vars_provide_service_contract_without_docker_ssh_defaults() -> None:
    group_vars = (PROJECT_ROOT / "inventory/real/group_vars/all.yml").read_text()
    required_variables = (
        "ansible_connection: paramiko",
        "ansible_user: replace-with-ssh-user",
        "ansible_password: replace-with-ssh-password",
        "ansible_paramiko_look_for_keys: false",
        "ansible_python_interpreter:",
        "appdb_host:",
        "appdb_port:",
        "ops_manager_host:",
        "ops_manager_http_port:",
        "ops_manager_https_port:",
        "mongodb_enterprise_rpm_source:",
        "mongodb_enterprise_rpm_checksum:",
        "artifact_download_timeout:",
        "service_start_timeout:",
    )
    for variable_name in required_variables:
        assert variable_name in group_vars
    forbidden_values = (
        "127.0.0.1",
        "2222",
        "2223",
        "appdb_host: appdb",
        "ops_manager_host: ops-manager",
        ".local/ssh",
        "StrictHostKeyChecking=no",
        "UserKnownHostsFile=/dev/null",
        "ansible_paramiko_host_key_auto_add: true",
    )
    assert not any(value in group_vars for value in forbidden_values)


def test_runtime_wrappers_are_executable_and_do_not_use_docker_exec() -> None:
    for relative_path in (
        "scripts/docker/start.sh", "scripts/docker/install-ops-manager.sh",
        "scripts/docker/install-automation-agents.sh", "scripts/docker/render-network-inventory.py",
        "scripts/hosts/install-ops-manager.sh", "scripts/hosts/install-automation-agents.sh",
        "scripts/hosts/render-automation-agent-inventory.py",
        "scripts/start-docker.sh", "scripts/install.sh", "scripts/install-docker-network.sh",
        "scripts/install-automation-agents.sh", "scripts/install-docker-automation-agents.sh",
        "scripts/render-docker-network-inventory.py", "scripts/render-automation-agent-inventory.py",
    ):
        wrapper = PROJECT_ROOT / relative_path
        assert wrapper.stat().st_mode & stat.S_IXUSR
        assert "docker exec" not in wrapper.read_text().lower()


def test_docker_wrapper_starts_published_fixture_without_key_preparation() -> None:
    wrapper = (PROJECT_ROOT / "scripts/docker/start.sh").read_text()
    assert "prepare.sh" not in wrapper
    assert "docker compose" in wrapper
    assert "containers/compose.yml" in wrapper
    assert "up -d --build" in wrapper


def test_docker_inventory_uses_paramiko_password_authentication() -> None:
    config = (PROJECT_ROOT / "ansible.cfg").read_text()
    docker_vars = (PROJECT_ROOT / "inventory/docker/group_vars/all.yml").read_text()
    assert "host_key_checking = False" not in config
    expected_variables = (
        "ansible_connection: paramiko",
        "ansible_user: ansible",
        "ansible_password: ansible",
        "ansible_paramiko_host_key_auto_add: true",
        "ansible_paramiko_host_key_checking: false",
        "ansible_paramiko_look_for_keys: false",
        "ansible_python_interpreter: /usr/bin/python3",
    )
    for variable in expected_variables:
        assert variable in docker_vars
    forbidden_variables = (
        "ansible_ssh_private_key_file:",
        "ansible_private_key_file:",
        "ansible_ssh_common_args:",
        "IdentitiesOnly",
    )
    assert not any(variable in docker_vars for variable in forbidden_variables)


def test_docker_image_enables_fixture_password_authentication() -> None:
    dockerfile = (PROJECT_ROOT / "containers/rhel9/Dockerfile").read_text()
    required_values = (
        "ansible:ansible",
        "chpasswd",
        "PasswordAuthentication yes",
        "KbdInteractiveAuthentication no",
        "UsePAM yes",
        "sshd -t",
        "ssh-keygen -A",
        "systemctl enable sshd",
        "NOPASSWD: ALL",
    )
    assert all(value in dockerfile for value in required_values)
    assert "FROM registry.access.redhat.com/ubi9/ubi-init\n" in dockerfile


def test_docker_key_workflow_has_been_removed() -> None:
    compose = (PROJECT_ROOT / "containers/compose.yml").read_text()
    entrypoint = (PROJECT_ROOT / "containers/rhel9/entrypoint.sh").read_text()
    dockerfile = (PROJECT_ROOT / "containers/rhel9/Dockerfile").read_text()
    assert not (PROJECT_ROOT / "scripts/prepare.sh").exists()
    assert ".local/" not in (PROJECT_ROOT / ".gitignore").read_text()
    assert "- ..:/workspace:ro" in compose
    assert "authorized_keys" not in entrypoint
    assert "/bootstrap" not in entrypoint
    assert "/bootstrap" not in dockerfile
    assert "ssh-keygen -A" in dockerfile
    assert "/sbin/init" in entrypoint


def test_unprivileged_systemd_fixture_preserves_ports_and_runtime_settings() -> None:
    compose = (PROJECT_ROOT / "containers/compose.yml").read_text()
    for value in (
        '"2222:22"', '"2223:22"', '"27017:27017"',
        '"8081:8081"', '"8443:8443"', "om_fixture:",
    ):
        assert value in compose
    assert '"8080:8080"' not in compose
    assert compose.count("platform: linux/amd64") == 2
    assert compose.count("cgroup: host") == 2
    assert compose.count("- /sys/fs/cgroup:/sys/fs/cgroup:rw") == 2
    assert compose.splitlines().count("      - /run") == 2
    assert compose.count("- /run/lock") == 2
    assert compose.count("- /tmp") == 2
    assert compose.count("stop_signal: SIGRTMIN+3") == 2
    assert "privileged:" not in compose


def test_install_wrapper_invokes_shared_playbook_and_forwards_arguments(tmp_path: Path) -> None:
    project_root = tmp_path / "project"
    shutil.copytree(
        PROJECT_ROOT,
        project_root,
        ignore=shutil.ignore_patterns(".venv", ".local", "__pycache__", ".pytest_cache"),
    )
    fake_ansible = project_root / ".venv/bin/ansible-playbook"
    fake_ansible.parent.mkdir(parents=True)
    fake_ansible.write_text('#!/usr/bin/env bash\nprintf "%s\\n" "$@" > "$CAPTURE_PATH"\n')
    fake_ansible.chmod(0o755)
    capture_path = project_root / "arguments.txt"

    environment = os.environ | {"CAPTURE_PATH": str(capture_path)}
    result = subprocess.run(
        [
            str(project_root / "scripts/hosts/install-ops-manager.sh"),
            "inventory/docker/hosts.yml",
            "-e",
            "ops_manager_properties={key: 'value with spaces'}",
            "--limit",
            "ops_manager",
            "",
        ],
        cwd=project_root.parent,
        env=environment,
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0, result.stderr
    assert capture_path.read_text().splitlines() == [
        "-i",
        str(project_root / "inventory/docker/hosts.yml"),
        str(project_root / "playbooks/ops_manager.yml"),
        "-e",
        "ops_manager_properties={key: 'value with spaces'}",
        "--limit",
        "ops_manager",
        "",
    ]


def test_host_install_wrapper_content_targets_supplied_inventory_and_shared_playbook() -> None:
    wrapper = (PROJECT_ROOT / "scripts/hosts/install-ops-manager.sh").read_text()
    assert 'exec "$ansible_playbook" -i "$inventory_path"' in wrapper
    assert '"$root_dir/playbooks/ops_manager.yml" "${@:2}"' in wrapper


def test_main_playbook_preserves_dependency_order() -> None:
    playbook = (PROJECT_ROOT / "playbooks/ops_manager.yml").read_text()
    baseline_index = playbook.index("- rhel_baseline")
    appdb_index = playbook.index("- mongodb_appdb")
    ops_manager_index = playbook.index("- ops_manager")
    assert baseline_index < appdb_index < ops_manager_index


def test_automation_agent_examples_keep_credentials_and_generated_files_untracked() -> None:
    ignored = (PROJECT_ROOT / ".gitignore").read_text()
    config_example = (PROJECT_ROOT / "inventory/real/automation_agent_config.example.yml").read_text()
    inventory_example = (PROJECT_ROOT / "inventory/real/automation_agents.example.yml").read_text()
    for ignored_path in (
        "inventory/real/automation_agent_config.yml",
        "inventory/real/automation_agents.yml",
        "inventory/real/automation_agent_vault.yml",
        "inventory/real/automation_agent_config.vault.yml",
        "inventory/real/automation_agents.generated.yml",
    ):
        assert ignored_path in ignored
    assert config_example.count(': ""') == 3
    assert all(field in config_example for field in ("mmsGroupId", "mmsApiKey", "mmsBaseUrl"))
    assert all(field in inventory_example for field in ("range:", "common_ssh:", "architecture_by_host:", "automation_agent_artifacts:"))
    assert all(architecture in inventory_example for architecture in ("x86_64", "aarch64", "s390x"))
    assert "ansible_user:" not in inventory_example
    assert "ansible_password:" not in inventory_example
    assert "host_ssh:" in inventory_example
    forbidden_connection_variables = (
        "ansible_private_key_file:",
        "ansible_ssh_private_key_file:",
        "ansible_ssh_common_args:",
        "ssh_config",
        "ansible_paramiko_host_key_auto_add: true",
        "StrictHostKeyChecking=no",
        "UserKnownHostsFile=/dev/null",
    )
    assert not any(variable in inventory_example for variable in forbidden_connection_variables)


def test_automation_agent_role_and_playbook_keep_the_ssh_only_contract() -> None:
    role_tasks = (PROJECT_ROOT / "roles/mongodb_automation_agent/tasks/main.yml").read_text()
    role_defaults = (PROJECT_ROOT / "roles/mongodb_automation_agent/defaults/main.yml").read_text()
    playbook = (PROJECT_ROOT / "playbooks/automation_agents.yml").read_text()
    template = (PROJECT_ROOT / "roles/mongodb_automation_agent/templates/automation-agent.config.j2").read_text()
    role_contract = role_defaults + role_tasks
    required_role_values = (
        "agent_architecture", "automation_agent_artifacts", "ansible.builtin.dnf:",
        "ansible.builtin.get_url:", "ansible.builtin.copy:", "no_log: true",
        "mongodb-mms-automation-agent.service", "mode: '0600'", "flush_handlers",
        "ActiveState", "s390x requires an official Automation Agent artifact source.",
        "disable_gpg_check: \"{{ not (automation_agent_artifact.gpg_check | default(true) | bool) }}\"",
    )
    assert all(value in role_contract for value in required_role_values)
    assert "hosts: automation_agents" in playbook
    assert "become: true" in playbook
    assert "gather_facts: true" in playbook
    assert "automation_agent_config_file" in playbook
    assert all(f"{key}=" in template for key in ("mmsGroupId", "mmsApiKey", "mmsBaseUrl", "logFile", "mmsConfigBackup"))
    combined = "\n".join((role_tasks, playbook, template))
    assert "ansible_connection: local" not in combined
    assert "docker exec" not in combined.lower()


def test_automation_agent_wrapper_requires_manifest_and_forwards_arguments(tmp_path: Path) -> None:
    project_root = tmp_path / "project"
    shutil.copytree(PROJECT_ROOT, project_root, ignore=shutil.ignore_patterns(".venv", "__pycache__", ".pytest_cache"))
    fake_ansible = project_root / ".venv/bin/ansible-playbook"
    fake_ansible.parent.mkdir(parents=True)
    fake_ansible.write_text('#!/usr/bin/env bash\nprintf "%s\\n" "$@" > "$CAPTURE_PATH"\n')
    fake_ansible.chmod(0o755)
    inventory = project_root / "inventory.yml"
    manifest = project_root / "manifest.yml"
    inventory.write_text("---\nall: {}\n")
    manifest.write_text("---\nmmsGroupId: group\nmmsApiKey: key\nmmsBaseUrl: https://example.invalid\n")
    capture_path = project_root / "arguments.txt"
    result = subprocess.run(
        [str(project_root / "scripts/hosts/install-automation-agents.sh"), str(inventory), str(manifest), "--limit", "192.0.2.1", ""],
        cwd=project_root.parent,
        env=os.environ | {"CAPTURE_PATH": str(capture_path)},
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stderr
    assert capture_path.read_text().splitlines() == [
        "-i", str(inventory), str(project_root / "playbooks/automation_agents.yml"),
        "-e", f"automation_agent_config_file={manifest}", "--limit", "192.0.2.1", "",
    ]


def test_renderer_expands_100_hosts_and_rejects_incomplete_architecture_maps(tmp_path: Path) -> None:
    renderer = PROJECT_ROOT / "scripts/hosts/render-automation-agent-inventory.py"
    config = tmp_path / "range.yml"
    output = tmp_path / "inventory.yml"
    config.write_text(
        "---\nrange:\n  start: 198.51.100.1\n  end: 198.51.100.100\n"
        "common_ssh:\n  ansible_connection: paramiko\n  ansible_port: \"22\"\n"
        "  ansible_user: operator\n  ansible_password: replace-with-ssh-password\n"
        "  ansible_paramiko_look_for_keys: false\n"
        "architecture_by_host:\n  198.51.100.1: x86_64\n"
        "default_architecture: x86_64\nhost_ssh:\nautomation_agent_artifacts:\n"
        "  x86_64:\n    source: /artifacts/agent.rpm\n"
    )
    result = subprocess.run([str(renderer), str(config), str(output)], capture_output=True, text=True, check=False)
    assert result.returncode == 0, result.stderr
    rendered = output.read_text()
    assert rendered.count('"agent_architecture": "x86_64"') == 100
    assert rendered.count('"ansible_connection": "paramiko"') == 100
    assert rendered.count('"ansible_port": "22"') == 100
    assert rendered.count('"ansible_user": "operator"') == 100
    assert rendered.count('"ansible_password": "replace-with-ssh-password"') == 100
    assert rendered.count('"ansible_paramiko_look_for_keys": "false"') == 100
    assert "ansible_private_key_file" not in rendered
    assert "ansible_ssh_private_key_file" not in rendered
    assert "ansible_ssh_common_args" not in rendered
    assert "ssh_config" not in rendered

    incomplete = tmp_path / "incomplete.yml"
    incomplete.write_text(config.read_text().replace("default_architecture: x86_64\n", ""))
    rejected = subprocess.run([str(renderer), str(incomplete), str(tmp_path / "rejected.yml")], capture_output=True, text=True, check=False)
    assert rejected.returncode != 0
    assert "missing architecture mapping" in rejected.stderr


def test_ops_manager_uses_default_rpm_without_checksum_enforcement() -> None:
    ops_manager_defaults = (PROJECT_ROOT / "roles/ops_manager/defaults/main.yml").read_text()
    ops_manager_tasks = (PROJECT_ROOT / "roles/ops_manager/tasks/main.yml").read_text()
    documentation = (PROJECT_ROOT / "README.md").read_text()
    group_vars = "\n".join(
        (PROJECT_ROOT / relative_path).read_text()
        for relative_path in (
            "inventory/docker/group_vars/all.yml",
            "inventory/real/group_vars/all.yml",
        )
    )
    appdb_tasks = (PROJECT_ROOT / "roles/mongodb_appdb/tasks/main.yml").read_text()
    automation_agent_tasks = (PROJECT_ROOT / "roles/mongodb_automation_agent/tasks/main.yml").read_text()

    assert "ops_manager_rpm_source: https://downloads.mongodb.com/on-prem-mms/rpm/mongodb-mms-9.0.2.532.20261110T1952Z.x86_64.rpm" in ops_manager_defaults
    for content in (ops_manager_defaults, ops_manager_tasks, documentation, group_vars):
        assert "ops_manager_rpm_checksum" not in content
    assert "OPS_MANAGER_RPM" not in documentation
    assert "OPS_MANAGER_SHA256" not in documentation
    assert "checksum:" not in ops_manager_tasks
    assert "ansible.builtin.copy:" in ops_manager_tasks
    assert "ansible.builtin.get_url:" in ops_manager_tasks
    assert ops_manager_tasks.index("Wait for AppDB TCP reachability") < ops_manager_tasks.index("Install the Ops Manager RPM") < ops_manager_tasks.index("Render the Ops Manager properties file") < ops_manager_tasks.index("Enable and start Ops Manager") < ops_manager_tasks.index("Poll the Ops Manager HTTP endpoint")
    required_variables = (
        "mongodb_enterprise_rpm_source", "mongodb_enterprise_rpm_checksum",
        "automation_agent_artifact.source", "checksum: \"{{ mongodb_enterprise_rpm_checksum }}\"",
    )
    for variable_name in required_variables:
        assert variable_name in appdb_tasks + automation_agent_tasks
    assert "automation_agent_artifact.checksum" not in automation_agent_tasks
    assert "checksum:" not in automation_agent_tasks


def test_ops_manager_http_port_contract_manages_vendor_config_in_place() -> None:
    defaults = (PROJECT_ROOT / "roles/ops_manager/defaults/main.yml").read_text()
    tasks = (PROJECT_ROOT / "roles/ops_manager/tasks/main.yml").read_text()
    handlers = (PROJECT_ROOT / "roles/ops_manager/handlers/main.yml").read_text()
    compose = (PROJECT_ROOT / "containers/compose.yml").read_text()
    docker_vars = (PROJECT_ROOT / "inventory/docker/group_vars/all.yml").read_text()
    real_vars = (PROJECT_ROOT / "inventory/real/group_vars/all.yml").read_text()
    renderer = (PROJECT_ROOT / "scripts/docker/render-network-inventory.py").read_text()
    readme, comparison = (PROJECT_ROOT / "README.md").read_text().split(
        "## Comparison With Karl Denby's `mongo-infra-docker`", maxsplit=1
    )

    assert "ops_manager_http_port: 8081" in defaults
    assert "ops_manager_mms_config_path: /opt/mongodb/mms/conf/mms.conf" in defaults
    assert 'ops_manager_central_url: "http://{{ ops_manager_host }}:{{ ops_manager_http_port }}"' in defaults
    assert all("ops_manager_http_port: 8081" in content for content in (docker_vars, real_vars, renderer))
    assert '"8081:8081"' in compose
    assert '"8080:8080"' not in compose
    assert "ansible.builtin.lineinfile:" in tasks
    assert 'path: "{{ ops_manager_mms_config_path }}"' in tasks
    assert "regexp: '^BASE_PORT='" in tasks
    assert 'line: "BASE_PORT={{ ops_manager_http_port }}"' in tasks
    assert tasks.index("Install the Ops Manager RPM") < tasks.index("Configure the Ops Manager HTTP port") < tasks.index("Apply pending Ops Manager configuration changes") < tasks.index("Enable and start Ops Manager") < tasks.index("Poll the Ops Manager HTTP endpoint")
    assert "notify: Restart Ops Manager" in tasks
    assert "Restart Ops Manager" in handlers
    assert 'url: "http://127.0.0.1:{{ ops_manager_http_port }}/"' in tasks
    assert "status_code: [200, 302, 303, 401, 403]" in tasks
    assert "8080" not in "\n".join((defaults, tasks, compose, docker_vars, real_vars, renderer, readme))
    assert "publishes `8080`/`8443`" in comparison


@pytest.mark.parametrize(
    "path",
    [
        path for path in PROJECT_ROOT.rglob("*")
        if path.is_file() and "tests" not in path.parts
        and ".venv" not in path.parts and ".local" not in path.parts
        and (path.suffix in {".cfg", ".j2", ".sh", ".yaml", ".yml"} or path.name == "Dockerfile")
    ],
)
def test_implementation_files_do_not_couple_to_existing_projects(path: Path) -> None:
    implementation = path.read_text()
    forbidden_references = ("script/", "/infra", "runtime", "app/", "karl-denby")
    assert not any(reference in implementation.lower() for reference in forbidden_references)


def test_project_owned_implementation_has_no_key_generation_or_docker_exec_shortcut() -> None:
    owned_paths = (
        "containers/compose.yml",
        "containers/rhel9/Dockerfile",
        "containers/rhel9/entrypoint.sh",
        "inventory/docker/group_vars/all.yml",
        "scripts/docker/start.sh",
        "scripts/docker/install-ops-manager.sh",
        "scripts/docker/render-network-inventory.py",
        "scripts/hosts/install-ops-manager.sh",
    )
    forbidden_references = (
        ".local/ssh",
        "ssh-keygen -t",
        "ssh-keygen -f",
        "authorized_keys",
        "/bootstrap",
        "docker exec",
        "ansible_connection: local",
    )
    project_text = "\n".join(
        (PROJECT_ROOT / path).read_text() for path in owned_paths
    ).lower()
    assert not any(reference in project_text for reference in forbidden_references)
