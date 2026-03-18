# Obsidian RAG – Retrieval-Augmented Generation for Obsidian Vault

A **local-first, privacy-preserving** RAG (Retrieval-Augmented Generation) system that lets you query your Obsidian markdown vault using AI. Answers are synthesized from multiple relevant notes using semantic search and a local LLM—no external APIs, no data leakage.

## Features

✨ **Multi-Note Context**  
Answers are grounded in multiple relevant notes from your vault, not just one.

🔐 **100% Local**  
LLM inference (Ollama), embeddings (FastEmbed), and vector search (Qdrant) run locally. Your data never leaves your machine.

⚡ **Fast Semantic Search**  
Vector database retrieval ensures relevant notes are found instantly.

📝 **Safe Note Writing**  
Propose diffs before appending to notes. Review changes atomically before writing.

🌐 **RESTful API**  
Simple HTTP endpoints for querying, proposing, and applying changes. Integrates with Obsidian plugins or any external app.

## Architecture

The system consists of:

```
┌─────────────────────┐
│  Obsidian Vault    │  (Source: markdown notes)
└──────────┬──────────┘
           │
    ┌──────▼────────────────────┐
    │  LlamaIndex               │  Document loading & indexing
    ├─────────────────────────────┤
    │ • ObsidianReader           │
    │ • SentenceSplitter (800ch) │
    │ • Multi-note bundling      │
    └──────┬──────────────────────┘
           │
    ┌──────┼──────────────┐
    │      │              │
    ▼      ▼              ▼
┌─────┐ ┌──────┐     ┌────────┐
│Qdrant│ │Ollama│     │FastEmbed
│ VDB │ │ LLM  │     │Embeddings
└─────┘ └──────┘     └────────┘
    │      │              │
    └──────┼──────────────┘
           │
    ┌──────▼──────────────┐
    │  FastAPI Server    │  RESTful endpoints
    ├──────────────────────┤
    │ • /ask              │  (Query + multi-note synthesis)
    │ • /propose-append   │  (Generate diffs)
    │ • /apply-append     │  (Write to vault)
    │ • /health, /diag    │  (Monitoring)
    └──────────────────────┘
           │
           │ HTTP
           ▼
    ┌────────────────────┐
    │  Obsidian Plugin   │
    │  or External App   │
    └────────────────────┘
```

**View the Architecture Diagram:**

![Obsidian RAG Architecture](https://www.plantuml.com/plantuml/svg/TLHDRzim3BthLn3PfGNc15knImv3qtRTEcHhjdOz3GXectQ4o98hoKwpOVzzb9mF9q6HWwF7nwz7IfVEe_LDfOINNX7Sfqxc4ZNyd7o6YSqMqbFc6qj2kANKDLgi8CLiMLhJwFpQA6FXpUqa_7gCp5IrqQJzWrzpLCinK9UAezJiYoN1u5f9jiCKrsG7y5V0tWa6kp9cgYcb7W0wC1jiNaTC_Ei5cypkNebqYyu7wmFPDfWvKC4GrlAGDqAtZ5R-pga-CjRMrCPHWdLDEe-y3NJAPOvQzvaHEEKj29LVl8KHDrL6OeS4Ph-tcJKPEITr-KgBKuKLtkcSNc8K5Ovp6SwdKdogKif_wxEhoUHkb9QKk0gLIaWdxRlXX_ETFXHuHpE9WTatVY-6xySNQUTW8d9Gz0rwx9URypb5nvOVkKKEzyGhmQjpSnKZF4UGUOLHETdU0ZnXepmdhT0kSxFIe8qdr-LjWosaFLeDI9AFsod36BuyFivu1PyRSjw9BHuuntvZ-Ffm_vsvZfjsvCG1UxCPVQYt10VCxSJxu7wweeiKqTwqEBqbRoMruSOeQeDEsQBHIoVwj6rtSKRiL98cYvuW0ZaloYc_4vZ9RQUxavLKQALVWoFaUtxYqGsLFTnQ-mKv-OS0jLkH5HlJNXDc5LAZsYd7cx1J9lBYg6A3cCSHmWZIHgeSSbaKOYlO0HUzgMG6AwwIH0SEXyUAAOFvF6pNsRdOYtBGikE6QTCuZpHcjx9SU335TgY_UDfGSGgPH7jcjASNpntdWeVIMEt0cSPcB8Bd6QMDbqOF1T_nsCucR6ey5ntYRX-PgSbG9OMqZeFrtjEnIDWHE0VPeDnq-WtudMBKKSLrS-ERPM3ZIle5T1Sd4B2WJiCeZUlCjQLMqgfxVdfrNVBVyBx_1m)

1. **Online viewer** (easiest): Copy contents of [ARCHITECTURE.puml](./ARCHITECTURE.puml) and paste in [PlantUML Online Editor](https://www.plantuml.com/plantuml/uml/)
2. **Generate locally**: `brew install plantuml && plantuml ARCHITECTURE.puml`
3. **Source file**: [ARCHITECTURE.puml](./ARCHITECTURE.puml)

**Architecture Overview:**
- **Obsidian Vault** → Markdown notes storage
- **LlamaIndex** → Document loading & multi-note retrieval
- **Qdrant** → Vector database for semantic search
- **Ollama** → Local LLM inference (llama3.2:3b, no external APIs)
- **FastEmbed** → Sentence embeddings (BAAI/bge-small-en-v1.5)
- **FastAPI** → RESTful endpoints (/ask, /propose-append, /apply-append)

## Quick Start

### Prerequisites

- Docker & Docker Compose
- Obsidian vault with markdown notes

### Run

```bash
cd docker/obsidian-ai

# Start all services
docker compose up -d

# Verify health
curl http://localhost:8787/health
# Expected: {"status":"ok"}
```

### Use

**Ask a question across your notes:**
```bash
curl -X POST http://localhost:8787/ask \
  -H "Content-Type: application/json" \
  -d '{"question":"Summarize key themes in my notes","top_k":3}'
```

**Response:**
```json
{
  "answer": "Based on your notes, key themes include...",
  "sources": ["note1.md", "note2.md", "note3.md"]
}
```

**Propose an addition (preview diff before writing):**
```bash
curl -X POST http://localhost:8787/propose-append \
  -H "Content-Type: application/json" \
  -d '{
    "note_path": "daily.md",
    "heading": "AI Summary",
    "instruction": "Add a summary of today's notes",
    "content": "Today I learned about....."
  }'
```

**Apply an addition (atomic write to vault):**
```bash
curl -X POST http://localhost:8787/apply-append \
  -H "Content-Type: application/json" \
  -d '{
    "note_path": "daily.md",
    "heading": "AI Summary",
    "content": "Today I learned about....."
  }'
```

## Configuration

Set environment variables to customize behavior:

| Variable | Default | Description |
|----------|---------|-------------|
| `VAULT_DIR` | `/vault` | Path to Obsidian vault (markdown files) |
| `QDRANT_URL` | `http://qdrant:6333` | Qdrant vector database endpoint |
| `QDRANT_COLLECTION` | `obsidian` | Collection name in Qdrant |

Example (in `docker-compose.yml`):
```yaml
rag:
  environment:
    - VAULT_DIR=/vault
    - QDRANT_URL=http://qdrant:6333
```

## Testing

Run the test suite locally:

```bash
# Install development dependencies
pip install -r rag/requirements.txt

# Run tests
pytest rag/test_app.py -v

# Run with coverage
pytest rag/test_app.py --cov=app --cov-report=html
```

**Test Coverage:**
- ✅ Health & diagnostics endpoints
- ✅ Schema validation
- ✅ Ask endpoint (multi-note retrieval)
- ✅ Propose-append (diff generation)
- ✅ Apply-append (file operations)
- ✅ Error handling & edge cases

## API Reference

### `/health` (GET)
Health check.

**Response:**
```json
{"status":"ok"}
```

---

### `/diag` (GET)
Configuration & diagnostic info.

**Response:**
```json
{
  "llm": "Ollama(model='llama3.2:3b',...)",
  "embed": "FastEmbed(BAAI/bge-small-en-v1.5)",
  "vault_dir": "/vault",
  "qdrant": "http://qdrant:6333",
  "collection": "obsidian"
}
```

---

### `/ask` (POST)
Query your vault with multi-note context.

**Request:**
```json
{
  "question": "What did I learn about X?",
  "top_k": 3
}
```

**Response:**
```json
{
  "answer": "Synthesized answer from multiple notes...",
  "sources": ["file1.md", "file2.md"]
}
```

---

### `/propose-append` (POST)
Generate a diff before writing to a note.

**Request:**
```json
{
  "note_path": "daily.md",
  "heading": "Summary",
  "instruction": "Summarize today",
  "content": "Today's summary..."
}
```

**Response:**
```json
{
  "proposed_content": "## Summary\n\nToday's summary...",
  "unified_diff": "--- daily.md\n+++ daily.md\n..."
}
```

---

### `/apply-append` (POST)
Atomically write to a note (creates or appends).

**Request:**
```json
{
  "note_path": "daily.md",
  "heading": "Summary",
  "content": "Today's summary..."
}
```

**Response:**
```json
{
  "status": "ok",
  "bytes_written": 142
}
```

## Development

### Rebuild the RAG app after code changes

```bash
cd docker/obsidian-ai

# Rebuild only the rag container
docker compose up -d --build rag

# Or hot-patch if keychain is locked:
docker cp rag/app.py rag:/app/app.py && docker restart rag
```

### View logs

```bash
docker logs -f rag
```

### Stop all services

```bash
docker compose down
```

### macOS keychain unlock (if needed for Docker builds)

```bash
security -v unlock-keychain ~/Library/Keychains/login.keychain-db
```

## Design Decisions

| Decision | Rationale |
|----------|-----------|
| **Local LLM (Ollama)** | Privacy, no API costs, offline capability |
| **FastEmbed** | Lightweight embeddings, ONNX runtime, no external deps |
| **Qdrant** | Fast vector search, easy setup, good LlamaIndex integration |
| **LlamaIndex** | Abstraction over LLM + vector DB, handles chunking & retrieval |
| **Multi-note synthesis** | Better context, more robust answers vs. single-note bias |
| **RESTful API** | Plugin-agnostic, extensible, easy to integrate |
| **Atomic file ops** | Safe; preview diffs before writing to vault |

## Limitations

- **Context window**: Capped at 2048 tokens for the 3B model to avoid OOM.
- **LLM quality**: Smaller models (3B) trade quality for speed/memory.
- **Chunk size**: 800 tokens with 120 overlap—may miss cross-boundary context.
- **Real-time updates**: Vector index is built at startup; new vault edits require restart.

## Future Improvements

- [ ] Auto-reindex on vault changes (file watcher)
- [ ] Configurable LLM models (swap Ollama model)
- [ ] Streaming responses for long generations
- [ ] RAG hit highlighting in Obsidian UI
- [ ] Note relationships & citation tracking
- [ ] Batch query processing

## License

MIT

## Contributing

Found a bug or have a feature idea? Open an issue or submit a PR!

---

**Built with ❤️ for local-first knowledge management.**
