from typing import Literal

from fastapi import FastAPI
from pydantic import BaseModel

from kowr_api.contractors import router as contractors_router
from kowr_api.demo import router as demo_router
from kowr_api.funding_eligibility import router as eligibility_router
from kowr_api.funding_search import router as funding_router
from kowr_api.parcels import router as parcels_router
from kowr_api.pola import router as pola_router

app = FastAPI(title="KOWR API", version="0.1.0")
app.include_router(demo_router, prefix="/api")
app.include_router(parcels_router, prefix="/api")
app.include_router(funding_router, prefix="/api")
app.include_router(eligibility_router, prefix="/api")
app.include_router(contractors_router, prefix="/api")
app.include_router(pola_router, prefix="/api")


class HealthResponse(BaseModel):
    status: Literal["ok"]


@app.get("/api/health", operation_id="getHealth")
def get_health() -> HealthResponse:
    return HealthResponse(status="ok")
