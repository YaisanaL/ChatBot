# KyaBolTahae — AI Knowledge Assistant

A full-stack RAG-powered knowledge assistant with a ChatGPT-style dark UI.
Upload PDFs, DOCX, or TXT files and ask questions grounded in your documents.

---

## Project Structure

```
ai-knowledge-assistant/
├── backend/
│   ├── main.py            # FastAPI app — upload, chat, summarize, RAG
│   └── requirements.txt
└── frontend/
    └── index.html         # Single-file React app (no build step!)
```

---

## Quick Start (5 minutes)

### 1 — Get a Grock API Key 

1. Go to https://aistudio.google.com/app/apikey
2. Click **Create API Key**
3. Copy it — you'll use it in step 3

### 2 — Install backend dependencies

```bash
cd backend
pip install -r requirements.txt
```

> Need Python 3.9+. Optionally use a venv:
> `python -m venv .venv && source .venv/bin/activate`

### 3 — Start the backend

```bash
# Linux / macOS
GEMINI_API_KEY=your_key_here uvicorn main:app --reload --port 8000

# Windows (PowerShell)
$env:GEMINI_API_KEY="your_key_here"
uvicorn main:app --reload --port 8000
```

You should see:
```
INFO:     Uvicorn running on http://127.0.0.1:8000 (Press CTRL+C to quit)
```

### 4 — Open the frontend

Just open the file in your browser — **no build step needed!**

```bash
# macOS
open frontend/index.html

# Linux
xdg-open frontend/index.html

# Windows
start frontend/index.html
```

Or drag `frontend/index.html` into Chrome/Firefox.

---

## Features

| Feature | How it works |
|---|---|
| **File Upload** | Drag & drop or click "Upload File" (PDF, DOCX, TXT) |
| **Document Q&A** | Select a doc → ask questions → get cited answers |
| **Summarize** | Click "✨ Summarize Doc" for instant bullet-point summary |
| **General Chat** | Works without any document too |
| **Multi-session** | Click "✚ New Conversation" for separate chat histories |
| **Dark UI** | Full ChatGPT-style dark interface with animations |

---

## RAG Pipeline (Simplified)

```
Upload file
    ↓
Extract text (pdfplumber / python-docx / plain text)
    ↓
Chunk into ~500-word windows with 50-word overlap
    ↓
Store chunks in memory (dict)
    ↓
Query → keyword scoring → retrieve top 4 chunks
    ↓
Prompt Gemini with chunks + question
    ↓
Return answer + citation excerpts
```

---

## Running Without a Gemini Key

The app works fully — you'll just get a friendly mock response explaining what would happen with a real key. All file upload, chunking, and retrieval still runs.

---

## API Endpoints

| Method | Endpoint | Description |
|---|---|---|
| GET | `/health` | Check backend status + API key |
| POST | `/upload` | Upload file, returns doc_id |
| POST | `/chat` | Send message, get AI answer |
| POST | `/summarize` | Summarize a document |
| GET | `/documents` | List uploaded documents |
| DELETE | `/documents/{id}` | Delete a document |

---

## Upgrading to Production

- Replace in-memory store with **ChromaDB** or **Pinecone** for vector search
- Add **authentication** (JWT / OAuth)
- Use **streaming responses** for real-time typing effect
- Deploy backend to **Railway / Render / Fly.io**
- Deploy frontend to **Vercel / Netlify** (convert to proper React app with Vite)
