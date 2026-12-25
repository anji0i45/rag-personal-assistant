import httpx
from fastapi import FastAPI
from starlette.middleware.trustedhost import TrustedHostMiddleware

from .answers import MODEL, OLLAMA_URL
from .embeddings import ROOT
from .guard import LocalRequests
from .connections import router as connected_router, lifespan

from .answers import router as answers_router
from .chats import router as chats_router
from .documents import router
from .search import router as search_router

app = FastAPI(lifespan=lifespan, title="Personal Research Assistant")
from .workspaces import WorkspaceAuth
from .webhooks import router as hooks_router
app.include_router(hooks_router)
app.add_middleware(WorkspaceAuth)
app.add_middleware(LocalRequests)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=["localhost", "127.0.0.1"])
app.include_router(router)
app.include_router(connected_router)
app.include_router(search_router)
app.include_router(answers_router)
app.include_router(chats_router)


@app.get("/api/health")
def health() -> dict[str, str]:
    """Report API availability independently of any model or database."""
    return {"status": "ok"}


@app.get("/api/status")
def status():
    files = all((ROOT / file).is_file() for file in ("model.onnx", "tokenizer.json"))
    try:
        with httpx.Client(timeout=2, trust_env=False) as client:
            response = client.get(OLLAMA_URL + "/api/tags")
            response.raise_for_status()
            installed = any(m["name"] == MODEL for m in response.json()["models"])
        state = "installed" if installed else "missing"
    except (httpx.HTTPError, ValueError, KeyError, TypeError):
        state = "unavailable"
    return {"embedding_files_present": files, "model": MODEL, "ollama_model": state}
