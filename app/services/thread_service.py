"""Thread processing service for grouping and managing email threads."""

import logging
from typing import Dict, List, Optional
from datetime import datetime
from app.services.label_storage import get_all_labels

logger = logging.getLogger(__name__)


def group_emails_by_thread(emails: List[dict]) -> Dict[str, List[dict]]:
    """
    Group emails by thread ID.

    Handles edge cases:
    - Emails without thread_id are treated as standalone (single-email threads)
    - Thread IDs that are None or empty are treated as unique

    Args:
        emails: List of Gmail API Message objects

    Returns:
        Dictionary mapping thread_id to list of Message objects
    """
    threads: Dict[str, List[dict]] = {}

    for email in emails:
        # Get thread ID from email
        thread_id = email.get("threadId")

        # Handle missing or empty thread_id
        if not thread_id:
            # Treat as standalone email with unique thread_id
            # Use message ID as thread ID for standalone emails
            thread_id = f"standalone_{email.get('id', 'unknown')}"

        if thread_id not in threads:
            threads[thread_id] = []

        threads[thread_id].append(email)

    logger.info(f"Grouped {len(emails)} emails into {len(threads)} threads")
    return threads


def identify_thread_structure(threads: Dict[str, List[dict]]) -> str:
    """
    Identify the thread structure in a batch.

    Args:
        threads: Dictionary of thread_id to list of emails

    Returns:
        "all_threads", "some_threads", or "no_threads"
    """
    total_threads = len(threads)
    multi_email_threads = sum(1 for emails in threads.values() if len(emails) > 1)
    single_email_threads = total_threads - multi_email_threads

    if multi_email_threads == total_threads:
        return "all_threads"
    elif multi_email_threads == 0:
        return "no_threads"
    else:
        return "some_threads"


def get_most_recent_email(thread_emails: List[dict]) -> dict:
    """
    Get the most recent email in a thread.

    Args:
        thread_emails: List of Gmail API Message objects

    Returns:
        Most recent Message object
    """
    if not thread_emails:
        raise ValueError("Thread has no emails")

    if len(thread_emails) == 1:
        return thread_emails[0]

    # Sort by internalDate (timestamp)
    sorted_emails = sorted(
        thread_emails,
        key=lambda msg: int(msg.get("internalDate", 0)),
        reverse=True,
    )

    # If timestamps are equal, use message ID as tie-breaker
    most_recent = sorted_emails[0]
    for email in sorted_emails[1:]:
        if int(email.get("internalDate", 0)) == int(most_recent.get("internalDate", 0)):
            # Use message ID comparison for tie-breaking
            if email.get("id", "") > most_recent.get("id", ""):
                most_recent = email

    return most_recent


def is_thread_labeled(
    thread_id: str, system_label_ids: Dict[str, str], gmail_service
) -> bool:
    """
    Check if a thread already has any system labels.

    Args:
        thread_id: Gmail thread ID
        system_label_ids: Dictionary of category -> label_id
        gmail_service: GmailService instance

    Returns:
        True if thread has any system label, False otherwise
    """
    try:
        thread_label_ids = gmail_service.get_thread_labels(thread_id)
        system_label_id_values = set(system_label_ids.values())

        # Check if any thread labels are system labels
        for label_id in thread_label_ids:
            if label_id in system_label_id_values:
                return True

        return False
    except Exception as e:
        logger.warning(f"Failed to check if thread {thread_id} is labeled: {e}")
        return False


def get_system_label_ids(
    thread_id: str, all_label_ids: List[str], system_label_ids: Dict[str, str]
) -> List[str]:
    """
    Get system label IDs that are present on a thread.

    Args:
        thread_id: Gmail thread ID
        all_label_ids: All label IDs on the thread
        system_label_ids: Dictionary of category -> label_id

    Returns:
        List of system label IDs found on the thread
    """
    system_label_id_values = set(system_label_ids.values())
    return [lid for lid in all_label_ids if lid in system_label_id_values]


def remove_system_labels_from_thread(
    thread_id: str, label_ids: List[str], gmail_service
) -> None:
    """
    Remove system labels from all emails in a thread.

    Args:
        thread_id: Gmail thread ID
        label_ids: List of label IDs to remove
        gmail_service: GmailService instance
    """
    try:
        # Get all emails in thread
        thread_emails = gmail_service.get_thread_emails(thread_id)

        # Remove labels from each email
        for email in thread_emails:
            message_id = email["id"]
            for label_id in label_ids:
                try:
                    gmail_service.remove_label_from_message(message_id, label_id)
                except Exception as e:
                    logger.warning(
                        f"Failed to remove label {label_id} from message {message_id}: {e}"
                    )

        logger.info(f"Removed {len(label_ids)} system labels from thread {thread_id}")
    except Exception as e:
        logger.error(f"Failed to remove labels from thread {thread_id}: {e}")
        raise


def apply_label_to_thread(
    thread_id: str, label_id: str, most_recent_message_id: str, gmail_service
) -> None:
    """
    Apply a label to the most recent email in a thread.

    Args:
        thread_id: Gmail thread ID
        label_id: Gmail label ID to apply
        most_recent_message_id: Message ID of the most recent email
        gmail_service: GmailService instance
    """
    try:
        gmail_service.apply_label_to_message(most_recent_message_id, label_id)
        logger.info(f"Applied label {label_id} to message {most_recent_message_id} in thread {thread_id}")
    except Exception as e:
        logger.error(f"Failed to apply label to thread {thread_id}: {e}")
        raise

