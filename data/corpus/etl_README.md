# ETL Pipeline for R-Justicia (RAG Research Tool)

This ETL (Extract, Transform, Load) pipeline processes legal documents: it reads a CSV manifest of PDFs, extracts and chunks text, generates embeddings via a configurable LLM API, and stores records (with vector and BM25 indexes) in PostgreSQL.

## Features

- **CSV-driven batch processing**: Processes multiple PDFs listed in a single CSV file with metadata (name, description, type, URL, dates, status).
- **PDF validation**: Ensures each input file exists, has a PDF extension, correct MIME type, and is readable with pypdf.
- **Flexible chunking**: Two strategies—`page_by_page` or `fixed_chunk_size` (with configurable size and overlap).
- **Configurable embeddings**: Embedding model is chosen at runtime; dimensions are inferred from the API. Models are listed in `config/llm_configs.json`.
- **Batch embedding**: Chunks are sent to the embedding API in configurable batches (`EMBEDDING_BATCH_SIZE`), reducing HTTP round-trips and improving throughput.
- **LiteLLM-compatible API**: Uses a single endpoint (e.g. `LITELLM_ENDPOINT`) and API key for embeddings.
- **PostgreSQL + pgvector + BM25**: Stores chunks in a `documents` table with vector embeddings and a BM25 index (vchord_bm25) for hybrid search. Tracks run configuration in `application_control`.
- **Structured metadata**: Persists document name, description, type, file name, URL, effective/end dates, and status with each chunk.
- **Progress and error handling**: Colored console output, progress bar per document, transaction commit/rollback on success/failure.

## Project layout

```
etl/
├── main.py                 # Entry point: CLI, model + DB setup, CSV loop, chunking, embed, insert
├── Pipfile / Pipfile.lock   # Python 3.13, pypdf, psycopg, requests, python-dotenv, langchain-community
├── .env.example             # LITELLM_ENDPOINT, LITELLM_API_KEY
├── loader/
│   ├── database_loader.py   # DB connection, documents table, application_control, BM25/ivfflat/hnsw
│   └── query_templates.py   # SQL templates for create/insert/delete/clean and indexes
└── utils/
    ├── csv_manager.py       # CSV parsing, CsvRow dataclass (document metadata + file_path)
    ├── dependencies.py      # Helpers for table names / string formatting
    ├── loading_bar.py       # Terminal progress bar
    ├── model_manager.py     # Load llm_configs.json, call embedding API, infer dimensions
    ├── pdf_utils.py         # PdfController: validate PDF, chunk (page_by_page / fixed_chunk_size)
    ├── text_colors.py       # Colored console output
    └── time_utils.py        # Timer decorator
```

## Prerequisites

1. **Python 3.13** and **pipenv**
   ```bash
   cd etl && pipenv install
   ```

2. **Environment variables** (copy from `.env.example` and set values):
   - `LITELLM_BASE_URL`: Base URL of the LiteLLM proxy (e.g. `http://localhost:4000`).
   - `LITELLM_API_KEY`: API key sent as `x-litellm-api-key` header.
   - `EMBEDDING_BATCH_SIZE` *(optional)*: Number of chunks sent per embedding API call. Defaults to `32`. Reduce to `8`–`16` when using APIs with strict RPM limits.

3. **PostgreSQL** with:
   - Extensions: `vector`, `pg_tokenizer`, `vchord`, `vchord_bm25` (see project `db/` init scripts).
   - Database: `rag_research`, user `postgres`, password `postgres`, host `localhost`, port `35432`.
   - Table `application_control` must exist (created by `db/init-pgvector.sql`).

4. **Embedding API**: Any LiteLLM-compatible embeddings endpoint that accepts:
   - `POST` with JSON body `{"model": "<model_id>", "input": ["<text1>", "<text2>", ...]}`.
   - Response shape: `data[i].embedding` as list of floats (one entry per input). Dimension is inferred from the first call.

## Usage

### Basic run

```bash
pipenv run python main.py --csv-path leyes.csv --model-name nomic-embed-text
```

### All options

```bash
pipenv run python main.py \
  --csv-path <path/to/manifest.csv> \
  --model-name <model_id> \
  --chunk-strategy page_by_page \
  --chunk-size 150 \
  --chunk-overlap 0
```

- **`--csv-path`** (required): Path to the CSV file (relative to the `etl` directory or absolute). Each row describes one document and its PDF path.
- **`--model-name`** (required): The `model_name` as configured in LiteLLM (e.g. `nomic-embed-text`, `embeddinggemma`, `openai-text-embedding-3-small`, `voyage-3-5`).
- **`--chunk-strategy`**: `page_by_page` | `fixed_chunk_size` (default: `page_by_page`).
- **`--chunk-size`**: Character chunk size for `fixed_chunk_size` (default: 150).
- **`--chunk-overlap`**: Overlap in characters for `fixed_chunk_size` (default: 0).

### CSV format

The CSV must have a header row and the following columns (order matters if using positional parsing; names must match):

| Column                | Required | Description                                                        |
|-----------------------|----------|--------------------------------------------------------------------|
| `document_name`       | Yes      | Display name of the document                                       |
| `document_description`| No       | Short description (leave empty for null)                           |
| `document_type`       | No       | `Ley`, `Sentencia`, or `Auto` (leave empty for null)               |
| `document_url`        | No       | URL (e.g. BOE or source link, leave empty for null)                |
| `file_path`           | Yes      | Path to the PDF file (relative to project/etl)                     |
| `effective_date`      | No       | Date in `DD-MM-YYYY` (leave empty for null)                        |
| `end_of_validity`     | No       | Date in `DD-MM-YYYY` (leave empty for null)                        |
| `status`              | No       | `Vigente` or `No Vigente` (leave empty for null)                   |

Empty values are stored as `NULL` in the database. Only `document_name` and `file_path` are required.

Example:

```csv
document_name,document_description,document_type,document_url,file_path,effective_date,end_of_validity,status
BOE con Ley,Descripción de ejemplo,Ley,https://example.com/,../data/ley.pdf,02-10-2025,02-10-2025,Vigente
STS 1234/2023,Sentencia sobre responsabilidad civil,Sentencia,https://example.com/,../data/sts.pdf,15-03-2023,,Vigente
Auto del TC 123/2024,,,,,,,
```

The script resolves `file_path` relative to the ETL directory; files are validated before processing.

## Database behavior

- **Table**: The pipeline uses a single table named `documents`. Before each run it **drops and recreates** this table and **truncates** `application_control`, then inserts one row into `application_control` with the current model, dimensions, chunk settings, and table name.
- **Indexes**: Creates a BM25 index on `embedding_bm25`. After all inserts, it runs `UPDATE documents SET embedding_bm25 = tokenize(text, 'bert')` and updates the BM25 index so hybrid search is ready for the backend.

### Documents table schema

```sql
CREATE TABLE documents (
    id SERIAL PRIMARY KEY,
    chunk_number INTEGER NOT NULL,
    text TEXT NOT NULL,
    embedding VECTOR($vector_length),   -- length = model dimension
    embedding_bm25 bm25vector,
    document_name TEXT NOT NULL,
    document_description TEXT,          -- nullable
    document_type TEXT,                 -- nullable; 'Ley', 'Sentencia', or 'Auto'
    document_file_name TEXT NOT NULL,
    document_url TEXT,                  -- nullable
    effective_date DATE,                -- nullable
    end_of_validity DATE,               -- nullable
    document_status TEXT                -- nullable
);
```

### Application control table (must exist)

Defined in `db/init-pgvector.sql`:

```sql
CREATE TABLE IF NOT EXISTS application_control (
    model_name TEXT NOT NULL,
    model_dimensions INTEGER NOT NULL,
    chunk_size INTEGER NOT NULL,
    chunk_overlap INTEGER NOT NULL,
    chunk_strategy TEXT NOT NULL,
    table_name TEXT NOT NULL,
    created_at TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);
```

The backend uses this table to know which `table_name` and `model_name` to use for search.

## Chunk strategies

| Strategy           | Behavior                                                                 |
|--------------------|--------------------------------------------------------------------------|
| `page_by_page`     | One chunk per PDF page.                                                 |
| `fixed_chunk_size` | Full text extracted then split with `CharacterTextSplitter` (separator `\n`, `chunk_size`, `chunk_overlap`). |

Empty chunks (after stripping whitespace) are skipped and not inserted.

## Batch embedding

Chunks are grouped into batches before calling the embedding API, sending multiple texts in a single HTTP request. This reduces network overhead and speeds up ingestion significantly for large documents.

The batch size is controlled by `EMBEDDING_BATCH_SIZE` in `etl/.env` (default: `32`).

| Scenario | Recommended value |
|---|---|
| Local model (Ollama) | `32` or higher |
| Cloud API with strict RPM | `8`–`16` |
| Cloud API with high RPM / TPM | `32`–`64` |

The rate limiter accounts for the total token count of the entire batch before each API call.

## Output and errors

- **Console**: Banner, configuration summary (model, chunk strategy/size/overlap, CSV path), then per-document progress (file path, chunk count, progress bar). Final steps: “Updating BM25 index” and “BM25 index updated successfully”.
- **On success**: Transaction is committed; `documents` and `application_control` are left ready for the backend.
- **On exception**: Transaction is rolled back, connection closed, and the exception is re-raised.

## Error handling

- **CSV**: Missing file, wrong columns, or invalid row data (e.g. date format, unsupported document type or status value) surface as `FileNotFoundError`, `IsADirectoryError`, or parsing errors. Empty fields are accepted and stored as `NULL`.
- **PDF**: Missing file, non-PDF extension, wrong MIME type, or unreadable PDF raise `ValueError` or `FileNotFoundError` from `PdfController`.
- **API**: Embedding request failures (timeout, non-2xx, missing `data[0].embedding`) propagate as request/JSON errors.
- **Database**: Connection or SQL errors cause rollback and re-raise.

## Example output

```
================================================================================

Setting up model manager...
✓ Model manager setup successfully
Setting up database connection...
✓ Database connection established
Reading CSV file...
✓ CSV file read successfully
Processing file: /path/to/etl/../data/ley.pdf
✓ Extracted text from 5 chunks
Processing chunks |████████████████████| 100% Document 1 of 1 ...
✓ Successfully processed and stored 5 chunks from ...
Updating BM25 index...
✓ BM25 index updated successfully
```

## Adding or changing embedding models

Add or update the model in the LiteLLM configuration (`litellm/config.yaml`). The `model_name` field in that config is what you pass to `--model-name`. Dimensions are inferred at runtime from the first API response — no local configuration is required.
