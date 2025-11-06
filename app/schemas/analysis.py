from pydantic import BaseModel, Field
from typing import Literal


class AnalysisResult(BaseModel):
    """Analysis result from Anthropic API."""

    thread_id: str = Field(..., description="Gmail thread ID")
    label_category: Literal["action_needed", "fyi", "unimportant", "predicted_spam"] = Field(
        ..., description="Label category assigned by analysis"
    )
    reasoning: str = Field(..., description="Explanation for the label assignment")
    confidence: float | None = Field(
        None, ge=0.0, le=1.0, description="Confidence score (optional)"
    )

    model_config = {"json_schema_extra": {"example": {
        "thread_id": "thread123",
        "label_category": "action_needed",
        "reasoning": "Email contains tagged tasks requiring immediate action",
        "confidence": 0.95
    }}}

