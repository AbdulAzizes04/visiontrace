import os

# PyTorch 2.1 backwards-compatibility shim for transformers pytree registration
try:
    import torch.utils._pytree as _pytree
    if not hasattr(_pytree, "register_pytree_node") and hasattr(_pytree, "_register_pytree_node"):
        _pytree.register_pytree_node = lambda cls, f, u, serialized_type_name=None: _pytree._register_pytree_node(cls, f, u)
except Exception:
    pass

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from app.core.config import settings
from app.api.v1.api import api_router
from app.db.session import engine, Base, SessionLocal
from app.db.migrations import run_safe_migrations
from app.models.entities import User
from app.core.security import get_password_hash

app = FastAPI(
    title=settings.PROJECT_NAME,
    version=settings.VERSION,
    description="VisionTrace AI — Suspect Detection, Gait Analysis and Video Investigation API",
    openapi_url=f"{settings.API_V1_STR}/openapi.json",
    docs_url="/docs",
    redoc_url="/redoc"
)

# CORS
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # Allows all origins for local prototype development
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Static file mount for evidence frames, crops, and reports
app.mount("/storage", StaticFiles(directory=settings.STORAGE_DIR), name="storage")

outputs_dir = os.path.join(settings.BASE_DIR, "outputs")
os.makedirs(outputs_dir, exist_ok=True)
app.mount("/outputs", StaticFiles(directory=outputs_dir), name="outputs")

sample_dir = os.path.join(settings.BASE_DIR, "sample_inputs")
if os.path.exists(sample_dir):
    app.mount("/sample_inputs", StaticFiles(directory=sample_dir), name="sample_inputs")

# Include API router
app.include_router(api_router, prefix=settings.API_V1_STR)

@app.on_event("startup")
def startup_db_and_seed():
    # Create all tables and apply safe additive migrations for existing DBs
    Base.metadata.create_all(bind=engine)
    run_safe_migrations(engine)
    
    # Seed default users
    db = SessionLocal()
    try:
        admin_user = db.query(User).filter(User.username == "admin").first()
        if not admin_user:
            admin_user = User(
                username="admin",
                email="admin@visiontrace.ai",
                hashed_password=get_password_hash("admin123"),
                full_name="Chief Inspector Admin",
                role="admin"
            )
            db.add(admin_user)

        inv_user = db.query(User).filter(User.username == "investigator").first()
        if not inv_user:
            inv_user = User(
                username="investigator",
                email="investigator@visiontrace.ai",
                hashed_password=get_password_hash("investigator123"),
                full_name="Detective Miller",
                role="investigator"
            )
            db.add(inv_user)

        db.commit()
    finally:
        db.close()

@app.get("/")
def root():
    return {
        "message": "VisionTrace AI API is operational",
        "docs": "/docs",
        "version": settings.VERSION,
        "disclaimer": "All suspect identification outputs require human verification."
    }
