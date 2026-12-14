from dotenv import load_dotenv
from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel
import os, re, math, uuid, json
from typing import Optional
from openai import OpenAI

# ── Optional heavy parsers (graceful fallback if not installed) ──────────────
try:
    import pdfplumber
    HAS_PDF = True
except ImportError:
    HAS_PDF = False

try:
    from docx import Document as DocxDocument
    HAS_DOCX = True
except ImportError:
    HAS_DOCX = False

# ── Config ───────────────────────────────────────────────────────────────────
load_dotenv()

client = OpenAI(
    api_key=os.getenv("GROQ_API_KEY"),
    base_url="https://api.groq.com/openai/v1"
)

app = FastAPI(title="AI Knowledge Assistant API")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── In-memory store ───────────────────────────────────────────────────────────
documents: dict[str, dict] = {}   # doc_id → {name, chunks, full_text}
chat_sessions: dict[str, list] = {}  # session_id → messages

# ── Models ────────────────────────────────────────────────────────────────────
class ChatRequest(BaseModel):
    message: str
    session_id: str
    doc_id: Optional[str] = None

class SummarizeRequest(BaseModel):
    doc_id: str

# ── Text extraction ───────────────────────────────────────────────────────────
def extract_text(filename: str, content: bytes) -> str:
    ext = filename.rsplit(".", 1)[-1].lower()

    if ext == "txt":
        return content.decode("utf-8", errors="replace")

    if ext == "pdf":
        if HAS_PDF:
            import io
            text_parts = []
            with pdfplumber.open(io.BytesIO(content)) as pdf:
                for page in pdf.pages:
                    t = page.extract_text()
                    if t:
                        text_parts.append(t)
            return "\n\n".join(text_parts)
        return "[PDF parsing requires pdfplumber. Install it with: pip install pdfplumber]"

    if ext == "docx":
        if HAS_DOCX:
            import io
            doc = DocxDocument(io.BytesIO(content))
            return "\n".join(p.text for p in doc.paragraphs if p.text.strip())
        return "[DOCX parsing requires python-docx. Install it with: pip install python-docx]"

    return "[Unsupported file type]"

# ── Chunking ──────────────────────────────────────────────────────────────────
def chunk_text(text: str, size: int = 500, overlap: int = 50) -> list[str]:
    words = text.split()
    chunks, i = [], 0
    while i < len(words):
        chunk = " ".join(words[i:i + size])
        if chunk.strip():
            chunks.append(chunk)
        i += size - overlap
    return chunks

# ── Simple keyword retrieval (no vector DB needed) ───────────────────────────
def retrieve_chunks(query: str, chunks: list[str], top_k: int = 4) -> list[str]:
    query_words = set(re.findall(r"\w+", query.lower()))
    scored = []
    for chunk in chunks:
        chunk_words = set(re.findall(r"\w+", chunk.lower()))
        score = len(query_words & chunk_words) / max(1, math.sqrt(len(query_words)))
        scored.append((score, chunk))
    scored.sort(reverse=True)
    top = [c for _, c in scored[:top_k] if _ > 0]
    return top if top else chunks[:top_k]

# ── Gemini call (with mock fallback) ─────────────────────────────────────────
def call_llm(prompt: str) -> str:
    if not os.getenv("GROQ_API_KEY"):
        return "No Groq API key configured."

    response = client.chat.completions.create(
        model="openai/gpt-oss-20b",
        messages=[
            {"role": "user", "content": prompt}
        ],
        temperature=0.3,
    )

    return response.choices[0].message.content

# ── Routes ────────────────────────────────────────────────────────────────────
@app.get("/health")
def health():
    return {"status": "ok", "groq_configured": bool(os.getenv("GROQ_API_KEY"))}

@app.post("/upload")
async def upload_file(file: UploadFile = File(...)):
    allowed = {"pdf", "docx", "txt"}
    ext = file.filename.rsplit(".", 1)[-1].lower() if "." in file.filename else ""
    if ext not in allowed:
        raise HTTPException(400, f"Unsupported file type '.{ext}'. Allowed: {', '.join(allowed)}")

    content = await file.read()
    text = extract_text(file.filename, content)
    chunks = chunk_text(text)
    doc_id = str(uuid.uuid4())

    documents[doc_id] = {
        "name": file.filename,
        "chunks": chunks,
        "full_text": text,
        "size": len(content),
        "word_count": len(text.split()),
        "chunk_count": len(chunks),
    }

    return {
        "doc_id": doc_id,
        "filename": file.filename,
        "word_count": len(text.split()),
        "chunk_count": len(chunks),
        "preview": text[:300] + ("…" if len(text) > 300 else ""),
    }

@app.post("/chat")
async def chat(req: ChatRequest):
    if req.session_id not in chat_sessions:
        chat_sessions[req.session_id] = []

    history = chat_sessions[req.session_id]
    context_block = ""
    citations = []

    if req.doc_id and req.doc_id in documents:
        doc = documents[req.doc_id]
        relevant = retrieve_chunks(req.message, doc["chunks"])
        citations = [c[:200] + "…" for c in relevant]
        context_block = (
            f"You are an expert assistant. Answer based ONLY on the document excerpts below.\n"
            f"If the answer isn't in the excerpts, say so honestly.\n\n"
            f"Document: {doc['name']}\n\n"
            + "\n\n---\n\n".join(f"[Excerpt {i+1}]\n{c}" for i, c in enumerate(relevant))
            + f"\n\nUser question: {req.message}\n\nAnswer clearly and cite excerpt numbers."
        )
    else:
        context_block = (
            "You are a helpful AI Knowledge Assistant. "
            "Answer the user's question helpfully and concisely.\n\n"
            f"User: {req.message}"
        )

    answer = call_llm(context_block)
    history.append({"role": "user", "content": req.message})
    history.append({"role": "assistant", "content": answer})

    return {"answer": answer, "citations": citations, "session_id": req.session_id}

@app.post("/summarize")
async def summarize(req: SummarizeRequest):
    if req.doc_id not in documents:
        raise HTTPException(404, "Document not found")

    doc = documents[req.doc_id]
    # Take evenly-spaced chunks for a holistic summary
    sample_chunks = doc["chunks"][::max(1, len(doc["chunks"]) // 8)][:8]
    prompt = (
        f"Summarize the following document titled '{doc['name']}' in 3–5 concise bullet points. "
        f"Focus on key insights and main themes.\n\n"
        + "\n\n".join(sample_chunks)
    )
    summary = call_llm(prompt)
    return {"summary": summary, "doc_name": doc["name"]}

@app.get("/documents")
def list_documents():
    return [
        {"doc_id": k, "name": v["name"], "word_count": v["word_count"], "chunk_count": v["chunk_count"]}
        for k, v in documents.items()
    ]

@app.delete("/documents/{doc_id}")
def delete_document(doc_id: str):
    if doc_id not in documents:
        raise HTTPException(404, "Document not found")
    del documents[doc_id]
    return {"deleted": doc_id}
