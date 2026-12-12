from fastapi import FastAPI

from .documents import router

app = FastAPI(title="Personal Research Assistant")
app.include_router(router)


@app.get("/api/health")
def health() -> dict[str, str]:
    """Report API availability independently of any model or database."""
    return {"status": "ok"}
