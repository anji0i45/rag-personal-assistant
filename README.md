# Petal | RAG Personal Assistant

**Current focus | MVP 1 — Personal AI Research Assistant (persistent conversations with citations)**

Ask questions across local documents and check each answer against the source. The assistant runs locally and shows the supporting passage, filename and page number. When the documents lack evidence, the assistant should say so.

## Product roadmap

| Milestone | Status | Scope |
| --- | --- | --- |
| **MVP 1 — Personal AI Research Assistant** | Current focus | Upload documents, ask questions and get answers grounded in relevant passages, with file and page citations. |
| **MVP 2 — Connected Agentic AI Assistant** | Planned next | Connect Google Drive, Slack and Notion, sync content automatically and select the most relevant sources for each question. |
| **MVP 3 — Enterprise AI Knowledge Assistant** | Future | Add organizational workspaces, employee accounts, admin dashboards, access permissions, data isolation between workspaces and usage analytics. |

## Supported uploads

| Files | Extracted content |
| --- | --- |
| PDF | Embedded text by page, with local OCR for pages without text |
| PNG, JPG, JPEG | Visible text via RapidOCR, up to 16 megapixels |
| DOCX | Body paragraphs and tables as one section |
| XLSX | One section per worksheet, using saved cell values. Formulas are not recalculated |
| PPTX | Text and tables by slide |
| CSV | UTF-8 rows and columns |
| TXT, MD, MARKDOWN | UTF-8 text, including Markdown syntax |

Uploads are limited to 10 MiB and 500,000 extracted characters each. PDFs allow 300 pages, with up to 25 pages requiring OCR. Tables allow 25,000 rows and 512 columns. Use modern, unlocked, macro-free Office files. Embedded images in Office files are not transcribed. Check **View text** for OCR mistakes, especially on blurry scans.

## Run locally

Select **Upload files**, add `sample.txt`, close the library and try **What technical skills does Mira have?** Open a citation to compare the answer with the original passage. Select **Search passages** in the sidebar to view ranked excerpts directly. For older files, select **Index document** first.

### Local answer generation

Install [Ollama](https://ollama.com/download), start it and run `ollama pull qwen2.5:1.5b` once. The API uses the local server at `127.0.0.1:11434`. Passage search also works without Ollama. The first answer can take longer while the model loads.

`POST /api/ask` accepts the same query and optional document ID as search, with up to four passages. The model drafts an answer and supporting quotes. The backend checks that each quote occurs in a retrieved passage and looks up the filename and page from storage. Missing or unmatched quotes produce an insufficient-evidence response. A matching quote cannot guarantee the model interpreted it correctly. The standalone ask endpoint is stateless.

### Conversation memory

The chat interface uses `POST /api/chats/stream`. Draft text may change while Petal checks quotes. Only the final response is saved. The original JSON route `POST /api/chats` remains available. Ask **Where does Mira Rao work?**, then **When did she join?** The last three eligible exchanges from the same conversation and document scope help interpret references. Each answer still needs evidence from current documents.

Use **Copy answer** for a single reply or the download icon in the chat header to export the full conversation as a UTF-8 TXT file with cited passages. Exported files may contain personal information. Use **New chat** to start fresh or select a saved conversation to resume it. Rename or delete the selected conversation from its header. Chats are saved in local, unencrypted SQLite storage. Deleting a document removes its citation text and excludes affected turns from context. Saved questions and answers remain until you delete the conversation. Deleting a chat leaves the library intact.

Tested on Windows with Python 3.14 and Node.js 24. From the project root, start the API in PowerShell.

```powershell
cd backend
python -m venv .venv
.venv\Scripts\python -m pip install -r requirements.lock
.venv\Scripts\python download_model.py
.venv\Scripts\python -m pytest -q
.venv\Scripts\python -m uvicorn app.main:app --reload --no-access-log
```

Open another PowerShell terminal at the project root.

```powershell
cd frontend
npm.cmd ci
npm.cmd run build
npm.cmd run dev
```

Open [the local workspace](http://127.0.0.1:5173). Drop `sample.txt` into the library or use **Browse files**, then select **View text**. OCR runs locally on scans. Originals and page text are stored locally in `data/uploads/documents.sqlite3` (Git-ignored, unencrypted). Use trusted documents and keep this single-user app on localhost. The Vite development server forwards `/api` requests to port 8000. To change that target, copy `frontend/.env.example` to `frontend/.env`, edit `API_TARGET` and restart Vite.

## Local indexing

Run the model download once with internet access and curl. The pinned MiniLM tokenizer and ONNX weights stay under Git-ignored `data/minilm/`. ONNX Runtime runs on the CPU. Each page is split into windows of up to 200 content tokens with 20 tokens of overlap. SQLite stores the passage, page number, model version and normalized 384-dimensional vector. Deleting a document removes its chunks. Large uploads may take time because indexing runs during upload.

## Semantic search

`POST /api/search` accepts a query (up to 200 tokens and 1,000 characters), an optional `document_id` and `top_k` (1–10, default 4). NumPy computes exact cosine similarity over normalized vectors from SQLite. Scores rank passages and do not measure answer confidence. Search scans every eligible vector, so latency grows with collection size.

## MVP 1 architecture

```mermaid
flowchart TD
    subgraph Indexing
        A[Document or image upload] --> B[Parse text or run local OCR]
        B --> C[Split into passages with file and page metadata]
        C --> D[Embed passages]
    end
    D --> E[(SQLite: vectors, text and metadata)]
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

**Stack** — Python, FastAPI, React, TypeScript, Tailwind CSS, PyPDF, RapidOCR, MiniLM via ONNX Runtime, SQLite and Ollama.

## Design decisions

- Index documents on upload so repeated questions can reuse the stored vectors.
- Use the same embedding model for passages and questions so their vectors can be compared.
- Map references to stored file and page metadata so readers can open the original evidence.

## Test the local app

1. Open [model status](http://127.0.0.1:5173/api/status). Expect `embedding_files_present` to be true and `ollama_model` to be `installed`. These check file availability. Use a real question to test inference.
2. In **Upload files**, add `sample.txt`. Confirm an indexed chunk appears and **View text** shows Mira's profile. Upload the same file again and expect a duplicate warning.
3. Close the library, select `sample.txt` in the document picker and ask **What are Mira's technical skills?** Look for Python, SQL and Power BI. Expand the citation and check section 1.
4. Ask **What is Mira's favorite sport?** Expect an insufficient evidence response. Use **Search passages** to compare retrieval with generation.
5. Try a text PDF and verify its page numbers. A blank file, locked PDF or unsupported extension should fail. TXT requires UTF-8. Each file is limited to 10 MiB and 500,000 extracted characters. PDFs are limited to 300 pages.

### Local security boundaries

Keep the service bound to loopback. Browser requests use localhost or 127.0.0.1 on ports 5173 and 8000. This is a single-user app without authentication or encryption at rest. Other local programs may access it. Deleting a document leaves saved answers until you delete their chats. Use trusted files. Request limits cannot bound all PDF decompression costs. Explicit instruction patterns are screened before generation, but the filter can miss instructions or exclude legitimate passages. Review citations.

Run `.venv\Scripts\python -m pytest -q` from the backend folder for isolated tests. For a ranking-only benchmark, run `.venv\Scripts\python benchmark_search.py`. It times ten warm runs with 4,000 synthetic chunks and a precomputed query vector.

## Local evaluation

[View the 14 cases and results](backend/results.json) · [Evaluation script](backend/evaluate.py)

| Check | Result |
| --- | --- |
| Expected page ranked first | 10/10 |
| Answer contained expected terms and cited only the expected page | 9/10 |
| Correctly declined questions missing evidence | 4/4 |
| Median search time | 9.68 ms |
| Median time including retrieval and generation | 2.77 s |

This small synthetic benchmark uses two PDFs and two text files with ten short passages. Each answerable question has one supporting page. One date question retrieved the correct page but the model omitted its quote, so Petal withheld the answer. Term and page checks cannot establish full factual accuracy. Timings depend on hardware and model state.

Run from `backend` after setup. The script uses a temporary database and replaces the local results file. The retrieval-only run skips Ollama.

```powershell
.venv\Scripts\python evaluate.py
.venv\Scripts\python evaluate.py --retrieval-only
```
