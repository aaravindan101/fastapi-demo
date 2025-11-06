"""Gmail API service for fetching emails and managing labels."""

import json
import logging
from typing import List, Optional
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

from app.core.config import settings

logger = logging.getLogger(__name__)

# Gmail API scopes
SCOPES = ["https://www.googleapis.com/auth/gmail.modify"]


class GmailService:
    """Service for interacting with Gmail API."""

    def __init__(self):
        """Initialize Gmail service with credentials."""
        self.service = None
        self.credentials = None

    def authenticate(self) -> Credentials:
        """
        Authenticate with Gmail API using credentials.

        Returns:
            Credentials object for Gmail API

        Raises:
            ValueError: If credentials are invalid
        """
        try:
            # Try to load credentials from JSON string or file path
            if settings.gmail_credentials_json:
                try:
                    # Try parsing as JSON string first
                    creds_data = json.loads(settings.gmail_credentials_json)
                    # If it's a service account or OAuth client config
                    if "installed" in creds_data or "web" in creds_data:
                        flow = InstalledAppFlow.from_client_config(
                            creds_data, SCOPES
                        )
                        self.credentials = flow.run_local_server(port=0)
                    else:
                        # Service account or other credential type
                        from google.oauth2 import service_account
                        self.credentials = service_account.Credentials.from_service_account_info(
                            creds_data, scopes=SCOPES
                        )
                except json.JSONDecodeError:
                    # Assume it's a file path
                    with open(settings.gmail_credentials_json, "r") as f:
                        creds_data = json.load(f)
                    if "installed" in creds_data or "web" in creds_data:
                        flow = InstalledAppFlow.from_client_config(
                            creds_data, SCOPES
                        )
                        self.credentials = flow.run_local_server(port=0)
                    else:
                        from google.oauth2 import service_account
                        self.credentials = service_account.Credentials.from_service_account_file(
                            settings.gmail_credentials_json, scopes=SCOPES
                        )

                # Build service
                self.service = build("gmail", "v1", credentials=self.credentials)
                return self.credentials
            else:
                raise ValueError("Gmail credentials not provided")
        except Exception as e:
            logger.error(f"Gmail authentication failed: {e}")
            raise ValueError(f"Gmail authentication failed: {e}")

    def _ensure_authenticated(self):
        """Ensure service is authenticated."""
        if not self.service:
            self.authenticate()

    def fetch_emails(
        self, max_results: int = 100, query: str | None = None
    ) -> List[dict]:
        """
        Fetch emails from Gmail.

        Args:
            max_results: Maximum number of emails to fetch
            query: Gmail search query

        Returns:
            List of Gmail API Message objects (simplified format)
        """
        self._ensure_authenticated()

        try:
            # Use default query if not provided
            if query is None:
                query = settings.default_gmail_query

            # Fetch message list
            results = (
                self.service.users()
                .messages()
                .list(userId=settings.gmail_user_id, q=query, maxResults=max_results)
                .execute()
            )

            messages = results.get("messages", [])
            logger.info(f"Fetched {len(messages)} message IDs from Gmail")

            # Get full message details
            email_list = []
            for msg in messages:
                try:
                    email = self.get_email_details(msg["id"])
                    if email:
                        email_list.append(email)
                except Exception as e:
                    logger.warning(f"Failed to get details for message {msg['id']}: {e}")
                    continue

            return email_list
        except HttpError as error:
            logger.error(f"Gmail API error: {error}")
            raise

    def get_email_details(self, message_id: str) -> dict | None:
        """
        Get full email details including body.

        Args:
            message_id: Gmail message ID

        Returns:
            Gmail API Message object with full details
        """
        self._ensure_authenticated()

        try:
            message = (
                self.service.users()
                .messages()
                .get(userId=settings.gmail_user_id, id=message_id, format="full")
                .execute()
            )
            return message
        except HttpError as error:
            logger.error(f"Failed to get email details for {message_id}: {error}")
            return None

    def get_thread_emails(self, thread_id: str) -> List[dict]:
        """
        Get all emails in a thread.

        Args:
            thread_id: Gmail thread ID

        Returns:
            List of Gmail API Message objects in the thread
        """
        self._ensure_authenticated()

        try:
            thread = (
                self.service.users()
                .threads()
                .get(userId=settings.gmail_user_id, id=thread_id, format="full")
                .execute()
            )
            return thread.get("messages", [])
        except HttpError as error:
            logger.error(f"Failed to get thread emails for {thread_id}: {error}")
            return []

    def create_label(self, label_data: dict) -> dict:
        """
        Create a label in Gmail.

        Args:
            label_data: Label data following Gmail API format

        Returns:
            Created Gmail API Label object
        """
        self._ensure_authenticated()

        try:
            label = (
                self.service.users()
                .labels()
                .create(userId=settings.gmail_user_id, body=label_data)
                .execute()
            )
            logger.info(f"Created label: {label.get('name')} (ID: {label.get('id')})")
            return label
        except HttpError as error:
            logger.error(f"Failed to create label: {error}")
            raise

    def list_labels(self) -> List[dict]:
        """
        List all labels in Gmail.

        Returns:
            List of Gmail API Label objects
        """
        self._ensure_authenticated()

        try:
            results = (
                self.service.users()
                .labels()
                .list(userId=settings.gmail_user_id)
                .execute()
            )
            return results.get("labels", [])
        except HttpError as error:
            logger.error(f"Failed to list labels: {error}")
            return []

    def get_label_by_name(self, name: str) -> dict | None:
        """
        Get label by exact name (case-sensitive).

        Args:
            name: Exact label name

        Returns:
            Gmail API Label object or None if not found
        """
        labels = self.list_labels()
        for label in labels:
            if label.get("name") == name:  # Exact case-sensitive match
                return label
        return None

    def apply_label_to_message(self, message_id: str, label_id: str) -> None:
        """
        Apply a label to a message.

        Args:
            message_id: Gmail message ID
            label_id: Gmail label ID
        """
        self._ensure_authenticated()

        try:
            self.service.users().messages().modify(
                userId=settings.gmail_user_id,
                id=message_id,
                body={"addLabelIds": [label_id]},
            ).execute()
            logger.debug(f"Applied label {label_id} to message {message_id}")
        except HttpError as error:
            logger.error(f"Failed to apply label to message: {error}")
            raise

    def remove_label_from_message(self, message_id: str, label_id: str) -> None:
        """
        Remove a label from a message.

        Args:
            message_id: Gmail message ID
            label_id: Gmail label ID
        """
        self._ensure_authenticated()

        try:
            self.service.users().messages().modify(
                userId=settings.gmail_user_id,
                id=message_id,
                body={"removeLabelIds": [label_id]},
            ).execute()
            logger.debug(f"Removed label {label_id} from message {message_id}")
        except HttpError as error:
            logger.error(f"Failed to remove label from message: {error}")
            raise

    def get_thread_labels(self, thread_id: str) -> List[str]:
        """
        Get all label IDs on a thread.

        Args:
            thread_id: Gmail thread ID

        Returns:
            List of label IDs
        """
        self._ensure_authenticated()

        try:
            thread = (
                self.service.users()
                .threads()
                .get(userId=settings.gmail_user_id, id=thread_id)
                .execute()
            )
            # Get labels from the most recent message
            messages = thread.get("messages", [])
            if messages:
                # Get labels from the last message (most recent)
                last_message = messages[-1]
                return last_message.get("labelIds", [])
            return []
        except HttpError as error:
            logger.error(f"Failed to get thread labels: {error}")
            return []


# Global instance
gmail_service = GmailService()

