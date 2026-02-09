"""PII detection using Microsoft Presidio."""

import logging
import hashlib
from collections import Counter
from typing import List, Dict, Any, Optional

from presidio_analyzer import AnalyzerEngine, RecognizerRegistry
from presidio_analyzer.nlp_engine import NlpEngineProvider

from .models import PIIDetection
from .pii_patterns import PIIPatterns


logger = logging.getLogger(__name__)


def _redact_for_log(text: str, max_len: int = 8) -> str:
    """Redact PII for safe logging by showing only prefix and hash.

    Args:
        text: The PII text to redact
        max_len: Maximum visible characters (prefix only)

    Returns:
        Redacted string like "John...[a1b2c3]"
    """
    if len(text) <= 3:
        # Very short text - just show hash
        text_hash = hashlib.sha256(text.encode()).hexdigest()[:6]
        return f"[{text_hash}]"

    # Show first few chars + hash
    prefix_len = min(3, len(text))
    prefix = text[:prefix_len]
    text_hash = hashlib.sha256(text.encode()).hexdigest()[:6]
    return f"{prefix}...[{text_hash}]"


class PIIDetector:
    """Detects PII in text using Presidio and custom patterns."""

    def __init__(self, min_confidence: float = 0.4):
        """Initialize the PII detector.

        Args:
            min_confidence: Minimum confidence score for detections (0-1)
        """
        self.min_confidence = min_confidence

        logger.info("Initializing PII detector...")

        try:
            # Create NLP engine (using spaCy)
            nlp_configuration = {
                "nlp_engine_name": "spacy",
                "models": [{"lang_code": "en", "model_name": "en_core_web_lg"}],
            }

            provider = NlpEngineProvider(nlp_configuration=nlp_configuration)
            nlp_engine = provider.create_engine()

            # Create analyzer with registry
            registry = RecognizerRegistry()
            registry.load_predefined_recognizers(nlp_engine=nlp_engine)

            self.analyzer = AnalyzerEngine(
                nlp_engine=nlp_engine,
                registry=registry
            )

            logger.info("PII detector initialized successfully")

        except Exception as e:
            logger.error(f"Failed to initialize PII detector: {e}")
            logger.info(
                "If you see an error about spaCy model, run: "
                "python -m spacy download en_core_web_lg"
            )
            raise

    def _add_pattern_matches(
        self,
        detections: List[PIIDetection],
        matches: List[tuple],
        entity_type: str,
        confidence: float,
        text: str,
        location: str,
        exact_match: bool = True
    ):
        """Add pattern matches to detections if not already found.

        Args:
            detections: Existing detection list to append to
            matches: List of (match_text, start, end) tuples
            entity_type: Type of entity (e.g., "EMAIL_ADDRESS", "PERSON")
            confidence: Confidence score for these matches
            text: Full text for context extraction
            location: Location identifier
            exact_match: If True, check exact position match; if False, check overlap
        """
        for match_text, start, end in matches:
            # Check if already found
            if exact_match:
                already_found = any(d.start == start and d.end == end for d in detections)
            else:
                already_found = any(d.start <= start and d.end >= end for d in detections)

            if not already_found:
                context = PIIPatterns.get_context(text, start, end)
                detection = PIIDetection(
                    entity_type=entity_type,
                    text=match_text,
                    start=start,
                    end=end,
                    confidence=confidence,
                    context=context,
                    location=location
                )
                detections.append(detection)

    def detect_pii(
        self,
        text: str,
        location: str = "",
        entities: Optional[List[str]] = None
    ) -> List[PIIDetection]:
        """Detect PII in text.

        Args:
            text: Text to analyze
            location: Description of where this text came from
            entities: List of entity types to detect (None = all)

        Returns:
            List of PIIDetection objects
        """
        if not text or not text.strip():
            return []

        # Default entity types
        if entities is None:
            entities = [
                "PERSON",
                "EMAIL_ADDRESS",
                "PHONE_NUMBER",
                "US_SSN",
                "CREDIT_CARD",
                "URL",
            ]

        detections = []

        try:
            # Use Presidio to analyze
            results = self.analyzer.analyze(
                text=text,
                language='en',
                entities=entities,
                score_threshold=self.min_confidence
            )

            # Convert to our PIIDetection format
            for result in results:
                entity_text = text[result.start:result.end]

                # Skip likely false positives
                if PIIPatterns.is_likely_false_positive(
                    result.entity_type,
                    entity_text
                ):
                    # Redact PII in log messages for security
                    logger.debug(
                        f"Skipping likely false positive: "
                        f"{result.entity_type} = {_redact_for_log(entity_text)}"
                    )
                    continue

                # Get context
                context = PIIPatterns.get_context(
                    text,
                    result.start,
                    result.end,
                    context_size=50
                )

                detection = PIIDetection(
                    entity_type=result.entity_type,
                    text=entity_text,
                    start=result.start,
                    end=result.end,
                    confidence=result.score,
                    context=context,
                    location=location
                )

                detections.append(detection)

        except Exception as e:
            logger.error(f"Error analyzing text: {e}")

        # Add custom pattern matches using helper
        self._add_pattern_matches(
            detections, PIIPatterns.find_emails(text),
            "EMAIL_ADDRESS", 1.0, text, location, exact_match=True
        )

        self._add_pattern_matches(
            detections, PIIPatterns.find_at_mentions(text),
            "PERSON", 0.95, text, location, exact_match=False
        )

        self._add_pattern_matches(
            detections, PIIPatterns.find_custom_names(text),
            "PERSON", 0.90, text, location, exact_match=False
        )

        logger.debug(
            f"Found {len(detections)} PII entities in text "
            f"({len(text)} characters)"
        )

        return detections

    def detect_in_dict(
        self,
        data: Dict[str, Any],
        prefix: str = ""
    ) -> List[PIIDetection]:
        """Recursively detect PII in a dictionary.

        Args:
            data: Dictionary to analyze
            prefix: Prefix for location tracking

        Returns:
            List of PIIDetection objects
        """
        detections = []

        for key, value in data.items():
            location = f"{prefix}.{key}" if prefix else key

            if isinstance(value, str):
                # Analyze string values
                pii_list = self.detect_pii(value, location=location)
                detections.extend(pii_list)

            elif isinstance(value, dict):
                # Recursively analyze nested dicts
                nested_pii = self.detect_in_dict(value, prefix=location)
                detections.extend(nested_pii)

            elif isinstance(value, list):
                # Analyze list items
                for i, item in enumerate(value):
                    item_location = f"{location}[{i}]"
                    if isinstance(item, str):
                        pii_list = self.detect_pii(item, location=item_location)
                        detections.extend(pii_list)
                    elif isinstance(item, dict):
                        nested_pii = self.detect_in_dict(item, prefix=item_location)
                        detections.extend(nested_pii)

        return detections

    def analyze_page(
        self,
        page_title: str,
        properties: Dict[str, Any],
        content: str,
        google_docs_content: List[str] = None,
        google_docs_titles: List[str] = None
    ) -> List[PIIDetection]:
        """Analyze all content from a Notion page.

        Args:
            page_title: Page title
            properties: Page properties dict
            content: Plain text content
            google_docs_content: List of Google Docs content strings
            google_docs_titles: List of Google Docs titles

        Returns:
            List of all PII detections
        """
        all_detections = []

        # Analyze title
        title_pii = self.detect_pii(page_title, location="title")
        all_detections.extend(title_pii)

        # Analyze properties
        properties_pii = self.detect_in_dict(properties, prefix="property")
        all_detections.extend(properties_pii)

        # Analyze main content
        content_pii = self.detect_pii(content, location="content")
        all_detections.extend(content_pii)

        # Analyze Google Docs titles
        if google_docs_titles:
            for i, doc_title in enumerate(google_docs_titles):
                title_pii = self.detect_pii(
                    doc_title,
                    location=f"google_doc_title[{i}]"
                )
                all_detections.extend(title_pii)

        # Analyze Google Docs content
        if google_docs_content:
            for i, doc_content in enumerate(google_docs_content):
                doc_pii = self.detect_pii(
                    doc_content,
                    location=f"google_doc[{i}]"
                )
                all_detections.extend(doc_pii)

        return all_detections

    def get_statistics(self, detections: List[PIIDetection]) -> Dict[str, Any]:
        """Generate statistics from detections.

        Args:
            detections: List of PIIDetection objects

        Returns:
            Dictionary of statistics
        """
        if not detections:
            return {
                'total': 0,
                'by_type': {},
                'by_location': {},
                'avg_confidence': 0
            }

        # Count by type using Counter
        by_type = Counter(d.entity_type for d in detections)

        # Count by location (root location only)
        by_location = Counter(
            d.location.split('.')[0] if '.' in d.location else d.location
            for d in detections
        )

        # Average confidence
        avg_confidence = sum(d.confidence for d in detections) / len(detections)

        return {
            'total': len(detections),
            'by_type': dict(by_type),
            'by_location': dict(by_location),
            'avg_confidence': round(avg_confidence, 2)
        }
