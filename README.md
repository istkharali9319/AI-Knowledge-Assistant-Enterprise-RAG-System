# AI Knowledge Assistant — Enterprise RAG System

A production-grade Retrieval-Augmented Generation (RAG) system with LangGraph agentic workflows, streaming responses, multi-user support, and a React 19 frontend.

## Screenshots

| Login | Dashboard |
|---|---|
| ![Login](docs/screenshots/login.png) | ![Dashboard](docs/screenshots/dashboard.png) |

## Architecture

```mermaid
graph TD
    A[React 19 Frontend] -->|REST + SSE| B[FastAPI Backend]
    B --> C[LangGraph Agent]
    C --> D[Classify Node]
    D -->|needs retrieval| E[Retriever Node]
    D -->|conversation| F[Generator Node]
    E --> G[Postgres + pgvector]
    E --> F
    F --> H[Critic Node]
    H -->|needs more context| E
    H -->|done| I[Final Answer]
    B --> J[PostgreSQL]
    B --> K[Redis Cache]
    B --> L[AWS S3]
    B -->|stage upload + enqueue| M[Redis Queue]
    M --> N[Celery Worker]
    N -->|parse, chunk, embed| G
```

## Tech Stack

| Layer | Technology |
|---|---|
| Frontend | React 19, Bootstrap 5, React Query, React Router |
| Backend | FastAPI, Python 3.12, SQLAlchemy async, Alembic |
| AI | LangChain, LangGraph, OpenAI GPT-4o |
| Vector DB | PostgreSQL + pgvector (HNSW cosine index, per-user namespacing) |
| Embeddings | OpenAI text-embedding-3-small / BAAI/bge-small-en-v1.5 |
| Reranking | Cohere rerank-english-v3.0 / BGE Cross-encoder |
| Multimodal RAG | PyMuPDF (image + table extraction from PDFs), GPT-4o-mini vision captioning |
| Database | PostgreSQL 16 |
| Cache | Redis 7 |
| Background Jobs | Celery 5 (Redis broker/result backend) |
| Storage | AWS S3 |
| Observability | LangSmith, structlog |
| CI/CD | GitHub Actions |

## Quick Start

### 1. Prerequisites

- Python 3.12
- Node.js 20+
- Docker + Docker Compose
- PostgreSQL (or use Docker)
- Redis (or use Docker)

### 2. Clone & Configure

```bash
git clone <repo-url>
cd rag
cp .env.example .env
# Edit .env with your API keys
```

### 3. Start Infrastructure (Docker)

```bash
docker compose up postgres redis -d
```

### 4. Backend Setup

```bash
cd backend
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# Run migrations
alembic upgrade head

# Start server
uvicorn main:app --reload --port 8000
```

In a separate terminal, start the Celery worker (document uploads are processed
in the background — the upload endpoint returns immediately with `status:
"pending"` and the client polls `/api/v1/documents/{id}/status`):

```bash
cd backend
source .venv/bin/activate
celery -A core.celery_app.celery_app worker --loglevel=info
```

### 5. Frontend Setup

```bash
cd frontend
npm install
npm run dev
```

App available at http://localhost:5173

## Environment Variables

| Variable | Required | Description |
|---|---|---|
| `SECRET_KEY` | ✅ | 64-char random string for app |
| `JWT_SECRET_KEY` | ✅ | 64-char random string for JWT |
| `OPENAI_API_KEY` | ✅ | OpenAI API key |
| `DATABASE_URL` | ✅ | PostgreSQL async connection URL (must have the `vector` extension available — use `pgvector/pgvector:pg16`) |
| `REDIS_URL` | ✅ | Redis connection URL |
| `COHERE_API_KEY` | ⚠️ | Required if `RERANKER_PROVIDER=cohere` |
| `AWS_ACCESS_KEY_ID` | ⚠️ | Required if using S3 file storage |
| `LANGCHAIN_API_KEY` | ⚠️ | Required if `LANGCHAIN_TRACING_V2=true` |
| `OPENAI_VISION_MODEL` | ⚠️ | Vision-capable model for image captioning; only used if `MULTIMODAL_EXTRACTION_ENABLED=true` |

## Multimodal RAG (images & tables in PDFs)

Uploaded PDFs are parsed twice during background ingestion:

1. The regular text pipeline (pypdf → chunk → embed) as before.
2. A multimodal pass (PyMuPDF) that pulls out embedded images and detected
   tables per page. Images are captioned by `OPENAI_VISION_MODEL`; tables
   are serialized to markdown. Both become their own embeddable chunks,
   tagged `chunk_metadata: {"type": "image" | "table", "page": N}` so
   they're distinguishable from regular text chunks (`"type": "text"`) at
   retrieval time.

Disable with `MULTIMODAL_EXTRACTION_ENABLED=false` — useful if you don't
want the extra vision API calls/cost, or your PDFs are text-only. Extraction
failures (a corrupt embedded image, a PDF with no detectable tables) are
non-fatal: they're logged and skipped rather than failing the whole upload.

## Metadata filtering

Retrieval can be narrowed with an optional `filters` object on `POST /api/v1/chat`:

```json
{
  "message": "What does the revenue chart show?",
  "filters": {
    "content_types": ["image", "table"],
    "file_types": ["pdf"],
    "date_from": "2026-01-01T00:00:00Z",
    "date_to": "2026-06-01T00:00:00Z"
  }
}
```

| Field | Type | Matches against |
|---|---|---|
| `content_types` | `"text"` \| `"image"` \| `"table"` (list) | `chunk_metadata.type`, set at ingestion |
| `file_types` | list of strings, e.g. `["pdf", "docx"]` | `chunk_metadata.file_type` |
| `date_from` / `date_to` | ISO 8601 datetime | the chunk's `created_at` |

Filters combine with `document_ids` (AND semantics) and are applied before
reranking. They're also part of the response-cache key, so a filtered and an
unfiltered question never share a cached answer. See
[`ChatFilters.to_metadata_filter()`](backend/schemas/chat.py) and
[`_apply_filter`](backend/utils/vector_store.py) for the translation into the
underlying pgvector query.

## API Reference

| Method | Endpoint | Auth | Description |
|---|---|---|---|
| POST | `/api/v1/auth/register` | Public | Register new user |
| POST | `/api/v1/auth/login` | Public | Login, get tokens |
| POST | `/api/v1/auth/refresh` | Public | Refresh access token |
| POST | `/api/v1/auth/logout` | Bearer | Revoke session |
| GET | `/api/v1/auth/me` | Bearer | Current user profile |
| POST | `/api/v1/documents/upload` | Bearer | Upload file (PDF/DOCX/TXT/MD/HTML) |
| POST | `/api/v1/documents/ingest-url` | Bearer | Ingest URL or YouTube |
| GET | `/api/v1/documents` | Bearer | List user's documents |
| DELETE | `/api/v1/documents/{id}` | Bearer | Delete document + embeddings |
| POST | `/api/v1/chat` | Bearer | Chat (stream or JSON), optional `filters` (see below) |
| GET | `/api/v1/chat/history` | Bearer | List chats |
| GET | `/api/v1/chat/{id}` | Bearer | Get chat with messages |
| POST | `/api/v1/feedback` | Bearer | Rate an AI response |
| GET | `/api/v1/analytics` | Admin | Dashboard stats |
| GET | `/api/v1/admin/users` | Admin | Manage users |
| GET | `/health` | Public | Liveness probe |
| GET | `/readiness` | Public | Readiness probe |

## LangGraph Agent Flow

```
User Question
     ↓
 Classify Node  ──── GENERAL_CONVERSATION ──→ Generator
     │
 RETRIEVAL_NEEDED / FOLLOW_UP
     ↓
 Retrieve Node (MultiQuery → Reranker)
     ↓
 Generator Node (GPT-4o + context + history)
     ↓
  Critic Node
     ↓
needs_more_context? ── yes (max 2 retries) ──→ Retrieve Node
     │ no
  Final Answer
```

## Running Tests

```bash
cd backend
pip install aiosqlite  # for in-memory test DB
pytest tests/ -v --cov=.
```

## Production Deployment

```bash
# Build and start all services
docker compose -f docker-compose.yml up --build -d

# Run migrations in container
docker exec rag_backend alembic upgrade head
```

## Project Structure

```
rag/
├── backend/
│   ├── api/v1/routers/     # FastAPI route handlers
│   ├── agents/             # LangGraph nodes + graph
│   ├── core/               # Config, DB, Redis, logging, security
│   ├── memory/             # Conversation + long-term memory
│   ├── middleware/         # Rate limiter, request logger
│   ├── models/             # SQLAlchemy ORM models
│   ├── rag/                # Embeddings, chunking, retrievers, rerankers
│   ├── repositories/       # Data access layer
│   ├── schemas/            # Pydantic request/response models
│   ├── security/           # Prompt injection, PII, sanitizer
│   ├── services/           # Business logic layer
│   ├── tasks/              # Celery background jobs (document ingestion)
│   ├── tests/              # Unit + API tests
│   ├── alembic/            # Database migrations
│   └── main.py             # Application factory
├── frontend/
│   └── src/
│       ├── components/     # Reusable UI components
│       ├── context/        # Auth context
│       ├── pages/          # Page-level components
│       └── api/            # Axios instance + interceptors
├── docker/                 # Dockerfiles
├── .github/workflows/      # CI/CD
└── docker-compose.yml
```
