# LLM-Wiki vs. native Open WebUI RAG on local open-weight models

Code and materials to run the experiments of the article *"Evaluación Empírica sobre Documentación Técnica de RJusticia"* (local models with Open WebUI + Ollama).

[Versión en español: README.es.md](README.es.md)

## Overview

Two set-ups answer the same 100 questions about the RJusticia technical documentation (11 files in `data/corpus/`). All inference runs locally through Open WebUI + Ollama.

- **Condition A, native RAG:** the corpus is loaded as an Open WebUI knowledge collection attached to a custom model per base model; Open WebUI handles chunking, embeddings and retrieval. Script: `src/run_rag_openwebui.py`.
- **Condition B, LLM-Wiki:** an LLM agent builds a Markdown wiki from the corpus (ingestion) and then answers each question by navigating the wiki with file tools (query). Script: `src/llm_wiki_agent.py`.

Answers were then scored by an LLM judge (Claude Sonnet 4.6) as described in the article.

## Contents

```
src/openwebui_client.py     Open WebUI REST client (authentication, TLS)
src/llm_wiki_agent.py       LLM-Wiki agent (ingestion and query modes)
src/run_rag_openwebui.py    Condition A: queries the Open WebUI RAG models
config/models.json          Models evaluated (Ollama tags and Open WebUI custom-model ids)
prompts/                    All prompts used to generate answers (incl. the Open WebUI RAG template)
data/corpus/                The 11 corpus files (documentation of the RJusticia rag-research-tool repository)
data/questions/             The 100 evaluation questions (with and without reference answers)
```

## Requirements

- Python ≥ 3.10 and `pip install -r requirements.txt`.
- Open WebUI connected to Ollama with the models `qwen2.5:14b`, `qwen2.5:7b`, `llama3.1:8b` and `mistral:7b`. The article used Q4_K_M quantization; `ollama show <model>` shows the quantization of the installed tag.
- An Open WebUI account or API key with access to those models.

Tested environment: NVIDIA DGX Spark (GB10, 128 GB unified memory), Ubuntu 24.04, Ollama 0.18.3, Open WebUI (`ghcr.io/open-webui/open-webui:ollama` image, June 2026) behind a Caddy reverse proxy with TLS. Any machine able to run a 14B model in Q4_K_M should work.

## Configuration

```bash
cp .env.example .env          # fill in, never commit
set -a; source .env; set +a
```

`OPENWEBUI_BASE_URL` is the API base including `/api` (e.g. `https://openwebui.example.org/api`). Authentication uses `OPENWEBUI_API_KEY`, or `OPENWEBUI_EMAIL` + `OPENWEBUI_PASSWORD`. Set `OPENWEBUI_CA_BUNDLE` if the server uses a private certificate authority.

### Open WebUI set-up for Condition A

1. In Admin Panel → Settings → Documents apply these settings:

   | Setting | Value |
   |---|---|
   | Embedding model | `sentence-transformers/all-MiniLM-L6-v2` |
   | Embedding batch size | 1 |
   | Chunk size / chunk overlap | 1000 / 100 |
   | Minimum chunk size | 0 |
   | Top K | 3 |
   | Hybrid search | Off |
   | Full context mode | Off |
   | Reranking batch size | 32 |
   | RAG template | `prompts/openwebui_rag_template.txt` |

2. Create a knowledge collection named `Documentación R-Justicia` and upload the 11 files of `data/corpus/`.
3. For each base model create a custom model (`qwen2514b-rjusticia`, `qwen257b-rjusticia`, `llama318b-rjusticia`, `mistral7b-rjusticia`) with the system prompt in `prompts/openwebui_model_system_prompt.txt` and the collection attached. No other model parameters are set.

## Running

**Condition A, native RAG**

```bash
python src/run_rag_openwebui.py --out results/rag/resultados_RAG.csv
```

**Condition B, LLM-Wiki** (per model: ingestion, then query). Example for Qwen 2.5 14B:

```bash
python src/llm_wiki_agent.py --mode ingestion --model qwen2.5:14b \
    --wiki wiki_qwen2_5_14b --corpus data/corpus

python src/llm_wiki_agent.py --mode query --model qwen2.5:14b \
    --wiki wiki_qwen2_5_14b \
    --batch data/questions/preguntas_evaluacion.txt \
    --log results/wiki/wiki_qwen2_5_14b.jsonl
```

Repeat with `qwen2.5:7b` and `llama3.1:8b`, and with `mistral:7b` adding `--no-tools` (text-tool mode, see below).

Each question is sent as an independent request without conversation history. The JSONL log is appended to, so use a new file for each run. Only the question ID and text are sent to the models; reference answers are never sent.

## Outputs

- RAG: `MODELO;ID;RESPUESTA;FUENTE;CONFIANZA;RAW` (one row per model and question).
- LLM-Wiki: one JSON line per question with the parsed answer (`respuesta`, `confianza`, `fuente`), the raw answer, number of turns, duration and the trace of tool calls.

## LLM-Wiki agent

- Tools on the wiki directory: `list_files`, `read_file`, `write_file`, `append_to_file`, `search_in_file`. File operations are restricted to the wiki directory.
- Parameters: temperature 0.1, 2048 output tokens per call, at most 20 turns.
- Native mode uses standard function calling. Text-tool mode (`--no-tools`) lets the model call tools by writing `TOOL_CALL: <name>` and `ARGS: {json}`.
- The exact prompts are in `prompts/` (ingestion and query, native and text-tool mode).

## Security

Credentials are read from environment variables only. Keep TLS certificate verification enabled, use a least-privilege account, and run the agent on trusted corpora, since it acts on files following model output. The corpus contains example default credentials of the documented software; they are not credentials of any real deployment.
