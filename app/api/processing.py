"""API routes for email batch processing."""

from fastapi import APIRouter, HTTPException, status
from app.schemas.processing import BatchProcessingRequest, BatchProcessingResponse
from app.services.processing_service import process_batch

router = APIRouter(prefix="/api/process", tags=["processing"])


@router.post("/batch", response_model=BatchProcessingResponse, status_code=status.HTTP_200_OK)
async def process_email_batch(request: BatchProcessingRequest) -> BatchProcessingResponse:
    """
    Process a batch of emails: fetch, analyze, and label.

    - Fetches unread, unlabeled emails from Gmail
    - Groups emails by thread ID
    - Analyzes threads using Anthropic API
    - Applies appropriate labels to most recent email in each thread
    """
    try:
        result = process_batch(
            max_results=request.max_results,
            query=request.query
        )
        return result
    except Exception as e:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Batch processing failed: {str(e)}"
        )

