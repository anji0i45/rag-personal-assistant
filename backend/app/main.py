from fastapi import FastAPI

from .answers import router as answers_router
from .chats import router as chats_router
from .documents import router
from .search import router as search_router

app = FastAPI(title="Personal Research Assistant")
app.include_router(router)
app.include_router(search_router)
app.include_router(answers_router)
app.include_router(chats_router)


@app.get("/api/health")
def health() -> dict[str, str]:
    """Report API availability independently of any model or database."""
    return {"status": "ok"}
