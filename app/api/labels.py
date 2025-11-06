"""API routes for label management (read-only)."""

from fastapi import APIRouter, status
from typing import Dict
from app.services.label_storage import get_all_labels

router = APIRouter(prefix="/api/labels", tags=["labels"])


@router.get("/", status_code=status.HTTP_200_OK)
async def list_labels() -> Dict[str, str]:
    """
    List all system labels (read-only).

    Returns the 4 system labels stored in-memory with their IDs.
    """
    labels = get_all_labels()
    return labels

