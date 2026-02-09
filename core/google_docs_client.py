"""Google Docs API client wrapper."""

import re
import logging
from typing import List, Optional
from pathlib import Path
from datetime import datetime

from google.oauth2 import service_account
from googleapiclient.discovery import build
from googleapiclient.errors import HttpError

from .models import GoogleDocContent


logger = logging.getLogger(__name__)


class GoogleDocsClient:
    """Wrapper around the Google Docs API client."""

    SCOPES = ['https://www.googleapis.com/auth/documents.readonly']

    def __init__(self, credentials_path: str):
        """Initialize the Google Docs client.

        Args:
            credentials_path: Path to service account JSON credentials
        """
        self.credentials_path = Path(credentials_path)

        if not self.credentials_path.exists():
            raise FileNotFoundError(
                f"Google credentials file not found: {credentials_path}"
            )

        try:
            credentials = service_account.Credentials.from_service_account_file(
                str(self.credentials_path),
                scopes=self.SCOPES
            )
            self.service = build('docs', 'v1', credentials=credentials)
            logger.info("Google Docs client initialized")

        except Exception as e:
            logger.error(f"Failed to initialize Google Docs client: {e}")
            raise

    def extract_doc_id_from_url(self, url: str) -> Optional[str]:
        """Extract document ID from a Google Docs URL.

        Args:
            url: Google Docs URL

        Returns:
            Document ID or None if not found
        """
        patterns = [
            r'docs\.google\.com/document/d/([a-zA-Z0-9_-]+)',
            r'/d/([a-zA-Z0-9_-]+)',
        ]

        for pattern in patterns:
            match = re.search(pattern, url)
            if match:
                return match.group(1)

        return None

    def fetch_document(self, doc_url: str) -> GoogleDocContent:
        """Fetch content from a Google Doc.

        Args:
            doc_url: URL of the Google Doc

        Returns:
            GoogleDocContent object with the document content
        """
        doc_id = self.extract_doc_id_from_url(doc_url)

        if not doc_id:
            error_msg = f"Could not extract document ID from URL: {doc_url}"
            logger.error(error_msg)
            return GoogleDocContent(
                doc_id="",
                doc_url=doc_url,
                title="",
                content="",
                error=error_msg
            )

        logger.info(f"Fetching Google Doc: {doc_id}")

        try:
            # Get the document
            document = self.service.documents().get(documentId=doc_id).execute()

            title = document.get('title', 'Untitled')
            content = self._extract_text_from_document(document)

            logger.info(f"Successfully fetched '{title}' ({len(content)} characters)")

            return GoogleDocContent(
                doc_id=doc_id,
                doc_url=doc_url,
                title=title,
                content=content
            )

        except HttpError as e:
            error_msg = f"HTTP error fetching document: {e}"
            logger.error(error_msg)

            if e.resp.status == 403:
                error_msg = (
                    f"Access denied to document {doc_id}. "
                    "Please share the document with your service account email. "
                    f"Error: {e}"
                )
            elif e.resp.status == 404:
                error_msg = f"Document not found: {doc_id}. Error: {e}"

            return GoogleDocContent(
                doc_id=doc_id,
                doc_url=doc_url,
                title="",
                content="",
                error=error_msg
            )

        except Exception as e:
            error_msg = f"Unexpected error fetching document: {e}"
            logger.error(error_msg)
            return GoogleDocContent(
                doc_id=doc_id,
                doc_url=doc_url,
                title="",
                content="",
                error=error_msg
            )

    def _extract_text_from_document(self, document: dict) -> str:
        """Extract plain text from a Google Docs document.

        Args:
            document: Document object from Google Docs API

        Returns:
            Plain text content
        """
        content_parts = []

        body = document.get('body', {})
        content = body.get('content', [])

        for element in content:
            text = self._extract_text_from_element(element)
            if text:
                content_parts.append(text)

        return '\n'.join(content_parts)

    def _extract_text_from_element(self, element: dict) -> str:
        """Recursively extract text from a document element.

        Args:
            element: Document element from Google Docs API

        Returns:
            Text content
        """
        text_parts = []

        # Extract from paragraph
        if 'paragraph' in element:
            paragraph = element['paragraph']
            elements = paragraph.get('elements', [])

            for elem in elements:
                if 'textRun' in elem:
                    text_run = elem['textRun']
                    content = text_run.get('content', '')
                    text_parts.append(content)

        # Extract from table
        elif 'table' in element:
            table = element['table']
            for row in table.get('tableRows', []):
                for cell in row.get('tableCells', []):
                    for cell_element in cell.get('content', []):
                        cell_text = self._extract_text_from_element(cell_element)
                        if cell_text:
                            text_parts.append(cell_text)

        # Extract from table of contents
        elif 'tableOfContents' in element:
            toc = element['tableOfContents']
            for toc_element in toc.get('content', []):
                toc_text = self._extract_text_from_element(toc_element)
                if toc_text:
                    text_parts.append(toc_text)

        return ''.join(text_parts)

    def fetch_multiple_documents(
        self,
        doc_urls: List[str],
        continue_on_error: bool = True
    ) -> List[GoogleDocContent]:
        """Fetch multiple Google Docs.

        Args:
            doc_urls: List of Google Docs URLs
            continue_on_error: If True, continue fetching even if some docs fail

        Returns:
            List of GoogleDocContent objects
        """
        logger.info(f"Fetching {len(doc_urls)} Google Docs")
        results = []

        for i, url in enumerate(doc_urls, 1):
            logger.info(f"Fetching document {i}/{len(doc_urls)}")

            try:
                doc_content = self.fetch_document(url)
                results.append(doc_content)

                if doc_content.error:
                    logger.warning(f"Error with document {i}: {doc_content.error}")
                    if not continue_on_error:
                        break

            except Exception as e:
                logger.error(f"Failed to fetch document {i}: {e}")
                if not continue_on_error:
                    raise

        successful = sum(1 for doc in results if not doc.error)
        failed = len(results) - successful

        logger.info(
            f"Fetched {successful} documents successfully, "
            f"{failed} failed"
        )

        return results
