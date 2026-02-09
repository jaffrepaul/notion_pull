"""Extract content from Notion database and Google Docs."""

import json
import logging
from pathlib import Path
from typing import List
from tqdm import tqdm

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))
from config import Config

from .notion_api import NotionClient
from .google_docs_client import GoogleDocsClient
from .models import NotionPage


logger = logging.getLogger(__name__)


class NotionExtractor:
    """Orchestrates extraction from Notion and Google Docs."""

    def __init__(self):
        """Initialize the extractor with API clients."""
        Config.ensure_directories()

        self.notion_client = NotionClient(Config.NOTION_API_TOKEN)
        self.google_docs_client = GoogleDocsClient(Config.GOOGLE_CREDENTIALS_PATH)

    def extract_all(self, fetch_google_docs: bool = True) -> List[NotionPage]:
        """Extract all pages from the Notion database.

        Args:
            fetch_google_docs: If True, also fetch Google Docs content

        Returns:
            List of NotionPage objects
        """
        logger.info("Starting extraction from Notion database")

        # Query database for all pages
        raw_pages = self.notion_client.query_database(Config.NOTION_DATABASE_ID)
        logger.info(f"Found {len(raw_pages)} pages in database")

        # Parse each page
        pages = []
        print(f"\nParsing {len(raw_pages)} Notion pages...")

        for raw_page in tqdm(raw_pages, desc="Parsing pages"):
            try:
                page = self.notion_client.parse_page(raw_page)
                pages.append(page)
            except Exception as e:
                logger.error(f"Failed to parse page {raw_page.get('id')}: {e}")
                # Continue with other pages
                continue

        logger.info(f"Successfully parsed {len(pages)} pages")

        # Fetch Google Docs if requested
        if fetch_google_docs:
            self._fetch_google_docs_for_pages(pages)

        return pages

    def _fetch_google_docs_for_pages(self, pages: List[NotionPage]):
        """Fetch Google Docs content for all pages.

        Args:
            pages: List of NotionPage objects
        """
        logger.info("Fetching Google Docs content")

        # Collect all Google Docs URLs
        total_docs = 0
        for page in pages:
            if hasattr(page, '_google_docs_urls'):
                total_docs += len(page._google_docs_urls)

        if total_docs == 0:
            logger.info("No Google Docs links found in pages")
            return

        print(f"\nFetching {total_docs} Google Docs...")

        # Fetch docs for each page
        for page in tqdm(pages, desc="Fetching Google Docs"):
            if not hasattr(page, '_google_docs_urls') or not page._google_docs_urls:
                continue

            try:
                google_docs = self.google_docs_client.fetch_multiple_documents(
                    page._google_docs_urls,
                    continue_on_error=True
                )
                page.google_docs = google_docs

                # Log any errors
                for doc in google_docs:
                    if doc.error:
                        logger.warning(
                            f"Failed to fetch Google Doc for page '{page.title}': "
                            f"{doc.error}"
                        )

            except Exception as e:
                logger.error(
                    f"Error fetching Google Docs for page '{page.title}': {e}"
                )

        successful_docs = sum(
            1 for page in pages
            for doc in page.google_docs
            if not doc.error
        )
        failed_docs = total_docs - successful_docs

        logger.info(
            f"Fetched {successful_docs} Google Docs successfully, "
            f"{failed_docs} failed"
        )

    def save_raw_data(self, pages: List[NotionPage]):
        """Save raw extracted data to JSON files.

        Args:
            pages: List of NotionPage objects
        """
        logger.info("Saving raw data to disk")

        # Save all pages to a single JSON file
        output_file = Config.RAW_DATA_DIR / 'all_pages.json'

        pages_data = [page.to_dict() for page in pages]

        with open(output_file, 'w', encoding='utf-8') as f:
            json.dump(pages_data, f, indent=2, ensure_ascii=False)

        logger.info(f"Saved {len(pages)} pages to {output_file}")

        # Also save individual page files for easier inspection
        for page in pages:
            # Create safe filename from page title
            safe_title = "".join(
                c if c.isalnum() or c in (' ', '-', '_') else '_'
                for c in page.title
            )[:50]  # Limit length

            page_file = Config.RAW_DATA_DIR / f"{safe_title}_{page.page_id[:8]}.json"

            with open(page_file, 'w', encoding='utf-8') as f:
                json.dump(page.to_dict(), f, indent=2, ensure_ascii=False)

        logger.info(f"Saved individual page files to {Config.RAW_DATA_DIR}")

    def load_raw_data(self) -> List[NotionPage]:
        """Load previously extracted raw data.

        Returns:
            List of NotionPage objects
        """
        input_file = Config.RAW_DATA_DIR / 'all_pages.json'

        if not input_file.exists():
            raise FileNotFoundError(
                f"Raw data file not found: {input_file}. "
                "Please run extraction first."
            )

        logger.info(f"Loading raw data from {input_file}")

        with open(input_file, 'r', encoding='utf-8') as f:
            pages_data = json.load(f)

        # Convert back to NotionPage objects
        pages = []
        for page_data in pages_data:
            # Reconstruct GoogleDocContent objects
            from .models import GoogleDocContent
            google_docs = []
            for doc_data in page_data.get('google_docs', []):
                google_docs.append(GoogleDocContent(
                    doc_id=doc_data['doc_id'],
                    doc_url=doc_data['doc_url'],
                    title=doc_data['title'],
                    content=doc_data['content'],
                    error=doc_data.get('error')
                ))

            page = NotionPage(
                page_id=page_data['page_id'],
                url=page_data['url'],
                title=page_data['title'],
                properties=page_data['properties'],
                content_blocks=page_data['content_blocks'],
                plain_text_content=page_data['plain_text_content'],
                google_docs=google_docs,
                created_time=page_data.get('created_time'),
                last_edited_time=page_data.get('last_edited_time')
            )
            pages.append(page)

        logger.info(f"Loaded {len(pages)} pages from raw data")
        return pages


def main():
    """Main extraction function."""
    # Setup
    Config.setup_logging()
    Config.validate()

    # Extract
    extractor = NotionExtractor()

    print("\n" + "="*60)
    print("NOTION CONTENT EXTRACTION")
    print("="*60)

    pages = extractor.extract_all(fetch_google_docs=True)

    # Save
    extractor.save_raw_data(pages)

    print("\n" + "="*60)
    print("EXTRACTION COMPLETE")
    print("="*60)
    print(f"\nExtracted {len(pages)} pages")
    print(f"Data saved to: {Config.RAW_DATA_DIR}")

    # Summary
    total_google_docs = sum(len(page.google_docs) for page in pages)
    successful_docs = sum(
        1 for page in pages
        for doc in page.google_docs
        if not doc.error
    )

    print(f"\nGoogle Docs: {successful_docs}/{total_google_docs} fetched successfully")
    print("\nNext step: Run sanitization to detect and remove PII")
    print("  python main.py sanitize")


if __name__ == '__main__':
    main()
