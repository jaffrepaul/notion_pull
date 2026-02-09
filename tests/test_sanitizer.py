"""Tests for PII sanitization integrity."""

import pytest
from unittest.mock import Mock, patch, MagicMock


class TestSanitizer:
    """Tests for the Sanitizer class."""

    @pytest.fixture
    def mock_detector(self):
        """Create a mock PII detector."""
        detector = Mock()
        detector.analyze_page.return_value = []
        return detector

    @pytest.fixture
    def sanitizer(self, mock_detector):
        """Create a sanitizer with mocked detector."""
        from core.sanitizer import Sanitizer

        sanitizer = Sanitizer(min_confidence=0.5)
        sanitizer.detector = mock_detector
        return sanitizer

    def test_get_placeholder_creates_unique(self, sanitizer):
        """Test that placeholders are unique per value."""
        placeholder1 = sanitizer._get_placeholder("PERSON", "John Smith")
        placeholder2 = sanitizer._get_placeholder("PERSON", "Jane Doe")

        assert placeholder1 != placeholder2
        assert "[PERSON_1]" in placeholder1
        assert "[PERSON_2]" in placeholder2

    def test_get_placeholder_reuses_for_same_value(self, sanitizer):
        """Test that same value gets same placeholder."""
        placeholder1 = sanitizer._get_placeholder("PERSON", "John Smith")
        placeholder2 = sanitizer._get_placeholder("PERSON", "John Smith")

        assert placeholder1 == placeholder2

    def test_get_placeholder_different_types(self, sanitizer):
        """Test different entity types get appropriate prefixes."""
        person = sanitizer._get_placeholder("PERSON", "John")
        email = sanitizer._get_placeholder("EMAIL_ADDRESS", "john@example.com")
        phone = sanitizer._get_placeholder("PHONE_NUMBER", "555-123-4567")

        assert "PERSON" in person
        assert "EMAIL" in email
        assert "PHONE" in phone

    def test_sanitize_text_single_detection(self, sanitizer):
        """Test sanitizing text with a single PII detection."""
        from core.models import PIIDetection

        text = "Hello John, how are you?"
        detections = [
            PIIDetection("PERSON", "John", 6, 10, 0.9, "", "test")
        ]

        result = sanitizer._sanitize_text(text, detections)

        assert "John" not in result
        assert "[PERSON_" in result

    def test_sanitize_text_multiple_detections(self, sanitizer):
        """Test sanitizing text with multiple PII detections."""
        from core.models import PIIDetection

        text = "Contact John at john@example.com"
        detections = [
            PIIDetection("PERSON", "John", 8, 12, 0.9, "", "test"),
            PIIDetection("EMAIL_ADDRESS", "john@example.com", 16, 32, 1.0, "", "test")
        ]

        result = sanitizer._sanitize_text(text, detections)

        assert "John" not in result
        assert "john@example.com" not in result
        assert "[PERSON_" in result
        assert "[EMAIL_" in result

    def test_sanitize_text_no_detections(self, sanitizer):
        """Test sanitizing text with no detections returns original."""
        text = "This is a normal text without PII."

        result = sanitizer._sanitize_text(text, [])

        assert result == text

    def test_sanitize_text_preserves_structure(self, sanitizer):
        """Test that sanitization preserves text structure."""
        from core.models import PIIDetection

        text = "Line 1: John\nLine 2: Jane"
        detections = [
            PIIDetection("PERSON", "John", 8, 12, 0.9, "", "test"),
            PIIDetection("PERSON", "Jane", 21, 25, 0.9, "", "test")
        ]

        result = sanitizer._sanitize_text(text, detections)

        # Should preserve newlines
        assert "\n" in result
        assert result.count("\n") == text.count("\n")

    def test_sanitize_dict_nested(self, sanitizer):
        """Test sanitizing nested dictionaries."""
        from core.models import PIIDetection

        data = {
            "name": "John Smith",
            "nested": {
                "email": "john@example.com"
            }
        }
        detections = [
            PIIDetection("PERSON", "John Smith", 0, 10, 0.9, "", "name"),
            PIIDetection("EMAIL_ADDRESS", "john@example.com", 0, 16, 1.0, "", "nested.email")
        ]

        result = sanitizer._sanitize_dict(data, detections)

        assert "John Smith" not in result["name"]
        assert "john@example.com" not in result["nested"]["email"]

    def test_sanitize_dict_with_list(self, sanitizer):
        """Test sanitizing dictionaries containing lists."""
        from core.models import PIIDetection

        data = {
            "names": ["John", "Jane"]
        }
        detections = [
            PIIDetection("PERSON", "John", 0, 4, 0.9, "", "names[0]"),
            PIIDetection("PERSON", "Jane", 0, 4, 0.9, "", "names[1]")
        ]

        result = sanitizer._sanitize_dict(data, detections)

        assert "John" not in result["names"]
        assert "Jane" not in result["names"]

    def test_apply_global_replacements(self, sanitizer):
        """Test global replacement catches missed instances."""
        # Set up a known mapping
        from core.models import PIIMapping

        sanitizer.pii_mappings["[PERSON_1]"] = PIIMapping(
            placeholder="[PERSON_1]",
            entity_type="PERSON",
            original_value="John Smith",
            occurrences=1
        )

        text = "Later John Smith mentioned something"
        result = sanitizer._apply_global_replacements(text)

        assert "John Smith" not in result
        assert "[PERSON_1]" in result

    def test_apply_global_replacements_partial_name(self, sanitizer):
        """Test that partial names are also replaced."""
        from core.models import PIIMapping

        sanitizer.pii_mappings["[PERSON_1]"] = PIIMapping(
            placeholder="[PERSON_1]",
            entity_type="PERSON",
            original_value="John Smith",
            occurrences=1
        )

        # Just the first name should also be replaced
        text = "Later John mentioned something"
        result = sanitizer._apply_global_replacements(text)

        assert "John" not in result
        assert "[PERSON_1]" in result


class TestSanitizerIntegration:
    """Integration tests for full sanitization flow."""

    @pytest.mark.slow
    def test_sanitize_page_integration(self):
        """Test full page sanitization."""
        from core.sanitizer import Sanitizer
        from core.models import NotionPage

        page = NotionPage(
            page_id="test-123",
            url="https://notion.so/test",
            title="Meeting with John Smith",
            properties={"Owner": "John Smith"},
            content_blocks=[],
            plain_text_content="John Smith discussed the project.",
            google_docs=[]
        )

        sanitizer = Sanitizer(min_confidence=0.5)
        result = sanitizer.sanitize_page(page)

        # Title should be sanitized
        assert "John Smith" not in result.sanitized_title
        # Content should be sanitized
        assert "John Smith" not in result.sanitized_content
        # Properties should be sanitized
        assert "John Smith" not in str(result.sanitized_properties)
