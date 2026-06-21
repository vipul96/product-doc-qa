# Product Doc QA

Dockerized Python app that ingests product-specific PDF brochures, indexes them in **ChromaDB** (vector database), and answers customer questions using **local vector search**. Optionally uses **Ollama** for natural-language answers — no OpenAI required.

## How it works

1. PDF text is extracted and split into chunks
2. Chunks are embedded with **sentence-transformers** (`all-MiniLM-L6-v2`)
3. Embeddings are stored in **ChromaDB**
4. Customer questions are embedded and matched against stored vectors
5. Answers are returned as:
   - **Vector-only** (default) — filtered excerpts from the PDF
   - **Ollama** (optional) — ChromaDB retrieval + local LLM synthesis

## Quick start (Docker)

```bash
cd ~/Projects/product-doc-qa
cp .env.example .env
docker compose up --build
```

**Web UI:** http://localhost:8000  
**API docs:** http://localhost:8000/docs

### Using the UI

1. Open http://localhost:8000
2. **Admin tab** — enter a product ID, paste a PDF URL or upload a file, then index it
3. **Customer tab** — select the product and ask questions (e.g. "What is the sum insured?")

## Example: Super Star brochure

**1. Ingest PDF from URL**

```bash
curl -X POST http://localhost:8000/products/superstar/ingest-url \
  -H "Content-Type: application/json" \
  -d '{
    "url": "https://d28c6jni2fmamz.cloudfront.net/Brochure_Super_Star_Web_026575d7c4.pdf",
    "doc_type": "brochure"
  }'
```

**2. Ask a question**

```bash
curl -X POST http://localhost:8000/products/superstar/query \
  -H "Content-Type: application/json" \
  -d '{"question": "What is the sum insured?"}'
```

**3. Upload a local PDF instead**

```bash
curl -X POST http://localhost:8000/products/superstar/upload \
  -F "file=@/path/to/brochure.pdf"
```

## API endpoints

| Method | Path | Description |
|--------|------|-------------|
| GET | `/health` | Health check |
| GET | `/products` | List indexed products |
| POST | `/products/{id}/ingest-url` | Download PDF from URL and index |
| POST | `/products/{id}/upload` | Upload PDF file and index |
| POST | `/products/{id}/query` | Vector search + answer (Ollama if enabled) |

## Optional: Ollama

Set `USE_OLLAMA=true` in `.env` for cleaner natural-language answers. If Ollama is off or unreachable, the app **falls back to vector-only** answers automatically.

### Option A — Ollama on your Mac (app in Docker)

```bash
# Install and run Ollama on Mac, then pull a model:
ollama pull llama3.2
```

`.env`:

```env
USE_OLLAMA=true
OLLAMA_BASE_URL=http://host.docker.internal:11434
OLLAMA_MODEL=llama3.2
```

```bash
docker compose up --build
```

### Option B — Ollama in Docker

`.env`:

```env
USE_OLLAMA=true
OLLAMA_BASE_URL=http://ollama:11434
OLLAMA_MODEL=llama3.2
```

```bash
docker compose --profile ollama up --build
docker compose exec ollama ollama pull llama3.2
```

Check status: `GET /health` returns `use_ollama` and `ollama.available`.

## Configuration

| Variable | Default | Description |
|----------|---------|-------------|
| `EMBEDDING_MODEL` | `all-MiniLM-L6-v2` | Local embedding model for ChromaDB |
| `CHUNK_SIZE` | `800` | Characters per text chunk |
| `CHUNK_OVERLAP` | `100` | Overlap between chunks |
| `TOP_K` | `5` | Vector matches retrieved per query |
| `USE_OLLAMA` | `false` | Enable Ollama for answer generation |
| `OLLAMA_BASE_URL` | `http://host.docker.internal:11434` | Ollama API URL |
| `OLLAMA_MODEL` | `llama3.2` | Model name in Ollama |
| `OLLAMA_TIMEOUT` | `120` | Seconds to wait for Ollama response |

Data persists in `./data/` (uploads + ChromaDB vector store).

## Performance tips

| Setting | Faster value | Effect |
|---------|----------------|--------|
| `USE_OLLAMA=false` | — | Fastest (~1–2s), vector-only answers |
| `OLLAMA_MODEL=llama3.2:1b` | smaller model | ~2–3× faster Ollama inference |
| `OLLAMA_CONTEXT_CHUNKS=3` | default now | Less text sent to LLM |
| `OLLAMA_NUM_PREDICT=200` | default now | Shorter answers, faster generation |
| `OLLAMA_TOP_K=6` | default now | Single vector search (was 3 searches) |

Models and embeddings are **preloaded on startup** so the first query is faster.

## Local dev (without Docker)

```bash
./run.sh
```
