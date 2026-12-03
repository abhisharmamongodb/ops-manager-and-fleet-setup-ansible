# Isolated Ops Manager Ansible Fixture

This independently authored Ansible project installs a standalone MongoDB AppDB from an RPM artifact supplied by the operator and MongoDB Ops Manager from its default RPM URL. The same SSH-based playbook supports either disposable RHEL 9 Docker targets or operator-provided RHEL 9 VMs, including AWS EC2 instances.

## Scope And Non-Goals

The project covers RHEL 9 baseline packages, checksum-verified MongoDB AppDB RPM staging, source-based Automation Agent RPM staging, AppDB readiness, Ops Manager installation, and a local HTTP health check. A separate, post-setup playbook can install Automation Agents after a human completes first-user, project, and API-key setup. It deliberately does not configure MongoDB authentication, first-user signup, projects, API keys, backup, TLS, credentials, production hardening, CI, or service integrations.

MongoDB AppDB and Automation Agent RPMs, credentials, certificates, and all generated state are supplied or created by the operator and are not committed. This framework is independently authored and does not import or execute external automation projects.

## Layout

- `containers/`: UBI 9 systemd/SSH Docker fixture using an unprivileged systemd setup.
- `inventory/docker/`: native SSH inventory for the published Docker SSH ports.
- `inventory/real/`: an editable, ignored real-VM inventory derived from the tracked example.
- `inventory/aws/`: tracked examples and key-based SSH settings for RHEL 9 EC2 instances; the filled-in copies are ignored.
- `keys/`: ignored location for SSH private keys, such as the EC2 key pair's `keys/aws/*.pem`.
- `playbooks/`: SSH ping and dependency-ordered installation playbooks.
- `roles/`: RHEL baseline, AppDB, and Ops Manager roles using built-in Ansible modules.
- `scripts/docker/`: controller-backed Docker workflows: `start.sh`, `install-ops-manager.sh`, `install-automation-agents.sh`, and `render-network-inventory.py`.
- `scripts/hosts/`: operator-machine workflows: `install-ops-manager.sh`, `install-automation-agents.sh`, and `render-automation-agent-inventory.py`.
- `scripts/start-docker.sh`, `scripts/install.sh`, `scripts/install-docker-network.sh`, `scripts/install-automation-agents.sh`, `scripts/install-docker-automation-agents.sh`, `scripts/render-docker-network-inventory.py`, and `scripts/render-automation-agent-inventory.py`: compatibility aliases for existing users; use the canonical paths above for new commands.
- `tests/`: static, offline project contracts.

## Tool Setup

Run all commands below from `/Users/abhi.sharma/workspace/om-setup`:

```bash
cd /Users/abhi.sharma/workspace/om-setup
python -m venv .venv
.venv/bin/pip install -r requirements-dev.txt
```

Docker Compose and a Docker daemon are required only for the local fixture. The static tests and syntax checks do not install packages on managed hosts.

## Docker Hardware Requirements

For the local Ops Manager run, give Docker Desktop at least 8 GB of memory;
12 GB or more is preferable because the Ops Manager JVM and MongoDB run
concurrently. Allow amd64 emulation on Apple Silicon and keep at least 10 GB
of free Docker disk space. Confirm the daemon before starting:

```bash
docker info --format '{{.ServerVersion}}'
docker context show
```

## Artifact Sources And Checksums

The MongoDB AppDB role requires an absolute controller-local RPM path or HTTPS URL with a checksum exactly `sha256:` followed by 64 hexadecimal characters. Automation Agent artifacts require only an absolute controller-local RPM path or HTTP(S) URL; they are downloaded without checksum enforcement.

Ops Manager defaults to `https://downloads.mongodb.com/on-prem-mms/rpm/mongodb-mms-9.0.2.532.20261110T1952Z.x86_64.rpm` and does not enforce a checksum. To use a local Ops Manager RPM instead, pass `-e "ops_manager_rpm_source=/absolute/path/mongodb-mms.rpm"`; no checksum is needed.

The verified AppDB source and its exact SHA-256 digest are configured in both
`inventory/docker/group_vars/all.yml` and `inventory/real/group_vars/all.yml`.
Replace both values together when using a different artifact: use an absolute
controller-local RPM path or HTTPS URL and the artifact's exact `sha256:`
digest. The generated Docker network inventory remains address-focused; Ansible
loads these group variables from the inventory directory. The Ops Manager RPM
defaults to the URL in the role defaults and requires no source or checksum
override.

## Complete Local Docker Run

Run this sequence from the project root. The installation runs inside an
Ansible controller container attached to the same Docker network, so its
inventory uses the target container IPs and SSH port 22 rather than the host
ports 2222/2223.

```bash
cd /Users/abhi.sharma/workspace/om-setup

python -m venv .venv
.venv/bin/pip install -r requirements-dev.txt

docker info --format '{{.ServerVersion}}'
./scripts/docker/start.sh
docker compose -f containers/compose.yml ps

nc -vz 127.0.0.1 2222
nc -vz 127.0.0.1 2223
.venv/bin/ansible-playbook -i inventory/docker/hosts.yml playbooks/ping.yml

./scripts/docker/install-ops-manager.sh

docker compose -f containers/compose.yml ps
curl -i http://127.0.0.1:8081/
```

The expected HTTP response is normally a redirect to the login/setup page.
Run the install command a second time to verify idempotence.

## Docker Workflows

### Optional Host-Direct Published-Port Workflow

Use this only when you intentionally want Ansible to run on the operator
machine against Docker's published SSH ports. The canonical Docker setup uses
the controller-backed `scripts/docker/install-ops-manager.sh` workflow above;
the host wrapper here is the direct-Ansible counterpart.

Start the fixture:

```bash
./scripts/docker/start.sh
```

The wrapper validates the Compose configuration and starts UBI 9 amd64 systemd/SSH targets without `privileged: true`. Compose supplies the host cgroup namespace, cgroup mount, `/run` tmpfs mounts, and systemd stop signal. Docker Desktop may emulate amd64 on Apple Silicon. AppDB SSH is published at `127.0.0.1:2222`; Ops Manager SSH is published at `127.0.0.1:2223`. Ops Manager HTTP and HTTPS are published at host ports `8081` and `8443`.

The Ops Manager role manages `BASE_PORT=8081` in `/opt/mongodb/mms/conf/mms.conf`; its Ansible health check runs on the target at `http://127.0.0.1:8081/`.

Docker authentication is the public fixture-only credential `ansible` / `ansible`; it is not secure and must never be used for real hosts. The Docker inventory uses Ansible's built-in Paramiko connection plugin. Verify SSH and the Ansible connection before an RPM installation:

```bash
nc -vz 127.0.0.1 2222
nc -vz 127.0.0.1 2223
.venv/bin/ansible all -i inventory/docker/hosts.yml -m ansible.builtin.ping -vv
.venv/bin/ansible-playbook -i inventory/docker/hosts.yml playbooks/ping.yml
```

Install directly from the operator machine with the host wrapper. Additional options are forwarded unchanged to Ansible:

```bash
./scripts/hosts/install-ops-manager.sh inventory/docker/hosts.yml
```

Verify the HTTP endpoint and repeat the same installation command to check idempotence:

```bash
curl http://127.0.0.1:8081/
```

The response may be a redirect or an authentication response before first-user setup. First-user browser setup remains a manual step.

Clean up the disposable fixture when finished:

```bash
docker compose -f containers/compose.yml down --volumes --remove-orphans
docker compose -f containers/compose.yml -f containers/compose.s390x.yml down --volumes --remove-orphans
rm -f inventory/docker/hosts.network.generated.yml
rm -rf .venv
```

### Network-Controller Workflow

Use this Docker Desktop-compatible path when the host cannot route directly to Docker container IPs. It preserves the host-side published-port workflow above. After the fixture starts, the wrapper discovers the `appdb` and `ops-manager` IPv4 addresses on `om_fixture`, writes the ignored `inventory/docker/hosts.network.generated.yml`, and starts an attached Ansible controller on that same network. The generated inventory reaches both SSH targets on port `22` through Paramiko and passes the discovered addresses as `appdb_host` and `ops_manager_host`.

```bash
./scripts/docker/start.sh
./scripts/docker/install-ops-manager.sh
```

The controller has no published ports and no Docker socket. It runs the existing SSH playbook rather than using a container-shell shortcut or an Ansible local connection.

```bash
curl http://127.0.0.1:8081/
```

An RPM stored outside this repository may need an additional read-only controller bind mount to be usable as a controller-local source. Otherwise, use the existing HTTPS source contract. Do not invent a checksum or download artifacts during setup.

## Real VM Workflow

Create the ignored operator inventory, then replace every TEST-NET address and SSH port with values for the two RHEL 9 VMs:

```bash
cp inventory/real/hosts.example.yml inventory/real/hosts.yml
```

Real VM defaults are centralized in `inventory/real/group_vars/all.yml`: Paramiko connection, shared `ansible_user`, shared `ansible_password`, and `ansible_paramiko_look_for_keys: false`. The tracked password is only the non-secret `replace-with-ssh-password` placeholder. Store real passwords only in the ignored inventory or protected Ansible Vault storage. Add `ansible_user`, `ansible_password`, or other host variables directly under an individual host when one IP needs an override. Real examples require neither private keys nor an OpenSSH configuration file. Host-key checking stays enabled by default for real VMs.

In `inventory/real/group_vars/all.yml`, set `appdb_host` to an address reachable from the Ops Manager VM and set `ops_manager_host` to the address clients use to reach Ops Manager. Replace both AppDB artifact values together when using a different absolute controller-local RPM path or HTTPS URL and its exact `sha256:` digest. Ops Manager uses the default URL above unless an optional local `ops_manager_rpm_source` override is passed without a checksum.

Run the same playbook through native SSH:

```bash
./scripts/hosts/install-ops-manager.sh inventory/real/hosts.yml
```

No container-shell shortcut is used: all package, service, configuration, readiness, and health work runs through Ansible's SSH connection to each target. First-user browser setup remains manual.

## AWS EC2 Workflow

`inventory/aws/` runs the same playbooks against RHEL 9 EC2 instances. Ansible runs on the operator machine through the `scripts/hosts/` wrappers and connects over SSH as `ec2-user` with a key pair; no controller container is involved.

### Prerequisites

The AWS infrastructure is created outside this project and must exist first:

- **Instances**: RHEL 9 x86_64 instances in one VPC subnet, each with a public IP: one AppDB host with at least 4 GB of memory (for example `t3a.medium`), one Ops Manager host with at least 8 GB (for example `r7a.medium`), and any number of Automation Agent hosts. Give each a root volume of at least 20 GB; the RHEL AMI defaults to 10 GB.
- **Key pair**: the instances are launched with an EC2 key pair whose private key is saved, mode `0600`, at `keys/aws/OmSetupKeyPair-eu-central-1.pem`. The `keys/` directory is ignored by Git. `inventory/aws/group_vars/all.yml` points `ansible_ssh_private_key_file` at this path.
- **Security group**: allows SSH (`22`) and Ops Manager HTTP (`8081`) from the operator machine, and all traffic between instances inside the VPC.

Instances reach each other only by **private IP**. A security group that allows the VPC range does not allow one instance to reach another instance's public IP, so AppDB, `mmsBaseUrl`, and the agent RPM URL below all use private addresses. The operator machine uses the public addresses.

`inventory/aws/group_vars/all.yml` connects with Paramiko as `ec2-user`, which has passwordless sudo on RHEL AMIs. It disables host-key checking because new instances present new host keys and EC2 reuses addresses.

### 1. Inventory And SSH Check

Create the ignored inventory from the example:

```bash
cp inventory/aws/hosts.example.yml inventory/aws/hosts.yml
```

In `inventory/aws/hosts.yml`, set:

- `ansible_host` for `appdb_ec2` and `ops_manager_ec2` to each instance's **public** IP, which Ansible connects to;
- `appdb_host` to the AppDB **private** IP, which Ops Manager connects to;
- `ops_manager_host` to the Ops Manager **public** IP, which becomes `mms.centralUrl`, the address a browser uses.

Wait for SSH on freshly launched instances, then run the ping playbook:

```bash
.venv/bin/ansible -i inventory/aws/hosts.yml om_targets \
  -m ansible.builtin.wait_for_connection -a 'timeout=420 sleep=10'
.venv/bin/ansible-playbook -i inventory/aws/hosts.yml playbooks/ping.yml
```

### 2. Install AppDB And Ops Manager

```bash
./scripts/hosts/install-ops-manager.sh inventory/aws/hosts.yml
curl -i http://<ops-manager-public-ip>:8081/
```

The expected response is a `303` redirect to `/account/login`. The first run takes several minutes: baseline packages, both RPM downloads, and Ops Manager's first-start migrations. If the readiness poll times out on a small instance, rerun with `-e service_start_timeout=600` appended. Run the same command again to verify idempotence.

### 3. Manual Ops Manager Setup

Open `http://<ops-manager-public-ip>:8081/` in a browser. Create the first user, the project, and the Automation Agent API key. As in the other workflows, this repository never automates those steps.

### 4. Install Automation Agents

Create the ignored agent inventory and credential manifest. Keep the manifest private: it contains the API key.

```bash
cp inventory/aws/automation_agents.example.yml inventory/aws/automation_agents.yml
cp inventory/aws/automation_agent_config.example.yml inventory/aws/automation_agent_config.yml
chmod 600 inventory/aws/automation_agent_config.yml
```

In `inventory/aws/automation_agents.yml`:

- list one host per agent instance, with its **public** IP as `ansible_host` and `agent_architecture` set to `x86_64` or `aarch64`;
- replace `10.0.1.20` in the artifact `source` URLs with the Ops Manager **private** IP.

In `inventory/aws/automation_agent_config.yml`, set `mmsGroupId`, `mmsApiKey`, and `mmsBaseUrl: http://<ops-manager-private-ip>:8081`.

The example installs the agent RPM that Ops Manager itself serves from `/download/agent/automation/`, at Ops Manager's own agent version (`109.0.2.9380` for Ops Manager 9.0.2):

- **Why not Cloud Manager "latest"**: Cloud Manager's `latest` agent packages (13.x) are below Ops Manager's minimum agent version. Ops Manager flags them as deprecated, disables new deployments in the UI, and tells them to switch versions through `mms.centralUrl`, which the agents cannot reach from inside the VPC.
- **Why `gpg_check: false`**: the RPM Ops Manager serves is unsigned, so the example sets `gpg_check: false` for it. Every other source is still GPG-verified.

Wait for SSH, install, and verify the service and version without printing the API key:

```bash
.venv/bin/ansible -i inventory/aws/automation_agents.yml automation_agents \
  -m ansible.builtin.wait_for_connection -a 'timeout=420 sleep=10'
./scripts/hosts/install-automation-agents.sh \
  inventory/aws/automation_agents.yml \
  inventory/aws/automation_agent_config.yml
.venv/bin/ansible automation_agents -i inventory/aws/automation_agents.yml \
  -b -m ansible.builtin.shell \
  -a 'rpm -q mongodb-mms-automation-agent-manager && systemctl is-active mongodb-mms-automation-agent.service'
```

The agents then appear under the project's Agents view, and new deployments are available once they report Ops Manager's agent version.

To switch an installed agent to a different RPM, change `source` and remove the staged RPM first. The download step keeps an existing `/var/tmp/mongodb-mms-automation-agent.rpm`.

```bash
.venv/bin/ansible automation_agents -i inventory/aws/automation_agents.yml \
  -b -m ansible.builtin.file -a 'path=/var/tmp/mongodb-mms-automation-agent.rpm state=absent'
```

### Clean Up

Terminate the instances with the same tooling that created them, then remove the ignored local copies:

```bash
rm -f inventory/aws/hosts.yml inventory/aws/automation_agents.yml inventory/aws/automation_agent_config.yml
```

## Automation Agent Workflow

This is a second, manual-boundary workflow. First run the existing Ops Manager installation above. Then, in the Ops Manager browser UI, create the first user, create the project, and create the Automation Agent API key. This repository never automates those actions.

Copy the ignored credential manifest and enter the manually created project values. Keep this file private: it contains the API key.

```bash
cp inventory/real/automation_agent_config.example.yml \
  inventory/real/automation_agent_config.yml
```

Copy the range manifest, set the inclusive IPv4 range, shared port, each host's architecture, and operator-supplied RPM source for every architecture that will be rolled out. The generated inventory inherits the shared Paramiko username/password from `inventory/real/group_vars/all.yml`; add `ansible_user` or `ansible_password` under `host_ssh` for a per-IP override. The tracked password is only the non-secret `replace-with-ssh-password` placeholder: keep real passwords in the ignored manifest or protected Ansible Vault storage. The real range example requires neither private keys nor an OpenSSH configuration file, and host-key checking remains enabled by default. The renderer supports only `x86_64`, `aarch64`, and `s390x`; every expanded address needs an explicit architecture unless `default_architecture` is set. Per-host SSH values in `host_ssh` override `common_ssh`.

```bash
cp inventory/real/automation_agents.example.yml inventory/real/automation_agents.yml
./scripts/hosts/render-automation-agent-inventory.py \
  inventory/real/automation_agents.yml \
  inventory/real/automation_agents.generated.yml
```

Automation Agent artifacts use an absolute controller-local RPM path or HTTP(S) source without a checksum. The RPM is GPG-verified unless its artifact entry sets `gpg_check: false`. Every example installs the agent RPM that Ops Manager itself serves, at Ops Manager's own agent version: `http://<ops-manager>:8081/download/agent/automation/mongodb-mms-automation-agent-manager-109.0.2.9380-1.<architecture>.rpm` for Ops Manager 9.0.2, where `<architecture>` is `x86_64`, `aarch64`, or `s390x`. Use an Ops Manager address the agent hosts can reach. Those RPMs are unsigned, so their entries set `gpg_check: false`. Cloud Manager's `latest` packages are below Ops Manager's minimum agent version, and Ops Manager disables new deployments while they are registered. MongoDB documentation says s390x Automation Agent support returns in Ops Manager 8.0.22; do not substitute another architecture when no s390x artifact exists.

Roll out over SSH with the separate wrapper. Pass `--limit` to begin with a subset of the generated `automation_agents` group:

```bash
./scripts/hosts/install-automation-agents.sh \
  inventory/real/automation_agents.generated.yml \
  inventory/real/automation_agent_config.yml \
  --limit 192.0.2.1
```

The rollout does not use a container-shell shortcut, create Ops Manager projects or API keys, or claim live registration. It only installs, configures, starts, and verifies the local Automation Agent service with the manually supplied values.

### Optional s390x Docker Fixture

This optional overlay emulates four s390x RHEL 9 Automation Agent hosts over the same Paramiko password SSH fixture contract. The services use static Docker IPs `172.20.0.10` through `172.20.0.13`; the Ops Manager container is fixed at `172.20.0.3`. Start the normal amd64 fixture first so Ops Manager is available:

```bash
./scripts/docker/start.sh
```

In the Ops Manager browser UI, manually create the project and Automation Agent API key. Copy the Docker config manifest and replace its `mmsGroupId`, `mmsApiKey`, and `mmsBaseUrl` values:

```bash
cp inventory/docker/automation_agent_config.s390x.example.yml \
  inventory/docker/automation_agent_config.s390x.yml
```

Both Docker s390x inventories install the s390x agent RPM served by the Ops Manager container, `http://172.20.0.3:8081/download/agent/automation/mongodb-mms-automation-agent-manager-109.0.2.9380-1.s390x.rpm`, with `gpg_check: false`. Override `automation_agent_artifacts.s390x.source` with an absolute local RPM path when needed. The rollout fails before installation when the source is blank; no artifact is downloaded during static validation.

Docker must have s390x binfmt/QEMU emulation support before the overlay can build and run. Start only the optional target with both Compose files:

```bash
docker compose -f containers/compose.yml -f containers/compose.s390x.yml \
  up -d --build \
  automation-agent-s390x automation-agent-s390x-2 \
  automation-agent-s390x-3 automation-agent-s390x-4
```

Use the ranged inventory and attached controller wrapper. The YAML range `172.20.0.[10:13]` expands to four hosts on SSH port 22:

```bash
./scripts/docker/install-automation-agents.sh \
  --limit automation_agents
```

Verify every agent service over SSH without printing the API key:

```bash
.venv/bin/ansible automation_agents \
  -i inventory/docker/automation_agents.s390x.range.example.yml \
  -b -m ansible.builtin.shell \
  -a 'systemctl is-enabled mongodb-mms-automation-agent.service && systemctl is-active mongodb-mms-automation-agent.service'
```

s390x Automation Agent availability depends on the selected Ops Manager version. MongoDB documentation says official IBM Z support returns in Ops Manager 8.0.22. This fixture validates the Ansible and configuration flow under Docker emulation, not production s390x performance.

## Static Validation

These checks are offline and do not execute an RPM installation:

```bash
.venv/bin/python -m pytest tests/test_project_contract.py
.venv/bin/python -m pytest tests/test_docker_network_controller.py
.venv/bin/ansible-inventory --graph -i inventory/docker/hosts.yml
.venv/bin/ansible-inventory --graph -i inventory/docker/automation_agents.s390x.example.yml
.venv/bin/ansible-inventory --graph -i inventory/docker/automation_agents.s390x.range.example.yml
.venv/bin/ansible-inventory --graph -i inventory/real/hosts.example.yml
python3 scripts/hosts/render-automation-agent-inventory.py \
  inventory/real/automation_agents.example.yml \
  inventory/real/automation_agents.generated.yml --force
.venv/bin/ansible-inventory --graph -i inventory/real/automation_agents.generated.yml
.venv/bin/ansible-playbook --syntax-check -i inventory/docker/hosts.yml playbooks/ping.yml
.venv/bin/ansible-playbook --syntax-check -i inventory/docker/hosts.yml playbooks/ops_manager.yml
.venv/bin/ansible-playbook --syntax-check -i inventory/docker/automation_agents.s390x.example.yml playbooks/automation_agents.yml
.venv/bin/ansible-playbook --syntax-check -i inventory/docker/automation_agents.s390x.range.example.yml playbooks/automation_agents.yml
.venv/bin/ansible-playbook --syntax-check -i inventory/real/hosts.example.yml playbooks/ping.yml
.venv/bin/ansible-playbook --syntax-check -i inventory/real/hosts.example.yml playbooks/ops_manager.yml
.venv/bin/ansible-playbook --syntax-check -i inventory/real/automation_agents.generated.yml playbooks/automation_agents.yml
.venv/bin/ansible-inventory --graph -i inventory/aws/hosts.example.yml
.venv/bin/ansible-inventory --graph -i inventory/aws/automation_agents.example.yml
.venv/bin/ansible-playbook --syntax-check -i inventory/aws/hosts.example.yml playbooks/ping.yml
.venv/bin/ansible-playbook --syntax-check -i inventory/aws/hosts.example.yml playbooks/ops_manager.yml
.venv/bin/ansible-playbook --syntax-check -i inventory/aws/automation_agents.example.yml playbooks/automation_agents.yml
```

## Comparison With Karl Denby's `mongo-infra-docker`

At [main commit `572f238be8c67714ac405de5ffff6b484fe05433`](https://github.com/karl-denby/mongo-infra-docker/tree/572f238be8c67714ac405de5ffff6b484fe05433), Karl Denby's main Docker path uses privileged UBI 8 systemd containers, installs RPMs during image build, colocates AppDB and Ops Manager in the `ops` container, publishes `8080`/`8443` plus other ports, and uses Compose/quick-start with a fixed five-minute wait and manual setup. Karl installs an Automation Agent RPM in its node Dockerfiles after manual group/API-key setup, but does not automate project or API-key creation and has no s390x artifact path. It does not provide this project's Ansible-over-SSH real-VM inventory contract.

This project uses UBI 9 amd64 SSH targets, runtime Ansible RPM staging with a required SHA-256 checksum for MongoDB AppDB and source-only Automation Agent artifacts, the default Ops Manager RPM URL without checksum enforcement, separate AppDB and Ops Manager targets, bounded readiness checks, and the same manual first-user boundary. Only installation-shape concepts are reused; no scripts, configuration files, or automation-agent configuration are copied or invoked.
