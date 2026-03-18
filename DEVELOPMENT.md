# Development Guide

How to extend and improve the Obsidian RAG system.

## Project Structure

```
docker/obsidian-ai/
├── README.md                    # Main documentation
├── ARCHITECTURE.puml            # PlantUML architecture diagram
├── Makefile                     # Quick command shortcuts
├── docker-compose.yml           # Service orchestration
├── common-actions.md            # Obsidian integration notes
└── rag/
    ├── Dockerfile              # Container image definition
    ├── app.py                  # FastAPI application
    ├── test_app.py            # Pytest test suite
    └── requirements.txt        # Python dependencies
```

## Setting Up Development Environment

### Local Setup (without Docker)

```bash
cd docker/obsidian-ai/rag

# Create virtual environment
python3 -m venv venv
source venv/bin/activate

# Install dependencies
pip install -r requirements.txt

# Run tests
pytest test_app.py -v
```

### Quick Dev Commands

```bash
# Using Makefile
make help              # Show all available commands
make up                # Start all services
make test              # Run test suite
make logs              # Follow rag service logs
make rebuild           # Rebuild rag container after code changes
make clean             # Stop services and cleanup
```

## Running Tests

### Test Suite Overview

The test suite covers:
- **Health & Diagnostics**: Endpoint availability and config reporting
- **Schema Validation**: Pydantic model validation
- **Ask Endpoint**: Retrieval logic, multi-note synthesis, error cases
- **Propose Append**: Diff generation, default content
- **Apply Append**: File creation, appending, heading management
- **CORS**: Cross-origin request headers

### Run Tests

```bash
# Basic test run
pytest rag/test_app.py -v

# With coverage report
pytest rag/test_app.py --cov=rag/app --cov-report=html
open htmlcov/index.html

# Run specific test class
pytest rag/test_app.py::TestAskEndpoint -v

# Run with live print statements
pytest rag/test_app.py -v -s
```

## Making Changes to the RAG App

### Edit app.py and Rebuild

```bash
# 1. Edit the code
vim rag/app.py

# 2. Verify syntax
python3 -m py_compile rag/app.py

# 3. Run tests locally
pytest rag/test_app.py -v

# 4. Rebuild and deploy
make rebuild

# 5. Verify it's up
make health
```

### Quick Syntax Check

```bash
python3 -c "import rag.app; print('✓ Valid')"
```

## Key Components to Understand

### 1. **Document Loading (ObsidianReader)**
Loads all `.md` files from `VAULT_DIR` and splits them into chunks.

```python
docs = ObsidianReader(VAULT_DIR).load_data()
```

### 2. **Chunking (SentenceSplitter)**
Splits documents into overlapping chunks for better retrieval context.

```python
splitter = SentenceSplitter(chunk_size=800, chunk_overlap=120)
```

### 3. **Vector Indexing (Qdrant + LlamaIndex)**
Stores embeddings and enables semantic search.

```python
vstore = QdrantVectorStore(client=qclient, collection_name=COLLECTION)
vector_index = VectorStoreIndex.from_documents(docs, storage_context=storage)
```

### 4. **Multi-Note Retrieval**
Groups retrieved chunks by source note, then synthesizes across multiple sources.

```python
retriever = vector_index.as_retriever(similarity_top_k=max(req.top_k * 3, 6))
retrieved = retriever.retrieve(req.question)
```

### 5. **LLM Synthesis**
Passes multi-note context to Ollama for final answer generation.

```python
llm_resp = Settings.llm.complete(prompt)
```

## Common Modifications

### Change the LLM Model

Edit `rag/app.py`:

```python
Settings.llm = Ollama(
    model="llama2:7b",  # Change this
    base_url="http://ollama:11434",
    context_window=2048,
)
```

Then rebuild: `make rebuild`

### Change Chunk Size

```python
splitter = SentenceSplitter(chunk_size=1024, chunk_overlap=200)  # Adjust size
```

### Increase Top-K Retrieval

Modify `AskRequest` schema:

```python
class AskRequest(BaseModel):
    question: str
    top_k: int = 5  # Was 3, now 5
```

### Add Logging

```python
import logging

logging.basicConfig(level=logging.DEBUG)
logger = logging.getLogger(__name__)

logger.debug(f"Retrieved {len(retrieved)} nodes")
```

## Debugging

### Check Container Logs

```bash
docker logs -f rag          # Follow live logs
docker logs rag --tail 50   # Last 50 lines
```

### Test Individual Endpoints

```bash
# Health
curl http://localhost:8787/health

# Ask query
curl -X POST http://localhost:8787/ask \
  -H 'Content-Type: application/json' \
  -d '{"question":"What is AI?","top_k":3}'

# Diag
curl http://localhost:8787/diag | jq .
```

### Hot-Patch in Container (when Docker build fails)

```bash
# Copy updated file
docker cp rag/app.py rag:/app/app.py

# Restart
docker restart rag

# Verify
curl http://localhost:8787/health
```

## Performance Tuning

### Reduce Memory Usage

Lower context window:
```python
context_window=1024  # Was 2048
```

### Speed Up Retrieval

Reduce similarity search candidates:
```python
similarity_top_k=max(req.top_k * 2, 4)  # Was 3, now 2
```

### Speed Up Embedding

Use faster embedding model (if available):
```python
Settings.embed_model = FastEmbedEmbedding(model_name="BAAI/bge-base-en-v1.5")
```

## Adding New Endpoints

Example: Add a `/summarize` endpoint

```python
class SummarizeRequest(BaseModel):
    note_path: str
    num_sentences: int = 3

class SummarizeResponse(BaseModel):
    summary: str
    source: str

@api.post("/summarize", response_model=SummarizeResponse)
def summarize(req: SummarizeRequest):
    """Summarize a specific note."""
    note_abs = pathlib.Path(VAULT_DIR) / req.note_path
    content = note_abs.read_text() if note_abs.exists() else ""
    
    prompt = f"Summarize this in {req.num_sentences} sentences:\n\n{content}"
    resp = Settings.llm.complete(prompt)
    
    return SummarizeResponse(summary=resp.text, source=req.note_path)
```

Then add tests in `test_app.py`.

## Architecture Visualization

The `ARCHITECTURE.puml` file contains a PlantUML diagram. View it online:

1. Copy the contents of `ARCHITECTURE.puml`
2. Visit https://www.plantuml.com/plantuml/uml/
3. Paste and render

Or install locally:

```bash
# macOS
brew install plantuml

# Generate PNG
plantuml ARCHITECTURE.puml -o .

# View
open ARCHITECTURE.png
```

## Production Checklist

- [ ] Run full test suite: `make test`
- [ ] Check logs for errors: `make logs`
- [ ] Verify health endpoint: `make health`
- [ ] Test /ask with sample questions
- [ ] Review code for hardcoded paths
- [ ] Document any custom modifications
- [ ] Push changes to git
- [ ] Tag release if necessary

## Common Issues

### Issue: "index_not_ready" error
**Cause**: RAG service started but hasn't finished indexing vault.  
**Fix**: Wait 10-30 seconds, then retry request.

### Issue: "Recv failure: Connection reset by peer"
**Cause**: RAG container crashed or is restarting.  
**Fix**: Check logs (`make logs`) and rebuild if needed.

### Issue: Docker build fails with keychain error
**Cause**: macOS credential helper locked.  
**Fix**: `security -v unlock-keychain ~/Library/Keychains/login.keychain-db`

### Issue: Out of memory
**Cause**: LLM context window too large.  
**Fix**: Lower `context_window` from 2048 to 1024.

## Contributing

1. Fork the repo
2. Create a feature branch: `git checkout -b feature/my-feature`
3. Make changes and add tests
4. Run test suite: `make test`
5. Commit: `git commit -am "Add my feature"`
6. Push: `git push origin feature/my-feature`
7. Open a PR

---

**Questions?** Check the main [README.md](./README.md) or open an issue.
