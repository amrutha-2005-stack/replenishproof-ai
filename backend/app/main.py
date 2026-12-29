from fastapi import FastAPI

from .api.health import router

app = FastAPI(title="ReplenishProof AI")
app.include_router(router, prefix="/api")
