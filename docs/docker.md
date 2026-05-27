# Running AgentStack in Docker

This page covers the supported Docker workflow for AgentStack. The provided
`Dockerfile` and `docker-compose.yml` stand up two services -- an Ollama
runtime and the AgentStack server -- so you can try the project end-to-end
with **zero local setup** beyond Docker itself.

## Why Docker?

AgentStack supports two model backends: **MLX** (Apple Silicon, host-native)
and **Ollama** (cross-platform). The MLX path can't be containerized -- Apple
Silicon Metal acceleration is a host-only feature and isn't available inside
a Linux container -- so the Docker image targets the **Ollama backend only**.

Use the Docker workflow when you want:

- A reproducible install with no Python/venv friction.
- An identical setup on macOS (Intel), Linux, or Windows (WSL2).
- A self-contained playground you can throw away with `docker compose down -v`.

For the fastest inference on Apple Silicon, install AgentStack on the host
and use the MLX backend instead -- see [installation.md](installation.md).

## Quickstart

```bash
# 1. From the repo root, bring the stack up.
docker compose up -d

# 2. Pull a default model into the Ollama container (one-time, ~5 GB).
docker compose exec ollama ollama pull llama3.1

# 3. Sanity-check the API.
curl http://localhost:8000/v1/health
# {"status":"ok",...}
```

Open `http://localhost:8000/v1/health` in a browser to confirm the server is
live. The first `compose up` builds the AgentStack image, which takes a few
minutes; subsequent starts are fast.

## Pulling models

Models live in the Ollama container's named volume (`agentstack-ollama-data`)
and persist across restarts. Pull additional models any time:

```bash
docker compose exec ollama ollama pull llama3.1            # general 8B chat
docker compose exec ollama ollama pull qwen2.5-coder:14b   # default coder
docker compose exec ollama ollama pull nomic-embed-text    # embeddings (RAG)
```

List what's installed:

```bash
docker compose exec ollama ollama list
```

The Makefile shortcut `make docker-pull-models` pulls the two defaults
(`llama3.1` and `qwen2.5-coder:14b`) in one go.

> Models are **not** pulled automatically on first start. The compose file
> only starts the Ollama daemon; you must run a `pull` before AgentStack can
> serve any model.

## Using the API from the host

The AgentStack HTTP API is published on port `8000` of the host:

```bash
# List backends and configured models.
curl http://localhost:8000/v1/backends

# Send a chat request.
curl -X POST http://localhost:8000/v1/chat \
    -H 'Content-Type: application/json' \
    -d '{"model": "llama3.1", "messages": [{"role": "user", "content": "hi"}]}'
```

If you set `AGENTSTACK_API_TOKEN` (see below), add
`-H 'Authorization: Bearer <token>'` to every request.

## Custom workspace mount

By default the compose file bind-mounts `./workspace` (relative to the repo)
into the container at `/workspace`. Edit that line in `docker-compose.yml` to
point at any directory you want the agent to operate on:

```yaml
volumes:
  - /Users/you/projects/my-repo:/workspace:rw
```

On Linux, ensure the host directory is owned by uid `1000` (the `agentstack`
user inside the container) or the agent won't be able to write to it:

```bash
sudo chown -R 1000:1000 ./workspace
```

## Enabling the API token

To require authentication on every request, set `AGENTSTACK_API_TOKEN` before
bringing the stack up. The easiest approach is a `.env` file next to
`docker-compose.yml`:

```bash
echo "AGENTSTACK_API_TOKEN=$(openssl rand -hex 32)" > .env
docker compose up -d
```

Compose will pick the variable up and inject it into the AgentStack
container. Clients must then send `Authorization: Bearer <token>`.

## Resource sizing

LLM memory requirements are dominated by the model you load, not by
AgentStack itself. Rough guidance:

| Profile      | RAM   | Models that fit (Q4 quantization)        |
| ------------ | ----- | ---------------------------------------- |
| Minimum      | 16 GB | `llama3.2:3b`, `qwen2.5:3b`, embeddings  |
| Recommended  | 32 GB | `llama3.1` (8B), `qwen2.5-coder:14b`     |
| Comfortable  | 64 GB | The defaults plus a vision model in MLX  |

Give Docker Desktop at least **12 GB** of RAM in its settings if you're on
macOS or Windows -- the default 8 GB is not enough to load `llama3.1`.

GPU acceleration is supported via NVIDIA Container Toolkit; add a `deploy`
block with `gpus: all` to the `ollama` service if you have a CUDA card.

## Updating

```bash
git pull
docker compose pull               # refresh ollama/ollama:latest
docker compose up -d --build      # rebuild the AgentStack image
```

Pulled models survive the update because they live in the named volume.

## Stopping and cleaning up

```bash
docker compose down               # stop containers, keep volumes
docker compose down -v            # also remove the ollama-data volume
                                  # (deletes all pulled models)
```

## Limitations

- **No MLX backend.** Apple Silicon Metal acceleration is unavailable inside
  Linux containers. Use the host-native install for the MLX path.
- **No vision model out of the box.** AgentStack's vision support uses
  `mlx-vlm`, which is MLX-only. The Ollama vision models (`llava`,
  `bakllava`) work but aren't wired into AgentStack's vision pipeline yet.
- **Embeddings need a separate pull.** RAG requires
  `ollama pull nomic-embed-text` (or another embedding model).
- **First request is slow.** Ollama lazily loads the model into memory on
  the first inference call. Expect 5-30 s of cold start.

## Troubleshooting

### `ollama pull` hangs or errors

Check the Ollama service logs:

```bash
docker compose logs -f ollama
```

The most common cause is the container not having outbound network access.
On corporate networks, set `HTTPS_PROXY` in the `ollama` service environment.

### `agentstack` keeps restarting / unhealthy

```bash
docker compose logs -f agentstack
```

If you see `Connection refused` to `http://ollama:11434`, the Ollama service
isn't healthy yet. Wait 30 s and check again -- the `depends_on:
service_healthy` gate should normally handle this, but a slow first start
can race it.

### Out of memory (OOM) during inference

The container is being killed because the model doesn't fit in available
RAM. Either:

- Increase Docker Desktop's memory allocation (Preferences -> Resources).
- Pull a smaller model: `ollama pull llama3.2:3b`.
- Use a more aggressive quantization (`:q4_K_S` suffix).

### `Permission denied` writing to /workspace

On Linux, the bind-mounted `./workspace` directory must be writable by uid
`1000`. Fix with:

```bash
sudo chown -R 1000:1000 ./workspace ./logs
```

### Port 8000 or 11434 already in use

Edit the `ports:` mapping in `docker-compose.yml`:

```yaml
ports:
  - "18000:8000"      # host 18000 -> container 8000
```

Then access AgentStack at `http://localhost:18000`.
