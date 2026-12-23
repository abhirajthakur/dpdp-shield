"""Health check routes."""

from fastapi import APIRouter

router = APIRouter()


@router.get("/health")
def health():
    """Return OK so the app and load balancer can verify the server is up."""
    return {"status": "ok"}
