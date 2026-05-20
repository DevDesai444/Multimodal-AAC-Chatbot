"""FastAPI app for the multimodal AAC chatbot.

Wraps pipeline.orchestrator + pipeline.data_loader + pipeline.ingest
behind a JSON REST surface so a Vite/React frontend can drive the same
pipeline that the Streamlit demo used.

CORS allows the two frontend dev origins (Vite default 5173, Next 3000).
All routers mount under /api.
"""
from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.api.routes import chat, cues, folders, health, priors

app = FastAPI(title="Multimodal AAC Chatbot API", version="0.1.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://localhost:3000"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(health.router, prefix="/api")
app.include_router(folders.router, prefix="/api")
app.include_router(chat.router, prefix="/api")
app.include_router(priors.router, prefix="/api")
app.include_router(cues.router, prefix="/ws")
