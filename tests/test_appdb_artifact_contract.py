from __future__ import annotations

import re
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DOCKER_RPM_SOURCE = (
    "https://repo.mongodb.com/yum/redhat/8/mongodb-enterprise/9.0/x86_64/"
    "RPMS/mongodb-enterprise-server-9.0.2-1.el8.x86_64.rpm"
)
DOCKER_RPM_CHECKSUM = (
    "sha256:fd83d68f9bddf27244d57565b49035095e3291f87e259ffa4dd4d15e027c16a0"
)


def test_docker_group_vars_own_verified_appdb_artifact_values() -> None:
    group_vars = (PROJECT_ROOT / "inventory/docker/group_vars/all.yml").read_text()

    assert f"mongodb_enterprise_rpm_source: {DOCKER_RPM_SOURCE}" in group_vars
    assert f"mongodb_enterprise_rpm_checksum: {DOCKER_RPM_CHECKSUM}" in group_vars
    assert re.search(r"^mongodb_enterprise_rpm_source: https://", group_vars, re.MULTILINE)
    assert re.search(
        r"^mongodb_enterprise_rpm_checksum: sha256:[0-9a-fA-F]{64}$",
        group_vars,
        re.MULTILINE,
    )


def test_real_group_vars_own_verified_appdb_artifact_values() -> None:
    group_vars = (PROJECT_ROOT / "inventory/real/group_vars/all.yml").read_text()

    assert f"mongodb_enterprise_rpm_source: {DOCKER_RPM_SOURCE}" in group_vars
    assert f"mongodb_enterprise_rpm_checksum: {DOCKER_RPM_CHECKSUM}" in group_vars
    assert "absolute controller-local path or HTTPS" in group_vars
    assert "exact sha256:<64 hexadecimal characters> value" in group_vars


def test_readme_uses_inventory_owned_appdb_configuration() -> None:
    readme = (PROJECT_ROOT / "README.md").read_text()

    assert "export MONGODB_RPM" not in readme
    assert "export MONGODB_SHA256" not in readme
    assert '-e "mongodb_enterprise_rpm_source=' not in readme
    assert '-e "mongodb_enterprise_rpm_checksum=' not in readme
    assert "inventory/docker/group_vars/all.yml" in readme
    assert "inventory/real/group_vars/all.yml" in readme
    assert "absolute controller-local RPM path or HTTPS URL" in readme
    assert "ops_manager_rpm_source=/absolute/path/mongodb-mms.rpm" in readme


def test_generated_docker_network_inventory_stays_address_focused() -> None:
    renderer = (PROJECT_ROOT / "scripts/docker/render-network-inventory.py").read_text()

    assert "mongodb_enterprise_rpm_source" not in renderer
    assert "mongodb_enterprise_rpm_checksum" not in renderer


def test_appdb_role_preserves_source_validation_and_checksum_enforcement() -> None:
    tasks = (PROJECT_ROOT / "roles/mongodb_appdb/tasks/main.yml").read_text()

    required_contract = (
        "mongodb_enterprise_rpm_source is match('^(?:/|https://)')",
        "mongodb_enterprise_rpm_checksum is match('^sha256:[0-9a-fA-F]{64}$')",
        "Verify the controller-local MongoDB RPM checksum",
        "checksum: \"{{ mongodb_enterprise_rpm_checksum }}\"",
        "Verify the staged MongoDB RPM checksum",
        "Reject a missing or mismatched staged MongoDB RPM",
    )

    assert all(value in tasks for value in required_contract)
