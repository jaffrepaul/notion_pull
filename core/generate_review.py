"""Generate review reports for manual PII verification."""

import json
import logging
from pathlib import Path
from typing import List
from datetime import datetime

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))
from config import Config

from .models import SanitizedPage


logger = logging.getLogger(__name__)


class ReviewGenerator:
    """Generates review reports for manual PII verification."""

    def __init__(self):
        """Initialize the review generator."""
        Config.ensure_directories()

    def load_sanitized_data(self) -> List[SanitizedPage]:
        """Load sanitized pages from disk.

        Returns:
            List of SanitizedPage objects
        """
        input_file = Config.SANITIZED_DATA_DIR / 'sanitized_pages.json'

        if not input_file.exists():
            raise FileNotFoundError(
                f"Sanitized data file not found: {input_file}. "
                "Please run sanitization first."
            )

        logger.info(f"Loading sanitized data from {input_file}")

        with open(input_file, 'r', encoding='utf-8') as f:
            pages_data = json.load(f)

        # Convert back to SanitizedPage objects
        from models import PIIDetection
        pages = []

        for page_data in pages_data:
            # Reconstruct PIIDetection objects
            detections = []
            for d in page_data.get('detections', []):
                detections.append(PIIDetection(
                    entity_type=d['entity_type'],
                    text=d['text'],
                    start=d['start'],
                    end=d['end'],
                    confidence=d['confidence'],
                    context=d.get('context', ''),
                    location=d.get('location', '')
                ))

            page = SanitizedPage(
                page_id=page_data['page_id'],
                url=page_data['url'],
                title=page_data['title'],
                sanitized_title=page_data['sanitized_title'],
                properties=page_data['properties'],
                sanitized_properties=page_data['sanitized_properties'],
                content=page_data['content'],
                sanitized_content=page_data['sanitized_content'],
                google_docs=page_data.get('google_docs', []),
                detections=detections,
                pii_count=page_data['pii_count']
            )
            pages.append(page)

        logger.info(f"Loaded {len(pages)} sanitized pages")
        return pages

    def generate_master_report(self, pages: List[SanitizedPage]):
        """Generate the master review report.

        Args:
            pages: List of SanitizedPage objects
        """
        logger.info("Generating master review report")

        report_file = Config.REVIEW_DATA_DIR / 'review_report.md'

        with open(report_file, 'w', encoding='utf-8') as f:
            # Header
            f.write("# PII Sanitization Review Report\n\n")
            f.write(f"**Generated:** {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n\n")
            f.write("---\n\n")

            # Summary
            total_pii = sum(page.pii_count for page in pages)
            pages_with_pii = sum(1 for page in pages if page.pii_count > 0)

            f.write("## Summary\n\n")
            f.write(f"- **Total Pages:** {len(pages)}\n")
            f.write(f"- **Pages with PII:** {pages_with_pii}\n")
            f.write(f"- **Total PII Entities:** {total_pii}\n\n")

            # PII by type
            pii_by_type = {}
            for page in pages:
                for detection in page.detections:
                    entity_type = detection.entity_type
                    pii_by_type[entity_type] = pii_by_type.get(entity_type, 0) + 1

            if pii_by_type:
                f.write("### PII by Type\n\n")
                for entity_type, count in sorted(pii_by_type.items(), key=lambda x: -x[1]):
                    f.write(f"- **{entity_type}:** {count}\n")
                f.write("\n")

            f.write("---\n\n")

            # Per-page breakdown
            f.write("## Per-Page Review\n\n")
            f.write("Review each page below. Check for:\n")
            f.write("- **False Positives:** PII detected but not actually sensitive\n")
            f.write("- **False Negatives:** PII that was missed\n")
            f.write("- **Accuracy:** Replacements look correct\n\n")

            # Sort pages by PII count (most first)
            sorted_pages = sorted(pages, key=lambda p: p.pii_count, reverse=True)

            for i, page in enumerate(sorted_pages, 1):
                f.write(f"### Page {i}: {page.title}\n\n")
                f.write(f"- **Page ID:** {page.page_id}\n")
                f.write(f"- **URL:** {page.url}\n")
                f.write(f"- **PII Detected:** {page.pii_count}\n\n")

                if page.pii_count == 0:
                    f.write("✅ No PII detected in this page.\n\n")
                    continue

                # Title changes
                if page.title != page.sanitized_title:
                    f.write("#### Title Changes\n\n")
                    f.write(f"**Original:** {page.title}\n\n")
                    f.write(f"**Sanitized:** {page.sanitized_title}\n\n")

                # Detections with context
                f.write("#### Detected PII\n\n")

                # Group detections by location
                detections_by_location = {}
                for d in page.detections:
                    location = d.location
                    if location not in detections_by_location:
                        detections_by_location[location] = []
                    detections_by_location[location].append(d)

                for location, detections in sorted(detections_by_location.items()):
                    f.write(f"**Location:** `{location}`\n\n")

                    for detection in detections:
                        f.write(f"- **Type:** {detection.entity_type}\n")
                        f.write(f"  - **Value:** `{detection.text}`\n")
                        f.write(f"  - **Confidence:** {detection.confidence:.2f}\n")
                        if detection.context:
                            f.write(f"  - **Context:** {detection.context}\n")
                        f.write("\n")

                # Show content preview if PII in content
                content_detections = [d for d in page.detections if d.location == "content"]
                if content_detections:
                    f.write("#### Content Preview\n\n")
                    f.write("**Original:**\n```\n")
                    f.write(page.content[:500] + ('...' if len(page.content) > 500 else ''))
                    f.write("\n```\n\n")

                    f.write("**Sanitized:**\n```\n")
                    f.write(page.sanitized_content[:500] + ('...' if len(page.sanitized_content) > 500 else ''))
                    f.write("\n```\n\n")

                # Google Docs
                if page.google_docs:
                    f.write("#### Google Docs\n\n")
                    for doc in page.google_docs:
                        f.write(f"- **Title:** {doc['title']}\n")
                        f.write(f"  - **URL:** {doc['url']}\n")
                        f.write(f"  - **Original length:** {doc['original_length']} chars\n")
                        f.write(f"  - **Sanitized length:** {doc['sanitized_length']} chars\n")
                        f.write("\n")

                f.write("---\n\n")

            # Footer
            f.write("## Next Steps\n\n")
            f.write("1. Review all detections above\n")
            f.write("2. If you find false positives or missed PII, create a `corrections.json` file\n")
            f.write("3. Once satisfied, run: `python main.py prepare` to generate LLM-ready output\n\n")
            f.write("---\n\n")
            f.write(f"*Report generated: {datetime.now().isoformat()}*\n")

        logger.info(f"Master report saved to {report_file}")
        print(f"\n✅ Review report generated: {report_file}")
        print(f"\nPlease review this file before proceeding.")

    def generate_page_previews(self, pages: List[SanitizedPage]):
        """Generate individual page preview files.

        Args:
            pages: List of SanitizedPage objects
        """
        logger.info("Generating individual page previews")

        for page in pages:
            # Create safe filename
            safe_title = "".join(
                c if c.isalnum() or c in (' ', '-', '_') else '_'
                for c in page.title
            )[:50]

            preview_file = Config.REVIEW_PAGES_DIR / f"{safe_title}_{page.page_id[:8]}.md"

            with open(preview_file, 'w', encoding='utf-8') as f:
                f.write(f"# {page.sanitized_title}\n\n")
                f.write(f"**Original Title:** {page.title}\n\n")
                f.write(f"**Page URL:** {page.url}\n\n")
                f.write(f"**PII Detected:** {page.pii_count}\n\n")
                f.write("---\n\n")

                # Properties
                if page.sanitized_properties:
                    f.write("## Properties\n\n")
                    for key, value in page.sanitized_properties.items():
                        f.write(f"- **{key}:** {value}\n")
                    f.write("\n")

                # Content
                f.write("## Content\n\n")
                f.write(page.sanitized_content)
                f.write("\n\n")

                # Google Docs
                if page.google_docs:
                    f.write("## Google Docs\n\n")
                    for doc in page.google_docs:
                        f.write(f"### {doc['title']}\n\n")
                        f.write(doc['content'])
                        f.write("\n\n")

        logger.info(f"Generated {len(pages)} page previews in {Config.REVIEW_PAGES_DIR}")


def main():
    """Main review generation function."""
    # Setup
    Config.setup_logging()

    print("\n" + "="*60)
    print("GENERATING REVIEW REPORT")
    print("="*60)

    # Load sanitized data
    generator = ReviewGenerator()
    pages = generator.load_sanitized_data()

    # Generate reports
    generator.generate_master_report(pages)
    generator.generate_page_previews(pages)

    print("\n" + "="*60)
    print("REVIEW GENERATION COMPLETE")
    print("="*60)
    print(f"\nReview files saved to: {Config.REVIEW_DATA_DIR}")
    print(f"\nMaster report: {Config.REVIEW_DATA_DIR / 'review_report.md'}")
    print(f"Individual pages: {Config.REVIEW_PAGES_DIR}")
    print("\n📋 Please review the report before generating LLM-ready output.")


if __name__ == '__main__':
    main()
