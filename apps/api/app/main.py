from __future__ import annotations

from fastapi import FastAPI

from app.routers.content import router as content_router


app = FastAPI(title="Personalized Investment Content Reco (MVP)")
app.include_router(content_router)

