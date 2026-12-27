"""Vercel FastAPI entry point; no credentials or side effects at import time."""
from aegisledger.hosted_api import create_app
app=create_app()
