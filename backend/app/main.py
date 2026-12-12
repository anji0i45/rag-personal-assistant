from fastapi import FastAPI

app = FastAPI(title="Personal Research Assistant")


@app.get("/api/health")
def health() -> dict[str, str]:
    """Report API availability independently of any model or database."""
    return {"status": "ok"}
