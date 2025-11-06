"""Anthropic API service for email thread analysis."""

import json
import logging
from typing import Dict, List
import anthropic
from app.core.config import settings
from app.schemas.analysis import AnalysisResult

logger = logging.getLogger(__name__)


class AnthropicService:
    """Service for analyzing emails using Anthropic API."""

    def __init__(self):
        """Initialize Anthropic service."""
        if not settings.anthropic_api_key:
            logger.warning("Anthropic API key not provided")
        self.client = anthropic.Anthropic(api_key=settings.anthropic_api_key) if settings.anthropic_api_key else None

    def _extract_email_content(self, message: dict) -> str:
        """
        Extract text content from Gmail message.

        Args:
            message: Gmail API Message object

        Returns:
            Extracted text content
        """
        payload = message.get("payload", {})
        parts = payload.get("parts", [])

        # Try to get snippet first (quick preview)
        snippet = message.get("snippet", "")

        # Extract body text
        body_text = ""
        if not parts:
            # Simple message without parts
            body_data = payload.get("body", {}).get("data", "")
            if body_data:
                import base64
                try:
                    body_text = base64.urlsafe_b64decode(body_data).decode("utf-8")
                except:
                    pass
        else:
            # Multipart message
            for part in parts:
                if part.get("mimeType") == "text/plain":
                    body_data = part.get("body", {}).get("data", "")
                    if body_data:
                        import base64
                        try:
                            body_text = base64.urlsafe_b64decode(body_data).decode("utf-8")
                            break
                        except:
                            pass

        # Get headers
        headers = payload.get("headers", [])
        subject = next((h["value"] for h in headers if h["name"].lower() == "subject"), "")
        sender = next((h["value"] for h in headers if h["name"].lower() == "from"), "")
        date = next((h["value"] for h in headers if h["name"].lower() == "date"), "")

        # Combine into readable format
        content = f"Subject: {subject}\nFrom: {sender}\nDate: {date}\n\n{body_text or snippet}"
        return content

    def analyze_thread(self, thread_emails: List[dict], thread_id: str) -> AnalysisResult:
        """
        Analyze a thread and classify it into one of 4 categories.

        Args:
            thread_emails: List of Gmail API Message objects in the thread
            thread_id: Gmail thread ID

        Returns:
            AnalysisResult object
        """
        if not self.client:
            raise ValueError("Anthropic API key not configured")

        # Extract content from all emails in thread
        thread_content = []
        for email in thread_emails:
            content = self._extract_email_content(email)
            thread_content.append(content)

        # Combine into full thread context
        full_context = "\n\n---\n\n".join(thread_content)

        # Create analysis prompt
        prompt = f"""Analyze this email thread and classify it into one of these categories:
- action_needed: Requires immediate action from me (tagged tasks, required trainings/modules, TLDR: requires immediate action from me)
- fyi: Immediate but no action required (project updates, tasks, TLDR: immediate, but no action required from me)
- unimportant: Not urgent (newsletters, TLDR: not urgent)
- predicted_spam: Not relevant to me (junk, TLDR: not relevant to me)

Email Thread:
{full_context}

Respond with ONLY a valid JSON object in this exact format:
{{
  "label_category": "action_needed" | "fyi" | "unimportant" | "predicted_spam",
  "reasoning": "Brief explanation for your classification"
}}"""

        try:
            # Call Anthropic API
            message = self.client.messages.create(
                model=settings.anthropic_model,
                max_tokens=1024,
                messages=[
                    {
                        "role": "user",
                        "content": prompt
                    }
                ]
            )

            # Extract response
            response_text = message.content[0].text

            # Parse JSON response
            # Try to extract JSON from response (in case there's extra text)
            try:
                # Find JSON object in response
                start_idx = response_text.find("{")
                end_idx = response_text.rfind("}") + 1
                if start_idx >= 0 and end_idx > start_idx:
                    json_str = response_text[start_idx:end_idx]
                    result = json.loads(json_str)
                else:
                    raise ValueError("No JSON found in response")
            except json.JSONDecodeError:
                logger.error(f"Failed to parse Anthropic response: {response_text}")
                # Fallback: try to extract category from text
                result = {
                    "label_category": "unimportant",  # Safe default
                    "reasoning": f"Failed to parse response: {response_text[:100]}"
                }

            # Validate category
            valid_categories = ["action_needed", "fyi", "unimportant", "predicted_spam"]
            if result.get("label_category") not in valid_categories:
                logger.warning(f"Invalid category from Anthropic: {result.get('label_category')}")
                result["label_category"] = "unimportant"  # Safe default

            return AnalysisResult(
                thread_id=thread_id,
                label_category=result["label_category"],
                reasoning=result.get("reasoning", "No reasoning provided")
            )

        except Exception as e:
            logger.error(f"Anthropic API error for thread {thread_id}: {e}")
            # Return safe default
            return AnalysisResult(
                thread_id=thread_id,
                label_category="unimportant",
                reasoning=f"Analysis failed: {str(e)}"
            )

    def batch_analyze_threads(
        self, threads: Dict[str, List[dict]]
    ) -> List[AnalysisResult]:
        """
        Analyze multiple threads in batch.

        Args:
            threads: Dictionary mapping thread_id to list of Message objects

        Returns:
            List of AnalysisResult objects
        """
        results = []
        for thread_id, thread_emails in threads.items():
            try:
                result = self.analyze_thread(thread_emails, thread_id)
                results.append(result)
            except Exception as e:
                logger.error(f"Failed to analyze thread {thread_id}: {e}")
                # Add error result
                results.append(
                    AnalysisResult(
                        thread_id=thread_id,
                        label_category="unimportant",
                        reasoning=f"Analysis error: {str(e)}"
                    )
                )
        return results


# Global instance
anthropic_service = AnthropicService()

