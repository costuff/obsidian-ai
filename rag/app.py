from fastapi import FastAPI
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from typing import List, Optional
import os, difflib, pathlib

from llama_index.readers.obsidian import ObsidianReader
from llama_index.core import VectorStoreIndex, StorageContext, Settings
from llama_index.core.node_parser import SentenceSplitter
from qdrant_client import QdrantClient
from llama_index.vector_stores.qdrant import QdrantVectorStore
from fastapi.middleware.cors import CORSMiddleware
# Local-only LLM + embeddings
from llama_index.llms.ollama import Ollama
from llama_index.embeddings.fastembed import FastEmbedEmbedding

VAULT_DIR   = os.environ.get("VAULT_DIR", "/vault")
QDRANT_URL  = os.environ.get("QDRANT_URL", "http://qdrant:6333")
COLLECTION  = os.environ.get("QDRANT_COLLECTION", "obsidian")

api = FastAPI()
vector_index = None

# Enable CORS for all origins (adjust as needed for production)
api.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
        allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

@api.on_event("startup")
def build_index():
    global vector_index

    # Force a small local model + capped context so we never OOM
    Settings.llm = Ollama(
        model="llama3.2:3b",              # small, reliable
        base_url="http://ollama:11434",   # container name + port
        request_timeout=120.0,
        context_window=2048,              # lower to 1536/1024 if memory is tight
    )
    # Keep embeddings fully local
    Settings.embed_model = FastEmbedEmbedding(model_name="BAAI/bge-small-en-v1.5")

    # Log once so we can see the active model in 'docker logs rag'
    print(f"[RAG] LLM={Settings.llm} | EMBED=FastEmbed(BAAI/bge-small-en-v1.5) | VAULT_DIR={VAULT_DIR}")

    docs = ObsidianReader(VAULT_DIR).load_data()
    splitter = SentenceSplitter(chunk_size=800, chunk_overlap=120)
    Settings.node_parser = splitter

    qclient = QdrantClient(url=QDRANT_URL)
    vstore  = QdrantVectorStore(client=qclient, collection_name=COLLECTION)
    storage = StorageContext.from_defaults(vector_store=vstore)

    vector_index = VectorStoreIndex.from_documents(docs, storage_context=storage)

# ---------- Simple health/diag ----------
@api.get("/health")
def health():
    return {"status": "ok"}

@api.get("/diag")
def diag():
    return {
        "llm": str(Settings.llm),
        "embed": "FastEmbed(BAAI/bge-small-en-v1.5)",
        "vault_dir": VAULT_DIR,
        "qdrant": QDRANT_URL,
        "collection": COLLECTION,
    }

# ---------- Schemas ----------
class AskRequest(BaseModel):
    question: str
    top_k: int = 3  # keep small for reliability

class AskResponse(BaseModel):
    answer: str
    sources: List[str]

class ProposeAppendRequest(BaseModel):
    note_path: str
    heading: Optional[str]
    instruction: str
    content: Optional[str] = None

class ProposeAppendResponse(BaseModel):
    proposed_content: str
    unified_diff: str

class ApplyAppendRequest(BaseModel):
    note_path: str
    heading: Optional[str]
    content: str

class ApplyAppendResponse(BaseModel):
    status: str
    bytes_written: int

# ---------- Handlers ----------
@api.post("/ask", response_model=AskResponse)
def ask(req: AskRequest):
    try:
        if vector_index is None:
            return JSONResponse(status_code=503, content={"error": "index_not_ready"})

        # Retrieve more chunks than requested and then keep top_k DISTINCT notes.
        retriever = vector_index.as_retriever(similarity_top_k=max(req.top_k * 3, 6))
        retrieved = retriever.retrieve(req.question)

        source_chunks = {}
        for n in retrieved:
            meta = getattr(n.node, "metadata", {}) or {}
            src = meta.get("file_name") or meta.get("note_name") or meta.get("file_path") or "unknown"
            if src not in source_chunks:
                source_chunks[src] = []
            text = (n.node.get_content() or "").strip()
            if text:
                source_chunks[src].append(text)

        ordered_sources = list(source_chunks.keys())[:req.top_k]
        context_blocks = []
        for src in ordered_sources:
            # Keep one representative chunk per note for a compact, multi-note context.
            excerpt = source_chunks[src][0][:1400] if source_chunks[src] else ""
            context_blocks.append(f"[Source: {src}]\n{excerpt}")

        if not context_blocks:
            return AskResponse(
                answer="I could not find relevant notes in the vault for that question.",
                sources=[]
            )

        prompt = (
            "You are an assistant answering from Obsidian notes.\\n"
            "Use the provided sources and synthesize a single answer.\\n"
            "Prefer combining information across multiple sources when available.\\n"
            "If sources disagree, mention that briefly.\\n"
            "Keep the answer concise and factual.\\n\\n"
            f"Question:\\n{req.question}\\n\\n"
            "Sources:\\n"
            + "\\n\\n".join(context_blocks)
            + "\\n\\nAnswer:"
        )

        llm_resp = Settings.llm.complete(prompt)
        answer_text = getattr(llm_resp, "text", str(llm_resp)).strip()

        return AskResponse(answer=answer_text, sources=ordered_sources)
    except Exception as e:
        # Return a clear error instead of a 500 stack trace
        return JSONResponse(status_code=503, content={"error":"llm_failed","detail":str(e)})

@api.post("/propose-append", response_model=ProposeAppendResponse)
def propose_append(req: ProposeAppendRequest):
    note_abs = pathlib.Path(VAULT_DIR) / req.note_path
    original = note_abs.read_text(encoding="utf-8") if note_abs.exists() else ""
    block = req.content or f"## {req.heading or 'AI Summary'}\n\n*<generated based on: {req.instruction}>*\n"
    if req.heading and (f"\n## {req.heading}" in original or original.startswith(f"## {req.heading}")):
        parts = original.split(f"\n## {req.heading}", 1)
        new_text = parts[0] + f"\n## {req.heading}" + "\n\n" + block + "\n" + parts[1]
    else:
        new_text = original.rstrip() + "\n\n" + block + "\n"
    diff = "\n".join(difflib.unified_diff(
        original.splitlines(), new_text.splitlines(),
        fromfile=req.note_path, tofile=req.note_path, lineterm=""
    ))
    return ProposeAppendResponse(proposed_content=block, unified_diff=diff)

@api.post("/apply-append", response_model=ApplyAppendResponse)
def apply_append(req: ApplyAppendRequest):
    note_abs = pathlib.Path(VAULT_DIR) / req.note_path
    note_abs.parent.mkdir(parents=True, exist_ok=True)

    original = note_abs.read_text(encoding="utf-8") if note_abs.exists() else ""
    block = req.content if req.content.endswith("\n") else req.content + "\n"

    if req.heading and (f"\n## {req.heading}" in original or original.startswith(f"## {req.heading}")):
        parts = original.split(f"\n## {req.heading}", 1)
        new_text = parts[0] + f"\n## {req.heading}" + "\n\n" + block + parts[1]
    else:
        new_text = original.rstrip() + "\n\n" + block

    tmp = note_abs.with_suffix(note_abs.suffix + ".tmp")
    tmp.write_text(new_text, encoding="utf-8")
    tmp.replace(note_abs)

    return ApplyAppendResponse(status="ok", bytes_written=len(block.encode("utf-8")))
