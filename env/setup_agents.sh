#!/usr/bin/env bash
# Install the agent CLIs inside WSL, pinned to the versions checked against --help in flow/tiers.toml.
# Run as root. Each CLI still needs a one-time interactive login by Pranav (claude, then codex login).
set -euo pipefail
# WSL appends the Windows PATH; never let it pick Windows npm or node.
export PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin

CLAUDE_VERSION=2.1.212
CODEX_VERSION=0.144.5
NODE_VERSION=v22.24.0   # claude-code needs node >= 22; noble's apt nodejs is 18

if [ "$(node --version 2>/dev/null)" != "$NODE_VERSION" ]; then
    tar=node-$NODE_VERSION-linux-x64.tar.xz
    tmp=$(mktemp -d)
    curl -fsSL "https://nodejs.org/dist/$NODE_VERSION/$tar" -o "$tmp/$tar"
    curl -fsSL "https://nodejs.org/dist/$NODE_VERSION/SHASUMS256.txt" | grep " $tar\$" > "$tmp/sum"
    (cd "$tmp" && sha256sum -c sum)
    rm -rf /opt/node && mkdir -p /opt/node && tar -xJf "$tmp/$tar" -C /opt/node --strip-components=1
    ln -sf /opt/node/bin/node /opt/node/bin/npm /opt/node/bin/npx /usr/local/bin/
    rm -rf "$tmp"
fi
node --version
npm config set prefix /usr/local
npm install -g "@anthropic-ai/claude-code@$CLAUDE_VERSION" "@openai/codex@$CODEX_VERSION"
claude --version
codex --version
