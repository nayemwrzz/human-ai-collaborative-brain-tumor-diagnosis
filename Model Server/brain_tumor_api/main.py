"""
Brain Tumor AI Diagnostic API.

FastAPI entrypoint. Routes, inference, schemas, configuration, and model loading
live in separate modules to keep this file focused on application setup.
"""

import logging

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from .model_loader import lifespan
from .routes import router

logging.basicConfig(level=logging.INFO, format="%(asctime)s  %(levelname)s  %(message)s")

app = FastAPI(
    title="Brain Tumor AI Diagnostic API",
    description="Classification (ResNet50) + Segmentation (U-Net) on MRI NIfTI files",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(router)
