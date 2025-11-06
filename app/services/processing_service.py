"""Processing service for orchestrating email batch processing."""

import logging
from typing import List
from app.core.config import settings
from app.services.gmail_service import gmail_service
from app.services.label_storage import initialize_labels, get_label_id
from app.services.thread_service import (
    group_emails_by_thread,
    identify_thread_structure,
    get_most_recent_email,
    is_thread_labeled,
    get_system_label_ids,
    remove_system_labels_from_thread,
    apply_label_to_thread,
)
from app.services.anthropic_service import anthropic_service
from app.schemas.processing import BatchProcessingResponse
from app.schemas.analysis import AnalysisResult

logger = logging.getLogger(__name__)


def filter_labeled_emails(emails: List[dict], system_label_ids: dict) -> List[dict]:
    """
    Filter out emails that already have system labels (safety check).

    Args:
        emails: List of Gmail API Message objects
        system_label_ids: Dictionary of category -> label_id

    Returns:
        Filtered list of unlabeled emails
    """
    system_label_id_values = set(system_label_ids.values())
    filtered = []

    for email in emails:
        label_ids = email.get("labelIds", [])
        # Check if email has any system labels
        has_system_label = any(lid in system_label_id_values for lid in label_ids)
        if not has_system_label:
            filtered.append(email)
        else:
            logger.debug(f"Skipping already-labeled email: {email.get('id')}")

    return filtered


def process_batch(
    max_results: int = 100, query: str | None = None
) -> BatchProcessingResponse:
    """
    Process a batch of emails: fetch, analyze, and label.

    Args:
        max_results: Maximum number of emails to fetch
        query: Gmail search query (uses default if None)

    Returns:
        BatchProcessingResponse with processing results
    """
    errors: List[str] = []
    results: List[AnalysisResult] = []
    labels_applied = 0

    try:
        # Step 1: Authenticate and fetch emails
        logger.info("Fetching emails from Gmail...")
        gmail_service.authenticate()
        emails = gmail_service.fetch_emails(
            max_results=max_results, query=query or settings.default_gmail_query
        )
        logger.info(f"Fetched {len(emails)} emails")

        # Step 2: Initialize labels
        logger.info("Initializing system labels...")
        system_label_ids = initialize_labels()

        # Step 3: Safety check - filter already-labeled emails
        emails = filter_labeled_emails(emails, system_label_ids)
        logger.info(f"After filtering, {len(emails)} emails remain")

        # Step 4: Group by thread
        logger.info("Grouping emails by thread...")
        threads = group_emails_by_thread(emails)
        thread_structure = identify_thread_structure(threads)
        logger.info(f"Thread structure: {thread_structure}, {len(threads)} threads")

        # Step 5: Process each thread
        for thread_id, thread_emails in threads.items():
            try:
                # Skip if already labeled
                if is_thread_labeled(thread_id, system_label_ids, gmail_service):
                    logger.debug(f"Skipping already-labeled thread: {thread_id}")
                    continue

                # Get current labels on thread
                thread_label_ids = gmail_service.get_thread_labels(thread_id)
                system_labels_on_thread = get_system_label_ids(
                    thread_id, thread_label_ids, system_label_ids
                )

                # Remove old system labels if multiple exist
                if len(system_labels_on_thread) > 1:
                    logger.info(
                        f"Removing {len(system_labels_on_thread)} system labels from thread {thread_id}"
                    )
                    remove_system_labels_from_thread(
                        thread_id, system_labels_on_thread, gmail_service
                    )

                # Sort emails by date (oldest to newest)
                sorted_emails = sorted(
                    thread_emails,
                    key=lambda msg: int(msg.get("internalDate", 0)),
                )

                # Analyze thread
                logger.debug(f"Analyzing thread {thread_id}...")
                analysis_result = anthropic_service.analyze_thread(
                    sorted_emails, thread_id
                )
                results.append(analysis_result)

                # Get label ID for category
                label_id = get_label_id(analysis_result.label_category)
                if not label_id:
                    error_msg = f"Label ID not found for category: {analysis_result.label_category}"
                    logger.error(error_msg)
                    errors.append(error_msg)
                    continue

                # Get most recent email
                most_recent_email = get_most_recent_email(sorted_emails)
                most_recent_message_id = most_recent_email["id"]

                # Apply label to most recent email
                apply_label_to_thread(
                    thread_id, label_id, most_recent_message_id, gmail_service
                )
                labels_applied += 1
                logger.info(
                    f"Applied label {analysis_result.label_category} to thread {thread_id}"
                )

            except Exception as e:
                error_msg = f"Error processing thread {thread_id}: {str(e)}"
                logger.error(error_msg)
                errors.append(error_msg)
                # Add error result
                results.append(
                    AnalysisResult(
                        thread_id=thread_id,
                        label_category="unimportant",
                        reasoning=f"Processing error: {str(e)}"
                    )
                )
                continue

        return BatchProcessingResponse(
            processed_count=len(emails),
            threads_processed=len(threads),
            labels_applied=labels_applied,
            errors=errors,
            results=results,
        )

    except Exception as e:
        error_msg = f"Batch processing failed: {str(e)}"
        logger.error(error_msg)
        errors.append(error_msg)
        return BatchProcessingResponse(
            processed_count=0,
            threads_processed=0,
            labels_applied=0,
            errors=errors,
            results=results,
        )

