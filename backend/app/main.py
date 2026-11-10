from fastapi import FastAPI

from app.api import auth, catalog, contracts, master_data, planning, users, views, wallos

app = FastAPI(title="Kontor", docs_url="/api/docs", openapi_url="/api/openapi.json")
app.include_router(auth.router)
app.include_router(users.router)
app.include_router(master_data.persons)
app.include_router(master_data.objects)
app.include_router(master_data.providers)
app.include_router(catalog.router)
app.include_router(contracts.router)
app.include_router(wallos.router)
app.include_router(planning.router)
app.include_router(views.router)


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
