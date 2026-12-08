from fastapi import FastAPI

app = FastAPI(
    title="Forsat API",
    description="پلتفرم جامع سفارش و ارائه خدمات",
    version="0.1.0",
)


@app.get("/health", tags=["system"])
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/api/v1/status", tags=["system"])
def api_status() -> dict[str, str]:
    return {"service": "forsat-api", "version": "0.1.0"}


@app.get("/api/v1/categories", tags=["catalog"])
def list_categories() -> dict[str, list]:
    # The database-backed category catalog will be connected in the next step.
    return {"items": []}
