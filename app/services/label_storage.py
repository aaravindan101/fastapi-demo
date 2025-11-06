"""In-memory label storage service."""

import logging
from typing import Dict, Optional
from app.core.config import settings
from app.services.gmail_service import gmail_service

logger = logging.getLogger(__name__)

# In-memory storage for system labels (max 4)
_system_labels: Dict[str, str] = {}  # category_name -> label_id


def initialize_labels() -> Dict[str, str]:
    """
    Initialize system labels in Gmail and store IDs in memory.

    Returns:
        Dictionary mapping category name to label ID
    """
    global _system_labels

    # If already initialized, return cached
    if _system_labels:
        return _system_labels

    logger.info("Initializing system labels...")

    # Ensure Gmail service is authenticated
    gmail_service.authenticate()

    # Check for existing labels or create new ones
    for label_name in settings.system_label_names:
        # Check if label already exists (exact case-sensitive match)
        existing_label = gmail_service.get_label_by_name(label_name)

        if existing_label:
            # Reuse existing label
            label_id = existing_label["id"]
            _system_labels[label_name] = label_id
            logger.info(f"Reusing existing label: {label_name} (ID: {label_id})")
        else:
            # Create new label
            label_data = {
                "name": label_name,
                "messageListVisibility": "show",
                "labelListVisibility": "labelShow",
            }
            try:
                new_label = gmail_service.create_label(label_data)
                label_id = new_label["id"]
                _system_labels[label_name] = label_id
                logger.info(f"Created new label: {label_name} (ID: {label_id})")
            except Exception as e:
                logger.error(f"Failed to create label {label_name}: {e}")
                raise

    logger.info(f"Initialized {len(_system_labels)} system labels")
    return _system_labels


def get_label_id(category: str) -> Optional[str]:
    """
    Get label ID for a category.

    Args:
        category: Label category name

    Returns:
        Label ID or None if not found
    """
    if not _system_labels:
        initialize_labels()

    return _system_labels.get(category)


def get_all_labels() -> Dict[str, str]:
    """
    Get all system labels.

    Returns:
        Dictionary mapping category name to label ID
    """
    if not _system_labels:
        initialize_labels()

    return _system_labels.copy()


def reset_labels():
    """Reset in-memory label storage (for testing)."""
    global _system_labels
    _system_labels = {}

