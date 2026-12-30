FROM python:3.12.13-slim-bookworm@sha256:4766d8b510c428e595d74b9cc5bbb2fae8e26316fffb4adc89908d79aacd58a2

RUN apt-get update \
    && apt-get install -y --no-install-recommends git patch procps \
    && rm -rf /var/lib/apt/lists/*

# Needed by huey's own test suite. No Redis server is available.
RUN pip install --no-cache-dir redis==7.1.0 peewee==3.18.3

COPY huey /app/huey
WORKDIR /app/huey

# One commit with no history, so the agent can use git diff.
RUN git init -q . \
    && git config user.name task \
    && git config user.email task@example.com \
    && git add -A \
    && git commit -q -m "Starting point"
