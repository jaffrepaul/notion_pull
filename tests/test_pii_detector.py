"""Tests for PII detection accuracy."""

import pytest
from unittest.mock import Mock, patch


class TestPIIPatterns:
    """Test custom PII pattern matching."""

    def test_find_emails_valid(self):
        """Test that valid emails are detected."""
        from core.pii_patterns import PIIPatterns

        text = "Contact john.doe@example.com for more info"
        matches = PIIPatterns.find_emails(text)

        assert len(matches) == 1
        assert matches[0][0] == "john.doe@example.com"

    def test_find_emails_multiple(self):
        """Test detecting multiple emails."""
        from core.pii_patterns import PIIPatterns

        text = "Email alice@test.com or bob@company.org"
        matches = PIIPatterns.find_emails(text)

        assert len(matches) == 2

    def test_find_at_mentions(self):
        """Test @ mention detection."""
        from core.pii_patterns import PIIPatterns

        text = "Assigned to @John Smith for review"
        matches = PIIPatterns.find_at_mentions(text)

        assert len(matches) == 1
        assert "John Smith" in matches[0][0]

    def test_find_custom_names(self):
        """Test custom name detection for names spaCy misses."""
        from core.pii_patterns import PIIPatterns

        text = "Meeting with Aksht about the project"
        matches = PIIPatterns.find_custom_names(text)

        assert len(matches) >= 1

    def test_is_likely_false_positive_month(self):
        """Test that months are correctly identified as false positives."""
        from core.pii_patterns import PIIPatterns

        assert PIIPatterns.is_likely_false_positive("PERSON", "January")
        assert PIIPatterns.is_likely_false_positive("PERSON", "March")

    def test_is_likely_false_positive_tech_companies(self):
        """Test that tech companies are correctly identified as false positives."""
        from core.pii_patterns import PIIPatterns

        assert PIIPatterns.is_likely_false_positive("PERSON", "Google")
        assert PIIPatterns.is_likely_false_positive("PERSON", "Sentry")

    def test_is_likely_false_positive_frameworks(self):
        """Test that frameworks are correctly identified as false positives."""
        from core.pii_patterns import PIIPatterns

        assert PIIPatterns.is_likely_false_positive("PERSON", "React")
        assert PIIPatterns.is_likely_false_positive("PERSON", "Django")

    def test_is_not_false_positive_real_name(self):
        """Test that real names are not flagged as false positives."""
        from core.pii_patterns import PIIPatterns

        # Real names that aren't in the exclusion list
        assert not PIIPatterns.is_likely_false_positive("PERSON", "Alice")
        assert not PIIPatterns.is_likely_false_positive("PERSON", "Robert Johnson")

    def test_is_likely_false_positive_code_patterns(self):
        """Test that code patterns are identified as false positives."""
        from core.pii_patterns import PIIPatterns

        # Dot notation (code patterns)
        assert PIIPatterns.is_likely_false_positive("PERSON", "Sentry.log")
        # Contains underscore
        assert PIIPatterns.is_likely_false_positive("PERSON", "user_name")
        # Contains digits
        assert PIIPatterns.is_likely_false_positive("PERSON", "Player1")

    def test_get_context(self):
        """Test context extraction around matches."""
        from core.pii_patterns import PIIPatterns

        text = "This is a long text with john@example.com embedded in it."
        context = PIIPatterns.get_context(text, 25, 41, context_size=10)

        assert "john@example.com" in context
        assert "**" in context  # Match is highlighted


class TestPIIDetectorIntegration:
    """Integration tests for PII detector (requires spaCy model)."""

    @pytest.fixture
    def detector(self):
        """Create a PII detector instance."""
        from core.pii_detector import PIIDetector
        return PIIDetector(min_confidence=0.5)

    @pytest.mark.slow
    def test_detect_email_in_text(self, detector):
        """Test email detection in text."""
        text = "Please contact support@company.com for help"
        detections = detector.detect_pii(text, location="test")

        email_detections = [d for d in detections if d.entity_type == "EMAIL_ADDRESS"]
        assert len(email_detections) >= 1

    @pytest.mark.slow
    def test_detect_person_name(self, detector):
        """Test person name detection."""
        text = "Meeting with Sarah Johnson next Tuesday"
        detections = detector.detect_pii(text, location="test")

        person_detections = [d for d in detections if d.entity_type == "PERSON"]
        # At least one person should be detected
        assert len(person_detections) >= 1

    @pytest.mark.slow
    def test_no_false_positive_for_tech_terms(self, detector):
        """Test that tech terms don't produce false positives."""
        text = "We use React and Django for the frontend and backend"
        detections = detector.detect_pii(text, location="test")

        # Should not detect React or Django as people
        person_detections = [d for d in detections if d.entity_type == "PERSON"]
        detected_texts = [d.text for d in person_detections]

        assert "React" not in detected_texts
        assert "Django" not in detected_texts

    @pytest.mark.slow
    def test_detect_in_dict(self, detector):
        """Test recursive detection in dictionaries."""
        data = {
            "name": "John Smith",
            "email": "john@example.com",
            "nested": {
                "contact": "jane@example.org"
            }
        }

        detections = detector.detect_in_dict(data, prefix="property")

        # Should find at least the emails
        assert len(detections) >= 2

    @pytest.mark.slow
    def test_statistics_generation(self, detector):
        """Test statistics generation from detections."""
        from core.models import PIIDetection

        detections = [
            PIIDetection("PERSON", "John", 0, 4, 0.9, "", "title"),
            PIIDetection("EMAIL_ADDRESS", "john@example.com", 5, 21, 1.0, "", "content"),
            PIIDetection("PERSON", "Jane", 0, 4, 0.85, "", "content"),
        ]

        stats = detector.get_statistics(detections)

        assert stats['total'] == 3
        assert stats['by_type']['PERSON'] == 2
        assert stats['by_type']['EMAIL_ADDRESS'] == 1
        assert 0 < stats['avg_confidence'] <= 1
