# RAG Personal Assistant

**Current focus | MVP 1 — Personal AI Research Assistant (foundation implemented)**

Ask questions across personal PDFs and check each answer against the original page. The first version will run locally and show the supporting passage, filename and page number. When the documents lack evidence, the assistant should say so.

## Product roadmap

| Milestone | Status | Scope |
| --- | --- | --- |
| **MVP 1 — Personal AI Research Assistant** | Current focus | Upload documents, ask questions and get answers grounded in relevant passages, with file and page citations. |
| **MVP 2 — Connected Agentic AI Assistant** | Planned next | Connect Google Drive, Slack and Notion, sync content automatically and select the most relevant sources for each question. |
| **MVP 3 — Enterprise AI Knowledge Assistant** | Future | Add organizational workspaces, employee accounts, admin dashboards, access permissions, data isolation between workspaces and usage analytics. |

## Run locally

Phase 1 includes the React workspace and a FastAPI health endpoint. PDF upload, retrieval and answer generation are planned. No model download is needed yet.

Tested on Windows with Python 3.14 and Node.js 24. From the project root, start the API in PowerShell.

```powershell
cd backend
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.lock
.venv\Scripts\python -m pytest -q
.venv\Scripts\python -m uvicorn app.main:app --reload
```

Open another PowerShell terminal at the project root.

```powershell
cd frontend
npm.cmd ci
npm.cmd run build
npm.cmd run dev
```

Open [the local workspace](http://127.0.0.1:5173). **Connected** means the frontend received a healthy response from [FastAPI](http://127.0.0.1:8000/api/health). The Vite development server forwards `/api` requests to port 8000. To change that target, copy `frontend/.env.example` to `frontend/.env`, edit `API_TARGET` and restart Vite.

## Planned MVP 1 architecture

```mermaid
flowchart TD
    subgraph Indexing
        A[PDF upload] --> B[Extract text by page]
        B --> C[Split into passages with file and page metadata]
        C --> D[Embed passages]
    end
    D --> E[(ChromaDB: vectors, text and metadata)]
    subgraph Question answering
        F[Question via React and FastAPI] --> G[Embed question]
        G --> H[Search for similar passages]
        H --> I[Question and retrieved passages]
        I --> J[Local LLM via Ollama]
        J --> K[Answer with source references or insufficient evidence]
    end
    E --> H
    F --> I
```

**Proposed stack** — Python, FastAPI, React, TypeScript, Tailwind CSS, PyPDF, Sentence Transformers, ChromaDB and Ollama.

## Design decisions

- Index documents on upload so repeated questions can reuse the stored vectors.
- Use the same embedding model for passages and questions so their vectors can be compared.
- Map references to stored file and page metadata so readers can open the original evidence.

## How to measure success

Test with questions that have known source pages and questions the documents cannot answer. Track how often the correct page appears in the top four results, whether each citation supports its claim and how often the assistant correctly reports missing evidence.

