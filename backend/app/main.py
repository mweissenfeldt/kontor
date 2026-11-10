from fastapi import FastAPI

from app.api import auth, users

app = FastAPI(title="Kontor", docs_url="/api/docs", openapi_url="/api/openapi.json")
app.include_router(auth.router)
app.include_router(users.router)


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
