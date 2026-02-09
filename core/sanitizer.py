"""Sanitize content by replacing PII with placeholders."""

import json
import logging
import hashlib
import os
import re
from collections import Counter
from typing import List, Dict, Any, Tuple, Callable
from pathlib import Path
from tqdm import tqdm

from config import Config, SECURE_FILE_MODE

from .models import NotionPage, PIIDetection, SanitizedPage, PIIMapping, SanitizationReport
from .pii_detector import PIIDetector
from .pii_patterns import COMMON_NAME_WORDS
from .extract_notion import NotionExtractor
from .utils import transform_dict_strings


logger = logging.getLogger(__name__)


class Sanitizer:
    """Sanitizes content by replacing PII with placeholders."""

    def __init__(self, min_confidence: float = 0.5):
        """Initialize the sanitizer.

        Args:
            min_confidence: Minimum confidence for PII detection
        """
        self.detector = PIIDetector(min_confidence=min_confidence)
        self.pii_mappings: Dict[str, PIIMapping] = {}
        self.placeholder_counters: Dict[str, int] = {}
        # Cache for pre-compiled regex patterns (performance optimization)
        self._compiled_patterns: Dict[str, 're.Pattern'] = {}

    def _get_placeholder(self, entity_type: str, original_value: str) -> str:
        """Get or create a placeholder for a PII value.

        Args:
            entity_type: Type of PII entity
            original_value: Original PII value

        Returns:
            Placeholder string (e.g., [PERSON_1], [EMAIL_1])
        """
        # Check if we already have a mapping for this value
        for mapping in self.pii_mappings.values():
            if mapping.original_value == original_value and mapping.entity_type == entity_type:
                mapping.occurrences += 1
                return mapping.placeholder

        # Create new placeholder
        if entity_type not in self.placeholder_counters:
            self.placeholder_counters[entity_type] = 0

        self.placeholder_counters[entity_type] += 1
        counter = self.placeholder_counters[entity_type]

        # Simplify entity type for placeholder
        type_map = {
            'PERSON': 'PERSON',
            'EMAIL_ADDRESS': 'EMAIL',
            'PHONE_NUMBER': 'PHONE',
            'US_SSN': 'SSN',
            'CREDIT_CARD': 'CARD',
            'URL': 'URL',
        }

        simple_type = type_map.get(entity_type, entity_type)
        placeholder = f"[{simple_type}_{counter}]"

        # Store mapping
        mapping = PIIMapping(
            placeholder=placeholder,
            entity_type=entity_type,
            original_value=original_value,
            occurrences=1
        )
        self.pii_mappings[placeholder] = mapping

        return placeholder

    def _sanitize_text(self, text: str, detections: List[PIIDetection]) -> str:
        """Replace PII in text with placeholders.

        Args:
            text: Original text
            detections: List of PII detections in this text

        Returns:
            Sanitized text
        """
        if not detections:
            return text

        # Sort detections by position (reverse order to maintain positions)
        sorted_detections = sorted(detections, key=lambda d: d.start, reverse=True)

        # Replace each detection with placeholder
        sanitized = text
        for detection in sorted_detections:
            placeholder = self._get_placeholder(detection.entity_type, detection.text)

            # Replace the text
            sanitized = (
                sanitized[:detection.start] +
                placeholder +
                sanitized[detection.end:]
            )

        return sanitized

    def _build_global_replacement_list(self) -> List[Tuple[str, str, 're.Pattern']]:
        """Build and cache the list of global PII replacements.

        Returns:
            List of (original, placeholder, compiled_pattern) tuples
        """
        import re

        # Build a list of replacements including first/last names from full names
        replacements = []  # List of (original, placeholder) tuples

        for placeholder, mapping in self.pii_mappings.items():
            if mapping.entity_type == 'PERSON':
                original = mapping.original_value.strip()
                if not original:
                    continue

                # Add the full name
                replacements.append((original, placeholder))

                # For multi-word names, also add individual parts
                parts = original.split()
                if len(parts) >= 2:
                    for part in parts:
                        if len(part) >= 3 and part.lower() not in COMMON_NAME_WORDS:
                            replacements.append((part, placeholder))

        # Sort by length (longest first) to avoid partial replacements
        replacements.sort(key=lambda x: len(x[0]), reverse=True)

        # Remove duplicates while preserving order
        seen = set()
        unique_replacements = []
        for original, placeholder in replacements:
            key = original.lower()
            if key not in seen:
                seen.add(key)

                # Pre-compile pattern (use cached if available)
                if key not in self._compiled_patterns:
                    self._compiled_patterns[key] = re.compile(
                        r'\b' + re.escape(original) + r'\b',
                        re.IGNORECASE
                    )

                unique_replacements.append((original, placeholder, self._compiled_patterns[key]))

        return unique_replacements

    def _apply_global_replacements(self, text: str) -> str:
        """Apply all known PII replacements globally to catch missed instances.

        This is a post-processing step that ensures any names detected elsewhere
        are also replaced in this text, even if the NER model missed them here.

        Args:
            text: Text to process

        Returns:
            Text with all known PII replaced
        """
        result = text

        # Get pre-built replacement list with compiled patterns
        replacements = self._build_global_replacement_list()

        # Apply replacements using pre-compiled patterns
        for original, placeholder, pattern in replacements:
            result = pattern.sub(placeholder, result)

        return result

    def _sanitize_dict(
        self,
        data: Dict[str, Any],
        detections: List[PIIDetection],
        prefix: str = ""
    ) -> Dict[str, Any]:
        """Sanitize a dictionary by replacing PII.

        Args:
            data: Dictionary to sanitize
            detections: PII detections for this dict
            prefix: Location prefix for matching detections

        Returns:
            Sanitized dictionary
        """
        sanitized = {}

        for key, value in data.items():
            location = f"{prefix}.{key}" if prefix else key

            if isinstance(value, str):
                # Find detections for this location
                relevant_detections = [
                    d for d in detections if d.location == location
                ]
                sanitized[key] = self._sanitize_text(value, relevant_detections)

            elif isinstance(value, dict):
                # Recursively sanitize nested dict
                sanitized[key] = self._sanitize_dict(
                    value,
                    detections,
                    prefix=location
                )

            elif isinstance(value, list):
                # Sanitize list items
                sanitized_list = []
                for i, item in enumerate(value):
                    item_location = f"{location}[{i}]"
                    if isinstance(item, str):
                        relevant_detections = [
                            d for d in detections if d.location == item_location
                        ]
                        sanitized_list.append(
                            self._sanitize_text(item, relevant_detections)
                        )
                    elif isinstance(item, dict):
                        sanitized_list.append(
                            self._sanitize_dict(item, detections, prefix=item_location)
                        )
                    else:
                        sanitized_list.append(item)
                sanitized[key] = sanitized_list

            else:
                # Keep non-string values as-is
                sanitized[key] = value

        return sanitized

    def sanitize_page(self, page: NotionPage) -> SanitizedPage:
        """Sanitize a Notion page.

        Args:
            page: NotionPage to sanitize

        Returns:
            SanitizedPage object
        """
        logger.info(f"Sanitizing page: {page.title}")

        # Collect all Google Docs content and titles
        google_docs_content = [
            doc.content for doc in page.google_docs if doc.content
        ]
        google_docs_titles = [
            doc.title for doc in page.google_docs if doc.title
        ]

        # Detect all PII
        detections = self.detector.analyze_page(
            page_title=page.title,
            properties=page.properties,
            content=page.plain_text_content,
            google_docs_content=google_docs_content,
            google_docs_titles=google_docs_titles
        )

        logger.info(f"Found {len(detections)} PII entities in page '{page.title}'")

        # Sanitize title
        title_detections = [d for d in detections if d.location == "title"]
        sanitized_title = self._sanitize_text(page.title, title_detections)

        # Sanitize properties
        properties_detections = [
            d for d in detections if d.location.startswith("property")
        ]
        sanitized_properties = self._sanitize_dict(
            page.properties,
            properties_detections,
            prefix="property"
        )

        # Sanitize content
        content_detections = [d for d in detections if d.location == "content"]
        sanitized_content = self._sanitize_text(
            page.plain_text_content,
            content_detections
        )

        # Sanitize Google Docs
        sanitized_google_docs = []
        for i, doc in enumerate(page.google_docs):
            # Sanitize title
            title_detections = [
                d for d in detections if d.location == f"google_doc_title[{i}]"
            ]
            sanitized_doc_title = self._sanitize_text(doc.title, title_detections)

            # Sanitize content
            doc_detections = [
                d for d in detections if d.location == f"google_doc[{i}]"
            ]
            sanitized_doc_content = self._sanitize_text(doc.content, doc_detections)

            sanitized_google_docs.append({
                'title': sanitized_doc_title,
                'url': doc.doc_url,
                'content': sanitized_doc_content,
                'original_length': len(doc.content),
                'sanitized_length': len(sanitized_doc_content)
            })

        # Create sanitized page
        sanitized_page = SanitizedPage(
            page_id=page.page_id,
            url=page.url,
            title=page.title,
            sanitized_title=sanitized_title,
            properties=page.properties,
            sanitized_properties=sanitized_properties,
            content=page.plain_text_content,
            sanitized_content=sanitized_content,
            google_docs=sanitized_google_docs,
            detections=detections,
            pii_count=len(detections)
        )

        return sanitized_page

    def sanitize_all_pages(self, pages: List[NotionPage]) -> List[SanitizedPage]:
        """Sanitize all pages.

        Args:
            pages: List of NotionPage objects

        Returns:
            List of SanitizedPage objects
        """
        logger.info(f"Sanitizing {len(pages)} pages")

        sanitized_pages = []

        # First pass: initial sanitization (collects all PII mappings)
        print(f"\nSanitizing {len(pages)} pages...")
        for page in tqdm(pages, desc="Sanitizing"):
            try:
                sanitized_page = self.sanitize_page(page)
                sanitized_pages.append(sanitized_page)
            except Exception as e:
                logger.error(f"Failed to sanitize page '{page.title}': {e}")
                # Continue with other pages
                continue

        # Second pass: apply global replacements to catch missed instances
        logger.info("Applying global PII replacements...")
        print("Applying global replacements...")
        for page in tqdm(sanitized_pages, desc="Global replace"):
            # Apply to title
            page.sanitized_title = self._apply_global_replacements(page.sanitized_title)

            # Apply to content
            page.sanitized_content = self._apply_global_replacements(page.sanitized_content)

            # Apply to properties (recursively)
            page.sanitized_properties = self._apply_global_to_dict(page.sanitized_properties)

            # Apply to Google Docs
            for doc in page.google_docs:
                doc['title'] = self._apply_global_replacements(doc['title'])
                doc['content'] = self._apply_global_replacements(doc['content'])

        return sanitized_pages

    def _apply_global_to_dict(self, data: Dict[str, Any]) -> Dict[str, Any]:
        """Apply global replacements to all strings in a dictionary.

        Args:
            data: Dictionary to process

        Returns:
            Dictionary with all strings processed
        """
        return transform_dict_strings(data, self._apply_global_replacements)

    def save_sanitized_data(
        self,
        sanitized_pages: List[SanitizedPage]
    ):
        """Save sanitized data to disk.

        Args:
            sanitized_pages: List of SanitizedPage objects
        """
        logger.info("Saving sanitized data")

        # Save all sanitized pages
        output_file = Config.SANITIZED_DATA_DIR / 'sanitized_pages.json'
        pages_data = [page.to_dict() for page in sanitized_pages]

        with open(output_file, 'w', encoding='utf-8') as f:
            json.dump(pages_data, f, indent=2, ensure_ascii=False)

        logger.info(f"Saved {len(sanitized_pages)} sanitized pages to {output_file}")

        # Save PII mappings (KEEP SECURE - DO NOT SHARE)
        # File is saved with restricted permissions (owner read/write only)
        mappings_file = Config.SANITIZED_DATA_DIR / 'pii_mappings.json'
        mappings_data = {
            placeholder: mapping.to_dict()
            for placeholder, mapping in self.pii_mappings.items()
        }

        # Write with secure permissions
        with open(mappings_file, 'w', encoding='utf-8') as f:
            json.dump(mappings_data, f, indent=2, ensure_ascii=False)

        # Set restrictive permissions (owner read/write only)
        os.chmod(mappings_file, SECURE_FILE_MODE)

        logger.info(f"Saved PII mappings to {mappings_file} (mode: {oct(SECURE_FILE_MODE)})")
        logger.warning(
            f"WARNING: {mappings_file} contains original PII values. "
            "Keep this file secure and do NOT share it."
        )

        # Generate summary report
        total_pii = sum(page.pii_count for page in sanitized_pages)
        pages_with_pii = sum(1 for page in sanitized_pages if page.pii_count > 0)

        # Count by type using Counter
        pii_by_type = Counter(
            detection.entity_type
            for page in sanitized_pages
            for detection in page.detections
        )

        report = SanitizationReport(
            total_pages=len(sanitized_pages),
            total_pii_detected=total_pii,
            pii_by_type=pii_by_type,
            pages_with_pii=pages_with_pii
        )

        report_file = Config.SANITIZED_DATA_DIR / 'sanitization_report.json'
        with open(report_file, 'w', encoding='utf-8') as f:
            json.dump(report.to_dict(), f, indent=2, ensure_ascii=False)

        logger.info(f"Saved sanitization report to {report_file}")

        # Print summary
        print("\n" + "="*60)
        print("SANITIZATION SUMMARY")
        print("="*60)
        print(f"Total pages: {len(sanitized_pages)}")
        print(f"Pages with PII: {pages_with_pii}")
        print(f"Total PII entities detected: {total_pii}")
        print(f"\nPII by type:")
        for entity_type, count in sorted(pii_by_type.items(), key=lambda x: -x[1]):
            print(f"  {entity_type}: {count}")


def main():
    """Main sanitization function."""
    # Setup
    Config.setup_logging()
    Config.validate()
    Config.ensure_directories()

    print("\n" + "="*60)
    print("PII DETECTION & SANITIZATION")
    print("="*60)

    # Load raw data
    extractor = NotionExtractor()
    pages = extractor.load_raw_data()

    # Sanitize
    sanitizer = Sanitizer(min_confidence=0.5)
    sanitized_pages = sanitizer.sanitize_all_pages(pages)

    # Save
    sanitizer.save_sanitized_data(sanitized_pages)

    print("\n" + "="*60)
    print("SANITIZATION COMPLETE")
    print("="*60)
    print(f"\nSanitized data saved to: {Config.SANITIZED_DATA_DIR}")
    print("\nNext step: Review the sanitized content")
    print("  python main.py review")


if __name__ == '__main__':
    main()
