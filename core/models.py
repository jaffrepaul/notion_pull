"""Data models for Notion PII Pipeline."""

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Any
from datetime import datetime


@dataclass
class GoogleDocContent:
    """Represents content from a Google Doc."""
    doc_id: str
    doc_url: str
    title: str
    content: str
    fetched_at: datetime = field(default_factory=datetime.now)
    error: Optional[str] = None


@dataclass
class NotionPage:
    """Represents a Notion page with all its content."""
    page_id: str
    url: str
    title: str
    properties: Dict[str, Any]
    content_blocks: List[Dict[str, Any]]
    plain_text_content: str
    google_docs: List[GoogleDocContent] = field(default_factory=list)
    created_time: Optional[str] = None
    last_edited_time: Optional[str] = None
    # Internal field for storing Google Doc URLs before fetching
    _google_docs_urls: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for JSON serialization."""
        return {
            'page_id': self.page_id,
            'url': self.url,
            'title': self.title,
            'properties': self.properties,
            'content_blocks': self.content_blocks,
            'plain_text_content': self.plain_text_content,
            'google_docs': [
                {
                    'doc_id': doc.doc_id,
                    'doc_url': doc.doc_url,
                    'title': doc.title,
                    'content': doc.content,
                    'fetched_at': doc.fetched_at.isoformat(),
                    'error': doc.error
                }
                for doc in self.google_docs
            ],
            'created_time': self.created_time,
            'last_edited_time': self.last_edited_time
        }


@dataclass
class PIIDetection:
    """Represents a detected PII entity."""
    entity_type: str  # PERSON, EMAIL_ADDRESS, PHONE_NUMBER, etc.
    text: str  # The actual PII text found
    start: int  # Character position in text
    end: int  # Character position in text
    confidence: float  # Confidence score (0-1)
    context: str = ""  # Surrounding text for context
    location: str = ""  # Where it was found (e.g., "page_title", "property:Name", "content")

    def __repr__(self):
        return f"PIIDetection(type={self.entity_type}, text='{self.text}', confidence={self.confidence:.2f})"


@dataclass
class SanitizedPage:
    """Represents a sanitized Notion page."""
    page_id: str
    url: str
    title: str
    sanitized_title: str
    properties: Dict[str, Any]
    sanitized_properties: Dict[str, Any]
    content: str
    sanitized_content: str
    google_docs: List[Dict[str, str]]  # List of sanitized Google Docs
    detections: List[PIIDetection]
    pii_count: int
    sanitized_at: datetime = field(default_factory=datetime.now)

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for JSON serialization."""
        return {
            'page_id': self.page_id,
            'url': self.url,
            'title': self.title,
            'sanitized_title': self.sanitized_title,
            'properties': self.properties,
            'sanitized_properties': self.sanitized_properties,
            'content': self.content,
            'sanitized_content': self.sanitized_content,
            'google_docs': self.google_docs,
            'detections': [
                {
                    'entity_type': d.entity_type,
                    'text': d.text,
                    'start': d.start,
                    'end': d.end,
                    'confidence': d.confidence,
                    'context': d.context,
                    'location': d.location
                }
                for d in self.detections
            ],
            'pii_count': self.pii_count,
            'sanitized_at': self.sanitized_at.isoformat()
        }


@dataclass
class PIIMapping:
    """Maps original PII values to their placeholders."""
    placeholder: str  # e.g., [PERSON_1], [EMAIL_1]
    entity_type: str
    original_value: str
    occurrences: int = 1

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for JSON serialization."""
        return {
            'placeholder': self.placeholder,
            'entity_type': self.entity_type,
            'original_value': self.original_value,
            'occurrences': self.occurrences
        }


@dataclass
class SanitizationReport:
    """Summary report of the sanitization process."""
    total_pages: int
    total_pii_detected: int
    pii_by_type: Dict[str, int]
    pages_with_pii: int
    sanitized_at: datetime = field(default_factory=datetime.now)

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for JSON serialization."""
        return {
            'total_pages': self.total_pages,
            'total_pii_detected': self.total_pii_detected,
            'pii_by_type': self.pii_by_type,
            'pages_with_pii': self.pages_with_pii,
            'sanitized_at': self.sanitized_at.isoformat()
        }
