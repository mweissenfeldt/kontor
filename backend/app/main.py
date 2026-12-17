from contextlib import asynccontextmanager

from fastapi import FastAPI

from app import mcp_server, worker
from app.api import (
    areas,
    auth,
    banking,
    cancellation,
    catalog,
    consumption,
    contracts,
    documents,
    emergency,
    extractions,
    intake,
    integrations,
    master_data,
    mcp_tokens,
    optimizations,
    payments,
    planning,
    scans,
    tariffs,
    tax,
    users,
    views,
    wallos,
)


@asynccontextmanager
async def lifespan(_: FastAPI):
    stop = worker.start()
    async with mcp_server.endpoint.new_app().run():
        yield
    if stop:
        stop.set()


app = FastAPI(
    title="Kontor", docs_url="/api/docs", openapi_url="/api/openapi.json", lifespan=lifespan
)
app.include_router(auth.router)
app.include_router(users.router)
app.include_router(master_data.persons)
app.include_router(master_data.objects)
app.include_router(master_data.providers)
app.include_router(catalog.router)
app.include_router(areas.router)
app.include_router(contracts.router)
app.include_router(wallos.router)
app.include_router(planning.router)
app.include_router(cancellation.router)
app.include_router(consumption.router)
app.include_router(views.router)
app.include_router(documents.router)
app.include_router(extractions.router)
app.include_router(intake.router)
app.include_router(scans.router)
app.include_router(integrations.router)
app.include_router(payments.router)
app.include_router(banking.router)
app.include_router(tax.router)
app.include_router(optimizations.router)
app.include_router(emergency.router)
app.include_router(tariffs.router)
app.include_router(mcp_tokens.router)
mcp_server.mount(app)


@app.get("/api/health")
def health() -> dict[str, str]:
    return {"status": "ok"}
