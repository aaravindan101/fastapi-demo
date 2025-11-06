from pydantic import BaseModel, Field
from typing import List
from app.schemas.analysis import AnalysisResult


class BatchProcessingRequest(BaseModel):
    """Request schema for batch email processing."""

    max_results: int = Field(
        default=100, ge=1, le=500, description="Maximum number of emails to fetch"
    )
    query: str | None = Field(
        default=None,
        description="Gmail search query. Default: excludes already-labeled emails"
    )

    model_config = {"json_schema_extra": {"example": {
        "max_results": 100,
        "query": "is:unread -label:action_needed -label:fyi -label:unimportant -label:predicted_spam"
    }}}


class BatchProcessingResponse(BaseModel):
    """Response schema for batch email processing."""

    processed_count: int = Field(..., description="Number of emails processed")
    threads_processed: int = Field(..., description="Number of threads processed")
    labels_applied: int = Field(..., description="Number of labels applied")
    errors: List[str] = Field(default_factory=list, description="List of errors encountered")
    results: List[AnalysisResult] = Field(
        default_factory=list, description="Analysis results for each thread"
    )

    model_config = {"json_schema_extra": {"example": {
        "processed_count": 50,
        "threads_processed": 30,
        "labels_applied": 30,
        "errors": [],
        "results": [
            {
                "thread_id": "thread123",
                "label_category": "action_needed",
                "reasoning": "Email contains tagged tasks",
                "confidence": 0.95
            }
        ]
    }}}

