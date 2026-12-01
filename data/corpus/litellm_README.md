# LiteLLM Proxy – Embedding models

This project uses [LiteLLM](https://docs.litellm.ai/docs/) as a unified proxy for embedding APIs. Both the ETL pipeline and the backend call this proxy to generate embeddings, so all embedding models are configured in one place: `litellm_config.yaml`.

## Role in the project

- **ETL** (`etl/`): Calls `$LITELLM_BASE_URL/embeddings` to embed document chunks during PDF ingestion.
- **Backend** (`backend/`): Calls `$LITELLM_API_URL/embeddings` to embed search queries for similarity and hybrid search.

The proxy accepts OpenAI-compatible requests and routes them to the right provider based on the `model` parameter.

---

## Environment variables — `litellm/.env`

Copy from `.env.example` and fill in the required values:

```env
# Master key for proxy authentication (must start with 'sk-')
LITELLM_MASTER_KEY=sk-mi-clave-secreta

# Internal database used by LiteLLM for key management and spend logs
LITELLM_DATABASE_URL=postgresql://postgres:postgres@postgres:5432/litellm

# Admin UI credentials
UI_USERNAME=admin
UI_PASSWORD=admin

# Cloud provider API keys (only needed for the models you use)
OPENAI_API_KEY=sk-...
VOYAGE_API_KEY=pa-...

# AWS Bedrock (optional)
AWS_REGION_NAME=us-east-1
AWS_ACCESS_KEY_ID=...
AWS_SECRET_ACCESS_KEY=...
AWS_SESSION_TOKEN=...
```

---

## Models configured by default

Defined in `litellm_config.yaml`:

| `model_name`                  | Provider       | Dimensions | Requires              |
|-------------------------------|----------------|------------|-----------------------|
| `voyage-3-5`                  | Voyage AI      | variable   | `VOYAGE_API_KEY`      |
| `nomic-embed-text`            | Ollama (local) | 768        | Ollama running        |
| `embeddinggemma`              | Ollama (local) | 768        | Ollama running        |
| `openai-text-embedding-3-small` | OpenAI       | 1536       | `OPENAI_API_KEY`      |
| `openai-text-embedding-3-large` | OpenAI       | 3072       | `OPENAI_API_KEY`      |

The OpenAI models have rate limits configured in `litellm_config.yaml`: 3000 RPM / 1,000,000 TPM.

---

## Adding an embedding model

### 1. Edit `litellm_config.yaml`

Add a new entry under `model_list`:

```yaml
- model_name: <your-model-id>
  litellm_params:
    model: <provider/model>
    # For cloud APIs:
    api_key: os.environ/YOUR_API_KEY_VAR
    # For local Ollama:
    # api_base: http://ollama:11434
  model_info:
    mode: embedding
    # Optional rate limits:
    # custom_rpm_rate_limit: 3000
    # custom_tpm_rate_limit: 1000000
```

#### OpenAI

```yaml
- model_name: openai-text-embedding-3-small
  litellm_params:
    model: text-embedding-3-small
    api_key: os.environ/OPENAI_API_KEY
  model_info:
    mode: embedding
    custom_rpm_rate_limit: 3000
    custom_tpm_rate_limit: 1000000
```

#### Voyage AI

```yaml
- model_name: voyage-3-5
  litellm_params:
    model: voyage/voyage-3.5
    api_key: os.environ/VOYAGE_API_KEY
  model_info:
    mode: embedding
```

#### Ollama (local)

```yaml
- model_name: nomic-embed-text
  litellm_params:
    model: ollama/nomic-embed-text
    api_base: http://ollama:11434
  model_info:
    mode: embedding
```

Pull the model first: `docker exec ollama ollama pull nomic-embed-text`.

### 2. Add the API key to `litellm/.env`

If the model requires a cloud API key, add it to `litellm/.env` (e.g. `OPENAI_API_KEY=sk-...`).

### 3. Restart the proxy

```bash
docker compose restart litellm-proxy
```

---

## Verifying models

```bash
# List registered models
curl http://localhost:4000/models \
  -H "x-litellm-api-key: sk-mi-clave-secreta"

# Test an embedding manually
curl -X POST http://localhost:4000/embeddings \
  -H "x-litellm-api-key: sk-mi-clave-secreta" \
  -H "Content-Type: application/json" \
  -d '{"model": "nomic-embed-text", "input": "texto de prueba"}'
```

---

## Summary

| Step | File | Action |
|------|------|--------|
| 1 | `litellm/litellm_config.yaml` | Add entry under `model_list` |
| 2 | `litellm/.env` | Add required API key |
| 3 | — | `docker compose restart litellm-proxy` |
