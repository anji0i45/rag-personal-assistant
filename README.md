# RAG Personal Assistant

**Current focus | MVP 1 — Personal AI Research Assistant (design stage)**

Ask questions across personal PDFs and check each answer against the original page. The first version will run locally and show the supporting passage, filename and page number. When the documents lack evidence, the assistant should say so.

## Product roadmap

| Milestone | Status | Scope |
| --- | --- | --- |
| **MVP 1 — Personal AI Research Assistant** | Current focus | Upload documents, ask questions and get answers grounded in relevant passages, with file and page citations. |
| **MVP 2 — Connected Agentic AI Assistant** | Planned next | Connect Google Drive, Slack and Notion, sync content automatically and select the most relevant sources for each question. |
| **MVP 3 — Enterprise AI Knowledge Assistant** | Future | Add organizational workspaces, employee accounts, admin dashboards, access permissions, data isolation between workspaces and usage analytics. |

## MVP 1 architecture

```mermaid
flowchart TD
    subgraph Indexing
        A[PDF upload] --> B[Extract text by page]
        B --> C[Split into passages with file and page metadata]
        C --> D[Embed passages]
    end
    D --> E[(ChromaDB: vectors, text and metadata)]
    subgraph Question answering
        F[Question in Streamlit] --> G[Embed question]
        G --> H[Search for similar passages]
        H --> I[Question and retrieved passages]
        I --> J[Local LLM via Ollama]
        J --> K[Answer with source references or insufficient evidence]
    end
    E --> H
    F --> I
```

**Proposed stack** — Python, Streamlit, PyPDF, Sentence Transformers, ChromaDB and Ollama.

## Design decisions

- Index documents on upload so repeated questions can reuse the stored vectors.
- Use the same embedding model for passages and questions so their vectors can be compared.
- Map references to stored file and page metadata so readers can open the original evidence.

## How to measure success

Test with questions that have known source pages and questions the documents cannot answer. Track how often the correct page appears in the top four results, whether each citation supports its claim and how often the assistant correctly reports missing evidence.

