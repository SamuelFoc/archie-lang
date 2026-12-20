# Development image of the Archie backend for compose.yaml. It needs the
# Docker CLI to start sandbox containers through the host's Docker socket.
FROM ghcr.io/astral-sh/uv:python3.13-bookworm-slim
COPY --from=docker:cli /usr/local/bin/docker /usr/local/bin/docker
# Keep the environment out of the (bind-mounted) repository, whose .venv
# belongs to the host.
ENV UV_PROJECT_ENVIRONMENT=/opt/venv UV_LINK_MODE=copy
