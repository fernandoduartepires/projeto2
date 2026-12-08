import os
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from controllers.produto_controller import router as produto_router
from models.produto_model import init_db, DB_TYPE, DB_DIAGNOSTIC

app = FastAPI(title="Catálogo de Produtos - Tags Automáticas e Tabela de Dispersão")

# Configure CORS
origins = [
    "http://127.0.0.1:5500",
    "http://localhost:5500",
    "http://127.0.0.1:8000",
    "http://localhost:8000",
    "*",
]

app.add_middleware(
    CORSMiddleware,
    allow_origins=origins,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.on_event("startup")
def on_startup():
    init_db()


app.include_router(produto_router, prefix="/api")


@app.get("/")
def read_root():
    return {
        "message": "Product Catalog Tagging API is running",
        "version": "1.0",
        "database_mode": DB_TYPE,
        "database_diagnostic": DB_DIAGNOSTIC,
        "gemini_key_configured": bool(os.environ.get("GEMINI_API_KEY", "").strip()),
    }
