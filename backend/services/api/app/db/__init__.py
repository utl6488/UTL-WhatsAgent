"""Database engine + session-factory wiring for the FastAPI app."""

from app.db.engine import get_session_factory

__all__ = ["get_session_factory"]
