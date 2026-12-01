# Database Documentation

## Overview

This RAG research tool uses PostgreSQL with the **pgvector**, **VectorChord**, **VectorChord-bm25**, and **pg_tokenizer** extensions to store and search document embeddings. The database supports vector similarity search and BM25 full-text search for hybrid retrieval over legal documents.

## Architecture

### Database Stack

| Component        | Version | Purpose                                  |
| ---------------- | ------- | ---------------------------------------- |
| PostgreSQL       | 17.6    | Base relational engine (Debian Bookworm) |
| pgvector         | 0.8.1   | Vector storage and similarity search     |
| VectorChord      | 0.5.3   | Optimised HNSW / IVF index (RaBitQ)      |
| VectorChord-bm25 | 0.2.2   | BM25 vector type and index               |
| pg_tokenizer     | 0.1.1   | BERT tokeniser used for BM25 embedding   |

### Connection Details

| Parameter | Value        |
| --------- | ------------ |
| Host      | localhost    |
| Port      | **35432**    |
| Database  | rag_research |
| Username  | postgres     |
| Password  | postgres     |

> The host port is 35432 (mapped from container port 5432) to avoid conflicts with any local PostgreSQL installation.

---

## Database Schema

### `documents` (main table)

Created and managed by the ETL pipeline. **Dropped and recreated on every ETL run.**

```sql
CREATE TABLE documents (
    id                   SERIAL PRIMARY KEY,
    chunk_number         INTEGER NOT NULL,
    text                 TEXT NOT NULL,
    embedding            VECTOR(n),       -- n = model dimensions, inferred at runtime
    embedding_bm25       bm25vector,      -- BM25 representation (tokenised with BERT)
    document_name        TEXT NOT NULL,
    document_description TEXT,            -- nullable
    document_type        TEXT,            -- nullable; 'Ley', 'Sentencia', or 'Auto'
    document_file_name   TEXT NOT NULL,
    document_url         TEXT,            -- nullable
    effective_date       DATE,            -- nullable
    end_of_validity      DATE,            -- nullable
    document_status      TEXT             -- nullable
);
```

**Indexes created by the ETL after each run:**

```sql
-- BM25 full-text index
CREATE INDEX documents_embedding_bm25
ON documents USING bm25 (embedding_bm25 bm25_ops);

-- Approximate nearest-neighbour indexes (vector similarity)
CREATE INDEX documents_embedding_ivfflat_idx
ON documents USING ivfflat (embedding vector_cosine_ops);

CREATE INDEX documents_embedding_hnsw_idx
ON documents USING hnsw (embedding vector_cosine_ops);
```

After inserting all chunks the ETL tokenises the text into BM25 vectors:

```sql
UPDATE documents SET embedding_bm25 = tokenize(text, 'bert');
```

---

### `application_control` (runtime configuration)

Created once by `init-pgvector.sql` and **truncated + repopulated on every ETL run**. The backend reads this table to know which embedding model and table to use for search.

```sql
CREATE TABLE IF NOT EXISTS application_control (
    model_name       TEXT NOT NULL,
    model_dimensions INTEGER NOT NULL,
    chunk_size       INTEGER NOT NULL,
    chunk_overlap    INTEGER NOT NULL,
    chunk_strategy   TEXT NOT NULL,
    table_name       TEXT NOT NULL,
    created_at       TIMESTAMP WITH TIME ZONE DEFAULT NOW()
);
```

---

## Extensions

All extensions are installed via the custom Docker image (`db/Dockerfile`). The initialisation script (`init-pgvector.sql`) enables them:

```sql
CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS pg_tokenizer CASCADE;
CREATE EXTENSION IF NOT EXISTS vchord CASCADE;
CREATE EXTENSION IF NOT EXISTS vchord_bm25 CASCADE;
```

A BERT tokeniser is also registered at init time so the `tokenize()` function is available:

```sql
SELECT create_tokenizer('bert', $$
model = "bert_base_uncased"
$$);
```

---

## Vector Operations

### Supported Distance Functions

| Function               | Operator | Range   | Best value | Recommended use                  |
| ---------------------- | -------- | ------- | ---------- | -------------------------------- |
| Cosine distance        | `<=>`    | [0, 2]  | 0          | Text / semantic search (default) |
| Euclidean (L2)         | `<->`    | [0, ∞)  | 0          | General purpose                  |
| Negative inner product | `<#>`    | (−∞, ∞) | minimum    | When vector magnitude matters    |
| Manhattan (L1)         | `<+>`    | [0, ∞)  | 0          | Robust against outliers          |

**Recommendation:** use **Cosine** for legal document search — it is magnitude-invariant and performs well with text embeddings from common used model.

### Example Queries

```sql
-- Cosine similarity search (recommended)
SELECT id, chunk_number, text, document_name,
       embedding <=> '[...]'::vector AS distance
FROM documents
WHERE embedding <=> '[...]'::vector < 0.5
ORDER BY distance
LIMIT 10;

-- L2 distance search
SELECT id, chunk_number, text, document_name,
       embedding <-> '[...]'::vector AS distance
FROM documents
ORDER BY distance
LIMIT 10;

-- BM25 full-text search
SELECT id, chunk_number, text, document_name,
       embedding_bm25 <&> tokenize('responsabilidad civil', 'bert') AS score
FROM documents
ORDER BY score
LIMIT 10;
```

---

## Setup and Deployment

The database is deployed exclusively via Docker. There is no supported manual installation path.

### Start the database

```bash
docker-compose up -d postgres
```

### Verify extensions

```bash
docker exec -it rag-postgres psql -U postgres -d rag_research \
  -c "SELECT extname, extversion FROM pg_extension WHERE extname IN ('vector','vchord','vchord_bm25','pg_tokenizer');"
```

### Stop the database

```bash
# Stop without removing data
docker-compose down

# Stop and delete all data (irreversible)
docker-compose down -v
```

---

## Maintenance

### Backup and restore

```bash
# Backup
docker exec rag-postgres pg_dump -U postgres rag_research > backup.sql

# Restore
docker exec -i rag-postgres psql -U postgres rag_research < backup.sql
```

### Useful diagnostic queries

```sql
-- Check installed extensions and versions
SELECT extname, extversion FROM pg_extension;

-- Check table sizes
SELECT tablename,
       pg_size_pretty(pg_total_relation_size('public.' || tablename)) AS size
FROM pg_tables
WHERE schemaname = 'public';

-- Check index usage
SELECT indexrelname, idx_tup_read, idx_tup_fetch
FROM pg_stat_user_indexes
WHERE relname = 'documents';

-- Verify embeddings are stored
SELECT COUNT(*) AS total,
       COUNT(embedding) AS with_vector,
       COUNT(embedding_bm25) AS with_bm25
FROM documents;
```

---

## Security Considerations

- Change the default credentials (`postgres`/`postgres`) before any internet-facing deployment.
- Use SSL/TLS for remote connections.
- Consider connection pooling (e.g. PgBouncer) for production traffic.
- Restrict database access to application containers only; do not expose port 35432 publicly.

---

## References

- [pgvector](https://github.com/pgvector/pgvector)
- [VectorChord](https://github.com/tensorchord/VectorChord)
- [VectorChord-bm25](https://github.com/tensorchord/VectorChord-bm25)
- [pg_tokenizer](https://github.com/tensorchord/pg_tokenizer.rs)
- [PostgreSQL Documentation](https://www.postgresql.org/docs/)
