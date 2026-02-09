"""Tests for data serialization round-trip."""

import pytest
from datetime import datetime


class TestDataModelsRoundTrip:
    """Test that models can be serialized and deserialized correctly."""

    def test_pii_detection_roundtrip(self):
        """Test PIIDetection serialization round-trip."""
        from core.models import PIIDetection

        original = PIIDetection(
            entity_type="PERSON",
            text="John Smith",
            start=0,
            end=10,
            confidence=0.95,
            context="Hello John Smith, welcome",
            location="content"
        )

        # There's no to_dict on PIIDetection, but we can test the repr
        assert "John Smith" in str(original)
        assert "PERSON" in str(original)
        assert "0.95" in str(original)

    def test_pii_mapping_to_dict(self):
        """Test PIIMapping serialization."""
        from core.models import PIIMapping

        original = PIIMapping(
            placeholder="[PERSON_1]",
            entity_type="PERSON",
            original_value="John Smith",
            occurrences=3
        )

        serialized = original.to_dict()

        assert serialized['placeholder'] == "[PERSON_1]"
        assert serialized['entity_type'] == "PERSON"
        assert serialized['original_value'] == "John Smith"
        assert serialized['occurrences'] == 3

    def test_notion_page_to_dict(self):
        """Test NotionPage serialization."""
        from core.models import NotionPage, GoogleDocContent

        google_doc = GoogleDocContent(
            doc_id="doc-123",
            doc_url="https://docs.google.com/document/d/doc-123",
            title="Meeting Notes",
            content="Content here"
        )

        page = NotionPage(
            page_id="page-123",
            url="https://notion.so/page",
            title="Test Page",
            properties={"Status": "Active"},
            content_blocks=[{"type": "paragraph"}],
            plain_text_content="Some content",
            google_docs=[google_doc],
            created_time="2024-01-01T00:00:00Z",
            last_edited_time="2024-01-02T00:00:00Z"
        )

        serialized = page.to_dict()

        assert serialized['page_id'] == "page-123"
        assert serialized['title'] == "Test Page"
        assert serialized['properties'] == {"Status": "Active"}
        assert len(serialized['google_docs']) == 1
        assert serialized['google_docs'][0]['doc_id'] == "doc-123"

    def test_sanitized_page_to_dict(self):
        """Test SanitizedPage serialization."""
        from core.models import SanitizedPage, PIIDetection

        detection = PIIDetection(
            entity_type="PERSON",
            text="John",
            start=0,
            end=4,
            confidence=0.9,
            context="Hello John",
            location="content"
        )

        page = SanitizedPage(
            page_id="page-123",
            url="https://notion.so/page",
            title="Meeting with John",
            sanitized_title="Meeting with [PERSON_1]",
            properties={"Owner": "John"},
            sanitized_properties={"Owner": "[PERSON_1]"},
            content="John said hello",
            sanitized_content="[PERSON_1] said hello",
            google_docs=[],
            detections=[detection],
            pii_count=1
        )

        serialized = page.to_dict()

        assert serialized['page_id'] == "page-123"
        assert serialized['title'] == "Meeting with John"
        assert serialized['sanitized_title'] == "Meeting with [PERSON_1]"
        assert len(serialized['detections']) == 1
        assert serialized['detections'][0]['entity_type'] == "PERSON"
        assert 'sanitized_at' in serialized

    def test_sanitization_report_to_dict(self):
        """Test SanitizationReport serialization."""
        from core.models import SanitizationReport

        report = SanitizationReport(
            total_pages=10,
            total_pii_detected=25,
            pii_by_type={"PERSON": 15, "EMAIL_ADDRESS": 10},
            pages_with_pii=8
        )

        serialized = report.to_dict()

        assert serialized['total_pages'] == 10
        assert serialized['total_pii_detected'] == 25
        assert serialized['pii_by_type']['PERSON'] == 15
        assert 'sanitized_at' in serialized


class TestGoogleDocContent:
    """Tests for GoogleDocContent model."""

    def test_google_doc_content_defaults(self):
        """Test GoogleDocContent with default values."""
        from core.models import GoogleDocContent

        doc = GoogleDocContent(
            doc_id="abc123",
            doc_url="https://docs.google.com/document/d/abc123",
            title="Test Doc",
            content="Document content"
        )

        assert doc.doc_id == "abc123"
        assert doc.error is None
        assert doc.fetched_at is not None

    def test_google_doc_content_with_error(self):
        """Test GoogleDocContent with error."""
        from core.models import GoogleDocContent

        doc = GoogleDocContent(
            doc_id="abc123",
            doc_url="https://docs.google.com/document/d/abc123",
            title="",
            content="",
            error="Permission denied"
        )

        assert doc.error == "Permission denied"


class TestNotionPageGoogleDocsUrls:
    """Test the _google_docs_urls field on NotionPage."""

    def test_google_docs_urls_field_exists(self):
        """Test that _google_docs_urls field is properly defined."""
        from core.models import NotionPage

        page = NotionPage(
            page_id="page-123",
            url="https://notion.so/page",
            title="Test Page",
            properties={},
            content_blocks=[],
            plain_text_content="",
            _google_docs_urls=["https://docs.google.com/document/d/abc"]
        )

        assert page._google_docs_urls == ["https://docs.google.com/document/d/abc"]

    def test_google_docs_urls_default_empty(self):
        """Test that _google_docs_urls defaults to empty list."""
        from core.models import NotionPage

        page = NotionPage(
            page_id="page-123",
            url="https://notion.so/page",
            title="Test Page",
            properties={},
            content_blocks=[],
            plain_text_content=""
        )

        assert page._google_docs_urls == []
