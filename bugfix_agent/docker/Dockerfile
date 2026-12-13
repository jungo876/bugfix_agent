# Sandbox the agent's shell commands run in. No network at runtime, so the
# tools the agent needs (pytest, git, ripgrep) are baked in here.
FROM python:3.12-slim

RUN apt-get update \
 && apt-get install -y --no-install-recommends git ripgrep procps \
 && rm -rf /var/lib/apt/lists/* \
 && pip install --no-cache-dir pytest==8.3.* \
 && git config --system --add safe.directory '*'

WORKDIR /workspace
