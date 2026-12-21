# Same toolchain as the WSL2 Ubuntu 24.04 setup: both run env/setup.sh.
# Build from the bench root:  docker build -f env/Dockerfile -t agentflow-tools .
# Run:  docker run --rm -it -v "$PWD":/bench agentflow-tools make lint
# ORFS is not in this image; env/run_orfs.sh runs the official ORFS image separately.
FROM ubuntu:24.04
COPY env/setup.sh /tmp/setup.sh
RUN bash /tmp/setup.sh && rm -rf /tmp/setup.sh /var/lib/apt/lists/*
ENV PATH=/opt/agentflow-venv/bin:$PATH
WORKDIR /bench
