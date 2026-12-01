# RAG Research Tool API

A FastAPI-based backend API for the RAG Research Tool application.

## Features

- FastAPI framework with Python 3.13
- Automatic API documentation with Swagger UI
- CORS support
- Environment-based configuration
- Code formatting and linting tools
- Pre-commit hooks
- Type hints and mypy support

## Setup

### Prerequisites

- Python 3.13
- pipenv

### Installation

1. Install dependencies:

```bash
pipenv install
```

2. Install development dependencies:

```bash
pipenv install --dev
```

3. Copy environment file:

```bash
cp .env.example .env
```

4. Update `.env` with your configuration.

### Environment variables

| Variable                 | Default                 | Description                                                      |
| ------------------------ | ----------------------- | ---------------------------------------------------------------- |
| `DATABASE_HOST`          | `localhost`             | PostgreSQL host                                                  |
| `DATABASE_PORT`          | `35432`                 | PostgreSQL port                                                  |
| `DATABASE_USER`          | `postgres`              | PostgreSQL user                                                  |
| `DATABASE_PASSWORD`      | `postgres`              | PostgreSQL password                                              |
| `DATABASE_NAME`          | `rag_research`          | PostgreSQL database name                                         |
| `LITELLM_API_URL`        | `http://localhost:4000` | LiteLLM proxy base URL (used to generate embeddings for queries) |
| `LITELLM_API_KEY`        | `sk-1234567890`         | LiteLLM API key                                                  |
| `WRRF_CONSTANT`          | `60`                    | Reciprocal rank fusion constant (k)                              |
| `WRRF_TEXT_WEIGHT`       | `0.5`                   | Weight for BM25 scores in hybrid search                          |
| `WRRF_SIMILARITY_WEIGHT` | `0.5`                   | Weight for vector similarity scores in hybrid search             |
| `ENVIRONMENT`            | `development`           | Runtime environment                                              |
| `DEBUG`                  | `true`                  | Enable debug mode                                                |

### Running the Application

1. Start the development server:

```bash
pipenv run uvicorn main:app --reload --host 0.0.0.0 --port 8000
```

2. Access the API documentation at:
   - Swagger UI: http://localhost:8000/docs
   - ReDoc: http://localhost:8000/redoc

### Code Quality

#### Formatting

```bash
# Format code with black
pipenv run black .

# Sort imports with isort
pipenv run isort .
```

#### Linting

```bash
# Run flake8
pipenv run flake8

# Run mypy type checking
pipenv run mypy .
```

#### Auto-formatting

```bash
# Run autopep8
pipenv run autopep8 --in-place --recursive .
```

### Testing

```bash
# Run tests
pipenv run pytest

# Run tests with coverage
pipenv run pytest --cov=app
```

## API Endpoints

- `GET /` - Root endpoint (redirects to `/docs`)
- `GET /health` - Health check
- `GET /api/v1/search/data_information` - ETL run metadata (model, dimensions, chunk config, table name)
- `GET /api/v1/search/distance-functions` - Available distance functions
- `POST /api/v1/search/search` - Search documents

### GET /api/v1/search/data_information

Returns the configuration used in the last ETL run, read from `application_control`.

| Field              | Type     |
| ------------------ | -------- |
| `model_name`       | string   |
| `model_dimensions` | int      |
| `chunk_size`       | int      |
| `chunk_overlap`    | int      |
| `chunk_strategy`   | string   |
| `table_name`       | string   |
| `created_at`       | datetime |

### POST /api/v1/search/search

**Request body:**

| Field               | Type   | Required | Values                                | Default |
| ------------------- | ------ | -------- | ------------------------------------- | ------- |
| `query`             | string | Yes      | —                                     | —       |
| `search_type`       | enum   | No       | `TEXT`, `SIMILARITY`, `BOTH`          | `BOTH`  |
| `distance_function` | enum   | Cond.    | `COSINE`, `L2`, `INNER_PRODUCT`, `L1` | —       |
| `threshold`         | float  | No       | Depends on distance function          | —       |
| `score`             | float  | No       | —                                     | —       |
| `document_type`     | enum   | No       | `LEY`, `SENTENCIA`, `AUTO`, `ALL`     | `ALL`   |

**Response fields** — nullable fields may be `null` if not present in the source document:

| Field                  | Type     | Nullable |
| ---------------------- | -------- | -------- |
| `id`                   | int      | No       |
| `chunk_number`         | int      | No       |
| `text`                 | string   | No       |
| `document_name`        | string   | No       |
| `document_file_name`   | string   | No       |
| `document_description` | string   | Yes      |
| `document_type`        | string   | Yes      |
| `document_url`         | string   | Yes      |
| `effective_date`       | datetime | Yes      |
| `end_of_validity`      | datetime | Yes      |
| `document_status`      | string   | Yes      |
| `distance_function`    | string   | Yes      |
| `distance`             | float    | Yes      |
| `bm25_score`           | float    | Yes      |
| `wrrf_score`           | float    | Yes      |

## Project Structure

```
backend/
├── app/
│   ├── api/
│   │   └── v1/
│   │       ├── api.py
│   │       ├── models/
│   │       │   ├── search.py          # SearchQuery, ResearchResult, DocumentType (LEY, SENTENCIA, AUTO, ALL)
│   │       │   └── distance_functions.py
│   │       ├── routers/
│   │       │   └── search.py          # /search, /data_information, /distance-functions
│   │       ├── services/
│   │       │   ├── search_engine.py
│   │       │   └── distance_functions.py
│   │       └── query_templates/
│   │           └── search.py
│   └── core/
│       ├── config.py
│       ├── exceptions.py
│       ├── logging.py
│       └── rate_limiter.py
├── main.py
├── Pipfile
├── env.example
└── README.md
```
