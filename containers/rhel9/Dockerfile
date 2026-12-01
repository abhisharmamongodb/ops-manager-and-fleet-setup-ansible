FROM registry.access.redhat.com/ubi9/ubi-init

RUN dnf install -y hostname openssh-server openssh-clients procps-ng sudo python3 \
    && dnf clean all \
    && useradd --create-home --shell /bin/bash ansible \
    && printf 'ansible:ansible\n' | chpasswd \
    && printf 'ansible ALL=(ALL) NOPASSWD: ALL\n' > /etc/sudoers.d/ansible \
    && chmod 0440 /etc/sudoers.d/ansible \
    && printf '%s\n' \
      'PasswordAuthentication yes' \
      'KbdInteractiveAuthentication no' \
      'UsePAM yes' \
      > /etc/ssh/sshd_config.d/99-ansible-fixture.conf \
    && ssh-keygen -A \
    && sshd -t \
    && systemctl enable sshd

COPY entrypoint.sh /usr/local/bin/fixture-entrypoint
RUN chmod 0755 /usr/local/bin/fixture-entrypoint

STOPSIGNAL SIGRTMIN+3
ENTRYPOINT ["/usr/local/bin/fixture-entrypoint"]
