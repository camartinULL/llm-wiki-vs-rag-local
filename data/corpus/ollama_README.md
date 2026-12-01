# Ollama

This service runs [Ollama](https://ollama.com/) inside Docker to serve local LLM and embedding models used by the RAG research tool (e.g. via LiteLLM).

## Adding models with the `.env` file

Models are pulled automatically when the container starts. You configure which models to download using the **`OLLAMA_MODELS`** environment variable in `./ollama/.env`.

1. **Create or edit** `./ollama/.env` (you can copy from `./ollama/.env.example`).

2. **Set a comma-separated list** of model names (with optional tag, usually `:latest`):

   ```env
   OLLAMA_MODELS=llama3.2:latest,nomic-embed-text:latest,embeddinggemma:latest
   ```

3. **Restart the Ollama service** so it reads the new list and pulls any missing models:

   ```bash
   docker compose up -d ollama
   ```

Spaces around commas are allowed; they are trimmed before pulling. If `OLLAMA_MODELS` is empty or unset, no models are pulled at startup (Ollama still runs and you can pull models manually).

### Example `.env`

```env
# Comma-separated list of models to download on startup
OLLAMA_MODELS=llama3.2:latest,nomic-embed-text:latest,embeddinggemma:latest
```

## Adding models manually

You can pull models at any time without editing `.env` or restarting the container.

**From inside the running container** (recommended):

```bash
docker exec -it ollama ollama pull <model>
```

Examples:

```bash
docker exec -it ollama ollama pull llama3.2:latest
docker exec -it ollama ollama pull nomic-embed-text:latest
```

To list models already available in the container:

```bash
docker exec -it ollama ollama list
```

Models pulled this way are stored in the same `ollama_data` volume, so they persist across restarts. If you want them to be pulled automatically on future starts, add them to `OLLAMA_MODELS` in `./ollama/.env` as well.

## How Docker Compose uses this at startup

When you run `docker compose up`, the Ollama service is started with a custom **entrypoint** that:

1. **Starts Ollama in the background**
   The official `ollama/ollama` image is overridden to run `ollama serve` in the background instead of the default command.

2. **Waits for Ollama to be ready**
   The entrypoint sleeps a few seconds so the server is listening before pulling models.

3. **Reads `OLLAMA_MODELS`**
   The variable is loaded from `./ollama/.env` via Docker Compose’s `env_file: - ./ollama/.env`. You can also override it in `docker-compose.yml` with `environment: - OLLAMA_MODELS=...`; the compose file uses a default if the env var is not set.

4. **Pulls each model**
   The entrypoint script splits the comma-separated list and runs `ollama pull <model>` for each one. This happens only at container start, so newly added models in `.env` are pulled on the next `docker compose up` or restart.

5. **Marks the service as ready**
   After pulls finish (or if no models are configured), the script creates `/tmp/ollama_ready`. The **healthcheck** in `docker-compose.yml` requires this file and a working TCP connection to port 11434. Other services (e.g. `litellm-proxy`) use `depends_on: ollama: condition: service_healthy`, so they only start after Ollama is up and configured.

6. **Keeps Ollama running**
   The script then `wait`s on the Ollama process so the container stays up.

Model data is persisted in the `ollama_data` Docker volume (`/root/.ollama` in the container), so downloaded models survive container restarts and you only need to pull again when you add new entries to `OLLAMA_MODELS`.
