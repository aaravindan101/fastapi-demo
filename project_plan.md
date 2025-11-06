# Gmail Email Labeling System - Project Plan

## Overview
A FastAPI-based system that fetches emails from Gmail, analyzes email threads using Anthropic's API, and automatically labels them with one of four categories: `action_needed`, `fyi`, `unimportant`, or `predicted_spam`.

## System Architecture

### Components
1. **Gmail API Integration** - Fetch emails and manage labels
2. **Anthropic API Integration** - Analyze email thread content for categorization
3. **FastAPI Backend** - RESTful API to orchestrate batch email processing
4. **Thread Processing** - Group emails by thread ID and process as units
5. **Label Management** - Create and apply Gmail labels based on analysis

### Core Objects
1. **Email** - Individual email messages from Gmail
2. **User Labels** - Gmail labels with IDs that can be attached to emails
3. **Threads** - Grouped emails sharing the same thread ID

## Technology Stack

### Existing
- FastAPI (backend framework)
- Pydantic (validation)

### New Dependencies
- `google-api-python-client` - Gmail API client
- `google-auth` - Google authentication
- `anthropic` - Anthropic API client

## Label Categories

The system uses 4 concrete label categories (not continuous scoring):

### 1. `action_needed`
**Examples:**
- Tagged tasks/posts
- Required trainings/modules
- TLDR: Requires immediate action from me

### 2. `fyi`
**Examples:**
- Project updates
- Tasks
- TLDR: Immediate, but no action required from me

### 3. `unimportant`
**Examples:**
- Newsletters
- TLDR: Not urgent

### 4. `predicted_spam`
**Examples:**
- Junk
- TLDR: Not relevant to me

## Gmail Label Structure

Labels follow the Gmail API JSON format:

```json
{
  "id": string,
  "name": string,
  "messageListVisibility": enum (MessageListVisibility),
  "labelListVisibility": enum (LabelListVisibility),
  "type": enum (Type),
  "messagesTotal": integer,
  "messagesUnread": integer,
  "threadsTotal": integer,
  "threadsUnread": integer,
  "color": {
    "backgroundColor": string,
    "textColor": string
  }
}
```

## API Schemas (Request/Response Only)

**Note:** No data models or schemas for storage. The system works directly with Gmail API objects and creates objects based on Anthropic analysis results.

### Analysis Result Schema (`app/schemas/analysis.py`)
```python
- thread_id: str
- label_category: str (enum: "action_needed", "fyi", "unimportant", "predicted_spam")
- reasoning: str (explanation for the label)
- confidence: float (optional, 0.0-1.0)
```

### Batch Processing Request (`app/schemas/processing.py`)
```python
- max_results: int (number of emails to fetch, default: 100)
- query: str (optional Gmail search query, default: "is:unread -label:action_needed -label:fyi -label:unimportant -label:predicted_spam")
```

**Default Query:** Fetches only unread emails that don't already have any of the 4 system labels applied. This ensures we skip already-labeled emails.

### Batch Processing Response (`app/schemas/processing.py`)
```python
- processed_count: int
- threads_processed: int
- labels_applied: int
- errors: List[str]
- results: List[AnalysisResult]
```

## API Endpoints

### Processing (`app/api/processing.py`)
```
POST   /api/process/batch              - Process batch of emails (fetch, analyze, label)
```

**Request Body:**
```json
{
  "max_results": 100,
  "query": "is:unread -label:action_needed -label:fyi -label:unimportant -label:predicted_spam"  // optional, this is the default
}
```

**Default Query:** `"is:unread -label:action_needed -label:fyi -label:unimportant -label:predicted_spam"`
- Fetches only unread emails
- Excludes emails that already have any of the 4 system labels
- Ensures we skip already-labeled emails

**Response:**
```json
{
  "processed_count": 50,
  "threads_processed": 30,
  "labels_applied": 30,
  "errors": [],
  "results": [
    {
      "thread_id": "thread123",
      "label_category": "action_needed",
      "reasoning": "..."
    }
  ]
}
```

### Label Management (`app/api/labels.py`)
```
GET    /api/labels/                    - List the 4 system labels (in-memory storage)
```

**Note:** Label management is read-only after initial creation. The 4 system labels are created once and stored in-memory. No create/delete endpoints needed.

## Service Layer

### Gmail Service (`app/services/gmail_service.py`)
**Responsibilities:**
- Authenticate with Gmail API using provided credentials
- Fetch emails (with configurable limit and query)
- Get full email details (including body) - returns Gmail API Message objects
- Create labels in Gmail (only for initial 4 labels)
- Apply/remove labels to/from emails using label IDs
- Get thread details - returns Gmail API objects
- Handle Gmail API errors and rate limiting

**Key Methods:**
```python
- authenticate(credentials: dict) -> Credentials
- fetch_emails(max_results: int = 100, query: str = None) -> List[Message]  # Gmail API Message objects
- get_email_details(message_id: str) -> Message  # Gmail API Message object
- get_thread_emails(thread_id: str) -> List[Message]  # Gmail API Message objects
- create_label(label_data: dict) -> Label  # Gmail API Label object
- apply_label_to_message(message_id: str, label_id: str) -> None
- remove_label_from_message(message_id: str, label_id: str) -> None
- get_thread_labels(thread_id: str) -> List[str]  # Returns label IDs
```

**Note:** Works directly with Gmail API objects (Message, Label, Thread). No Pydantic models for data.

### Anthropic Service (`app/services/anthropic_service.py`)
**Responsibilities:**
- Analyze email thread content for categorization
- Classify thread into one of 4 label categories
- Provide reasoning for classification
- Create analysis result objects based on Anthropic response
- Handle API rate limiting and errors
- Batch processing support

**Key Methods:**
```python
- analyze_thread(thread_emails: List[Message]) -> AnalysisResult  # Creates object from Anthropic response
- batch_analyze_threads(threads: Dict[str, List[Message]]) -> List[AnalysisResult]  # thread_id -> emails mapping
```

**Note:** Takes Gmail API Message objects as input. Creates AnalysisResult objects based on Anthropic API response.

**Analysis Prompt Structure:**
- All emails in thread (subject, sender, body, dates)
- Context: Full conversation history
- Task: Classify into one of 4 categories with reasoning
- Output: JSON with label_category and reasoning

**Example Prompt:**
```
Analyze this email thread and classify it into one of these categories:
- action_needed: Requires immediate action from me (tagged tasks, required trainings)
- fyi: Immediate but no action required (project updates, tasks)
- unimportant: Not urgent (newsletters)
- predicted_spam: Not relevant to me (junk)

Thread emails:
[Full thread content with all messages]

Respond with JSON:
{
  "label_category": "action_needed" | "fyi" | "unimportant" | "predicted_spam",
  "reasoning": "Brief explanation"
}
```

### Thread Service (`app/services/thread_service.py`)
**Responsibilities:**
- Group emails by thread ID (using Gmail API Message objects)
- Identify thread structure (all threads, some threads, no threads)
- Sort emails within thread by date
- Find most recent email in thread
- Check if thread is already labeled (skip if so)
- Remove old system labels from thread
- Apply new label to most recent email only

**Key Methods:**
```python
- group_emails_by_thread(emails: List[Message]) -> Dict[str, List[Message]]  # thread_id -> list of Message objects
- identify_thread_structure(threads: Dict[str, List[Message]]) -> str  # Returns: "all_threads", "some_threads", "no_threads"
- get_most_recent_email(thread_emails: List[Message]) -> Message  # Returns Gmail API Message object
- is_thread_labeled(thread_id: str, system_label_ids: Dict[str, str]) -> bool  # Check if already has system label
- get_system_label_ids(thread_id: str, all_label_ids: List[str], system_label_ids: Dict[str, str]) -> List[str]
- remove_system_labels_from_thread(thread_id: str, label_ids: List[str]) -> None
- apply_label_to_thread(thread_id: str, label_id: str, most_recent_message_id: str) -> None
```

**Note:** Works with Gmail API Message objects directly. No data models. Handles all thread scenarios (all threads, some threads, no threads).

### Label Storage Service (`app/services/label_storage.py`)
**Responsibilities:**
- Store the 4 system labels in-memory (max 4 label objects)
- Initialize labels on first use (create in Gmail if needed)
- Provide label ID lookup by category name
- Prevent duplicate label creation (reuse existing if found)

**Key Methods:**
```python
- initialize_labels() -> Dict[str, str]  # category_name -> label_id mapping
- get_label_id(category: str) -> str  # Returns label ID for category
- ensure_labels_exist() -> Dict[str, str]  # Creates labels in Gmail if missing, stores IDs
```

**Label Storage:**
```python
# In-memory storage (module-level variable)
_system_labels: Dict[str, str] = {}  # category_name -> label_id
# Max 4 entries: "action_needed", "fyi", "unimportant", "predicted_spam"
```

### Processing Service (`app/services/processing_service.py`)
**Responsibilities:**
- Orchestrate the complete processing pipeline
- Coordinate thread grouping, analysis, and labeling
- Filter out already-labeled emails (safety check)
- Create objects based on Anthropic analysis results
- Handle errors and provide status updates

**Key Methods:**
```python
- process_batch(max_results: int, query: str = None) -> BatchProcessingResponse
  # Default query: "is:unread -label:action_needed -label:fyi -label:unimportant -label:predicted_spam"
- filter_labeled_emails(emails: List[Message], system_label_ids: Dict[str, str]) -> List[Message]
- create_analysis_results(anthropic_responses: List[dict], thread_ids: List[str]) -> List[AnalysisResult]
```

## Processing Flow

### Step 1: Fetch Emails (Unlabeled Only)
1. Authenticate with Gmail API
2. Fetch batch of emails using default query: `"is:unread -label:action_needed -label:fyi -label:unimportant -label:predicted_spam"`
   - This query ensures we only get unread emails without any system labels
   - Custom query can override this if provided
3. Get full details for each email (body, headers, etc.)
4. **Skip Check:** For each email, verify it doesn't have any system labels
   - If it has a system label, skip it (shouldn't happen with proper query, but safety check)
   - Continue processing only unlabeled emails

### Step 2: Identify Thread Structure
1. Extract thread IDs from all emails in batch
2. **Thread Identification:**
   - **All are threads:** All emails share thread IDs (multiple emails per thread)
   - **Some are threads:** Some emails share thread IDs, some are standalone
   - **None are threads:** All emails have unique thread IDs (each is standalone)
3. Group emails by `thread_id`:
   - Emails with same `thread_id` → grouped together
   - Emails with unique `thread_id` → each becomes its own "thread" (single email)
4. For each thread group:
   - Sort emails by `received_at` (oldest to newest)
   - Identify most recent email
   - Get current labels on the thread (should be none due to query filter)

### Step 3: Initialize System Labels (In-Memory Storage)
1. Check in-memory label storage for existing label IDs
2. If labels don't exist in memory:
   - Check Gmail for existing labels by name
   - If found, store their IDs in memory (reuse, don't create duplicate)
   - If not found, create them in Gmail:
     - `action_needed`
     - `fyi`
     - `unimportant`
     - `predicted_spam`
   - Store label IDs in-memory (max 4 objects)
3. Use stored label IDs for all operations

### Step 4: Skip Already Labeled & Remove Old Labels
1. For each thread:
   - Check if thread already has any system labels
   - **If already labeled:** Skip this thread entirely (shouldn't happen with query, but safety check)
   - **If not labeled:** Continue processing
   - Check if thread has multiple system labels (count > 1) - edge case
   - If yes, remove all system labels from all emails in thread
   - This ensures only one label per thread

### Step 5: Batch Analysis
1. For each thread (whether multi-email thread or single email):
   - Collect all emails in thread (Gmail API Message objects)
   - **Thread handling:**
     - **Multi-email thread:** Send all emails in thread as context
     - **Single email (no thread):** Send single email as context
   - Send to Anthropic API for analysis
   - Include full conversation context (even if just one email)
2. Receive classification for each thread
3. Create AnalysisResult objects based on Anthropic responses

### Step 6: Apply Labels
1. For each thread:
   - Get the most recent email (Gmail API Message object)
     - **Multi-email thread:** Most recent email in the thread
     - **Single email:** The email itself
   - Get label ID from in-memory label storage based on category
   - Apply the determined label to that email only
   - Label is applied via Gmail API using label ID (no new objects created)

## Configuration

### Environment Variables (`.env`)
```bash
# Gmail API
GMAIL_CREDENTIALS_JSON=<path to credentials JSON or inline JSON>
GMAIL_USER_ID=me  # or specific email address

# Anthropic API
ANTHROPIC_API_KEY=<api key>
ANTHROPIC_MODEL=claude-3-5-sonnet-20241022  # or preferred model

# Application
DEFAULT_MAX_EMAILS=100
ANALYSIS_BATCH_SIZE=10  # threads per batch to Anthropic
DEFAULT_GMAIL_QUERY=is:unread -label:action_needed -label:fyi -label:unimportant -label:predicted_spam
```

### Settings (`app/core/config.py` additions)
```python
gmail_credentials_json: str
gmail_user_id: str = "me"
anthropic_api_key: str
anthropic_model: str = "claude-3-5-sonnet-20241022"
default_max_emails: int = 100
analysis_batch_size: int = 10
default_gmail_query: str = "is:unread -label:action_needed -label:fyi -label:unimportant -label:predicted_spam"
```

## Implementation Phases

### Phase 1: Foundation (Week 1)
1. **Setup Dependencies**
   - Add Gmail API and Anthropic dependencies to `pyproject.toml`
   - Install and verify packages

2. **API Schemas (Request/Response Only)**
   - Analysis result schema (for API responses)
   - Batch processing request/response schemas
   - No data model schemas (work with Gmail API objects directly)

3. **Configuration**
   - Update settings with Gmail and Anthropic config
   - Add environment variable handling

### Phase 2: Gmail Integration (Week 1-2)
1. **Gmail Service**
   - Implement authentication
   - Implement email fetching (returns Gmail API Message objects)
   - Implement email detail retrieval
   - Implement thread email retrieval
   - Implement label creation (with proper JSON structure, only for initial 4)
   - Implement label application/removal (using label IDs)
   - Add error handling and retries

2. **Label Storage Service**
   - Implement in-memory label storage (max 4 labels)
   - Implement label initialization (check Gmail, create if needed, reuse if exists)
   - Implement label ID lookup

3. **Gmail API Routes**
   - Label listing endpoint (read-only, returns in-memory labels)

### Phase 3: Thread Processing (Week 2)
1. **Thread Service**
   - Implement email grouping by thread ID
   - Implement thread identification in batch
   - Implement most recent email detection
   - Implement system label detection
   - Implement label removal from thread
   - Implement label application to most recent email

### Phase 4: Anthropic Integration (Week 2)
1. **Anthropic Service**
   - Design analysis prompt for 4-category classification
   - Implement thread analysis (takes Gmail API Message objects)
   - Implement batch thread analysis
   - Create AnalysisResult objects from Anthropic responses
   - Handle API rate limiting
   - Add error handling

2. **Analysis Integration**
   - Integrate with thread processing
   - Create objects based on Anthropic results
   - Handle analysis errors gracefully

### Phase 5: Processing Pipeline (Week 2-3)
1. **Processing Service**
   - Implement complete processing flow
   - Coordinate all services
   - Initialize in-memory label storage
   - Create objects from Anthropic results
   - Handle errors and provide status

2. **Processing API Routes**
   - Batch processing endpoint
   - Error handling and response formatting
   - Return created analysis result objects

### Phase 6: Testing & Refinement (Week 3)
1. **Unit Tests**
   - Test Gmail service methods (mocked)
   - Test Anthropic service methods (mocked)
   - Test thread service logic
   - Test processing service orchestration

2. **Integration Tests**
   - Test email fetching flow
   - Test thread grouping
   - Test analysis flow
   - Test labeling flow

3. **E2E Tests**
   - Test complete batch processing workflow
   - Test error scenarios
   - Test rate limiting
   - Test label creation and application

## File Structure

```
app/
├── schemas/
│   ├── analysis.py          # AnalysisResult schema (API response only)
│   └── processing.py        # Batch processing request/response schemas
├── services/
│   ├── __init__.py
│   ├── gmail_service.py     # Works with Gmail API objects directly
│   ├── anthropic_service.py # Creates objects from Anthropic responses
│   ├── thread_service.py    # Works with Gmail API Message objects
│   ├── label_storage.py    # In-memory label storage (max 4 labels)
│   └── processing_service.py # Orchestrates pipeline, creates result objects
├── api/
│   ├── processing.py        # Batch processing endpoint
│   └── labels.py            # Read-only label listing
└── core/
    └── config.py (updated)
```

## Key Design Decisions

### 1. No Database or Data Models
- Emails are fetched, processed, and labeled in real-time
- No persistence layer needed
- No Pydantic data models for Email, Thread, or Label
- Work directly with Gmail API objects (Message, Label, Thread)
- Create objects only based on Anthropic analysis results (AnalysisResult)

### 2. Thread-Based Processing
- Emails grouped by thread ID before analysis
- Handles all thread scenarios:
  - **All threads:** All emails share thread IDs
  - **Some threads:** Some emails share thread IDs, some are standalone
  - **No threads:** All emails are standalone (each becomes its own "thread")
- Entire thread context sent to Anthropic (even if single email)
- Only most recent email receives label
- Old system labels removed if multiple exist
- Already-labeled threads are skipped

### 3. Label Management (In-Memory Storage)
- Labels stored in-memory (max 4 label objects)
- Labels created in Gmail via API only on initialization
- If label already exists in Gmail, reuse it (don't create duplicate)
- Labels identified by ID (not name) for reliability
- System ensures 4 required labels exist before processing
- Labels follow exact Gmail API JSON structure
- After initialization: read-only label management (no create/delete)
- Only apply labels using stored label IDs

### 4. Analysis Strategy
- Batch processing only (no individual email analysis)
- Threads identified within batch before analysis
- All emails in thread sent as context
- Concrete classification (one of 4 categories, not continuous)

### 5. Label Application Logic
- Check if thread has multiple system labels
- If count > 1, remove all system labels from thread
- Apply new label to most recent email only
- Label applied via Gmail API using label ID from in-memory storage
- No new label objects created during processing

### 6. Object Creation Strategy
- No data models for Email, Thread, or Label
- Work with Gmail API objects directly (Message, Label, Thread)
- Create objects only from Anthropic analysis results:
  - AnalysisResult objects created from Anthropic API responses
  - These are used for API responses only
- In-memory label storage: simple dict mapping category -> label_id

### 7. Error Handling
- Graceful degradation if Gmail API fails
- Retry logic for rate-limited APIs
- Continue processing other threads if one fails
- Return errors in response for visibility

### 8. Thread Structure Change Handling
- Thread IDs might change or threads might be split/merged by Gmail
- Handle gracefully by treating each email independently if thread_id is missing or changes
- If thread_id is None or empty, treat email as standalone (single-email thread)
- If thread structure changes between fetches, process based on current thread_id state
- No assumptions about thread persistence across batch runs

### 9. Label Name Matching
- Use exact case-sensitive matching when checking for existing labels
- System labels must match exactly: "action_needed", "fyi", "unimportant", "predicted_spam"
- If similar labels exist (e.g., "Action Needed" vs "action_needed"), create new labels with exact names
- Store exact label names in configuration to ensure consistency

## Security Considerations

1. **API Keys**
   - Store credentials in environment variables
   - Never commit credentials to git
   - Use `.env` file (in `.gitignore`)

2. **Gmail Authentication**
   - Support service account or OAuth2
   - Secure credential storage
   - Token refresh handling

3. **Data Privacy**
   - Email content sent to Anthropic API
   - Consider data retention policies
   - Logging should exclude sensitive content

## Future Enhancements

1. **Scheduling**
   - Periodic batch processing (cron-like)
   - Webhook integration for real-time processing

2. **Advanced Features**
   - Custom label categories (beyond 4)
   - Confidence threshold filtering
   - Manual label override capability
   - Processing history/audit log

3. **Performance**
   - Parallel thread processing
   - Caching of label IDs
   - Rate limit optimization

## Dependencies to Add

```toml
dependencies = [
    # ... existing dependencies ...
    "google-api-python-client>=2.100.0",
    "google-auth>=2.23.0",
    "google-auth-oauthlib>=1.1.0",
    "google-auth-httplib2>=0.1.1",
    "anthropic>=0.18.0",
]
```

## Testing Strategy

1. **Unit Tests**
   - Mock Gmail API responses
   - Mock Anthropic API responses
   - Test thread grouping logic
   - Test label removal logic
   - Test processing orchestration

2. **Integration Tests**
   - Test with test Gmail account
   - Test with Anthropic API (use test key)
   - Test thread identification
   - Test label creation and application

3. **E2E Tests**
   - Full batch processing workflow
   - Thread with multiple emails
   - Thread with existing labels
   - Error scenarios
   - Rate limiting scenarios

## Documentation Requirements

1. **API Documentation**
   - FastAPI auto-generated docs (`/docs`)
   - Endpoint descriptions
   - Request/response examples

2. **Setup Guide**
   - Gmail API setup instructions
   - Anthropic API key setup
   - Environment configuration
   - Credential file format

3. **Usage Examples**
   - How to process a batch of emails
   - How to create custom labels
   - Understanding thread processing

## Success Criteria

1. ✅ Successfully fetch emails from Gmail API using query filter
2. ✅ Skip already-labeled emails (query + safety check)
3. ✅ Identify thread structure (all threads, some threads, no threads)
4. ✅ Group emails by thread ID (including single emails as "threads")
5. ✅ Analyze email threads using Anthropic API (handles all thread scenarios)
6. ✅ Classify threads into one of 4 categories
7. ✅ Create labels in Gmail via API (with proper JSON structure)
8. ✅ Apply labels to most recent email in thread
9. ✅ Remove old system labels when multiple exist
10. ✅ Process batches of emails end-to-end
11. ✅ Handle errors gracefully
12. ✅ Provide clear API responses

## Processing Flow Diagram

```
1. POST /api/process/batch
   ↓
2. Fetch emails from Gmail using query:
   "is:unread -label:action_needed -label:fyi -label:unimportant -label:predicted_spam"
   -> Gmail API Message objects (only unlabeled, unread emails)
   ↓
3. Safety check: Filter out any emails that already have system labels
   (shouldn't happen with query, but double-check)
   ↓
4. Group emails by thread_id -> Dict[thread_id, List[Message]]
   - Identify thread structure: all threads, some threads, or no threads
   - Single emails become "threads" with one email
   ↓
5. Initialize in-memory label storage:
   a. Check if labels exist in Gmail (by name)
   b. If found, reuse and store IDs (no duplicate creation)
   c. If not found, create in Gmail and store IDs
   d. Max 4 labels stored: action_needed, fyi, unimportant, predicted_spam
   ↓
6. For each thread:
   a. Check if thread already labeled -> SKIP if yes
   b. Get all emails in thread (sorted by date) -> List[Message]
   c. If multiple system labels exist, remove all (edge case)
   d. Send thread to Anthropic for analysis:
      - Multi-email thread: send all emails as context
      - Single email: send single email as context
   e. Create AnalysisResult object from Anthropic response
   f. Get label ID from in-memory storage
   g. Apply label to most recent email only (using label ID)
   ↓
7. Return processing results (AnalysisResult objects)
```

## Next Steps

1. Review and approve this plan
2. Set up Gmail API credentials
3. Obtain Anthropic API key
4. Begin Phase 1 implementation
5. Test with sample email threads
