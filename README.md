# Petal | Local AI knowledge assistant

Ask questions across uploads and selected workspace content. Petal runs search, reranking and answer generation on your computer. Use **Files only** for evidence checks, **AI + files** for labeled model guidance or **Auto** to switch by question.

[Docker quick start](#docker-quick-start) | [Connector setup](docs/connected/README.md) | [Developer guide](docs/development.md) | [Builds](https://github.com/anji0i45/rag-personal-assistant/actions/workflows/containers.yml)

## MVP 2 | Connected assistant preview

**Why did the Atlas launch slip, and when was it approved to ship?** Petal combines a Slack discussion with the Drive release plan, then looks up the Notion approval policy.

[![Edited browser demo of cross-source answers with simulated provider data](docs/connected/Petal.gif)](docs/connected/Petal.mp4)

[Watch the 43-second video](docs/connected/Petal.mp4) | [Test results and limitations](docs/connected/README.md)

The demo uses fictional provider responses, real local embeddings and Ollama. All three example questions passed a [follow-up test](docs/connected/README.md) after a citation fix. Live provider sign-in remains unverified.

```mermaid
flowchart LR
  A[Uploads or scheduled sync] --> B[Extract and chunk]
  B --> C[(PostgreSQL + pgvector)]
  D[Question] --> E[LangGraph source routing]
  E --> F[MiniLM question embedding]
  E --> G[PostgreSQL full-text search]
  C --> F
  C --> G
  F --> H[Rank fusion]
  G --> H
  H --> I[Optional cross-encoder]
  I --> J[Ollama and source links]
```

The router uses source hints and a bounded fallback. Hybrid search is the default. On the [60-page handbook](docs/field-test/Linden-Loop-2026.pdf), all three methods retrieved every required page for 9/9 answerable questions. Historical SQLite median search times were 9.57 ms for semantic, 10.81 ms for hybrid and 340.98 ms with reranking. These timings exclude answer generation.

## MVP 1 | Personal research assistant

Upload files, ask follow-ups and expand page citations. React and FastAPI use MiniLM embeddings, SQLite, NumPy cosine search and local Qwen through Ollama.

[![Original 48-second handbook walkthrough](docs/field-test/Petal.gif)](docs/field-test/Petal.mp4)

[Original questions and results](docs/field-test/README.md) | [MVP 1 source](https://github.com/anji0i45/rag-personal-assistant/tree/ef5c162df6fb55560a7d9bb307462443faa40b2b)

The 60-page PDF indexed in 2.29 seconds. Petal answered 5/10 correctly on first attempts and 6/10 after retrying one timeout.

## Docker quick start

PostgreSQL with pgvector is required and starts automatically. **Upgrading from SQLite?** [Import your old library](docs/postgres.md) before uploading new files.

1. Start [Docker Desktop](https://www.docker.com/products/docker-desktop/) with Linux containers or Docker Engine with Compose v2. The target is Linux AMD64. Allow roughly 4 CPU cores, 8 GB RAM and 15 GB free disk as planning estimates. No GPU or paid AI key is required.
2. **For this preview**, run `docker compose up --build -d --wait` in the repository root. This builds the checked-out version.
3. **For the latest published build**, save [deploy/compose.yaml](deploy/compose.yaml) as `compose.yaml` in an empty folder and run the following command there. The [web](https://github.com/users/anji0i45/packages/container/package/petal-web) and [API](https://github.com/users/anji0i45/packages/container/package/petal-api) images can lag behind the preview.

```sh
docker compose up -d --wait
```

Choose one installation method. First startup downloads images, MiniLM, the reranker and Qwen. Open [Petal](http://127.0.0.1:8080), upload [sample.txt](sample.txt) and ask *What technical skills does Mira have?* External connections are optional.

Stop with `docker compose down`. Named volumes retain chats, uploads and models. Avoid `down -v` unless you intend to remove those volumes. Keep this single-user app on loopback. Documents and chats are stored locally without encryption.

**MVP 3 preview** | [Optional local accounts and private workspaces](docs/preview.md). Shared teams, admin controls and analytics are still planned. The guide also covers webhook setup and HNSW benchmarks.
