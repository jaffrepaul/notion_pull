"""Notion API client wrapper."""

import re
import time
import logging
from typing import List, Dict, Any, Optional, Callable, TypeVar
from functools import wraps
from notion_client import Client
from notion_client.errors import APIResponseError
from .models import NotionPage


logger = logging.getLogger(__name__)

T = TypeVar('T')

# Retry configuration
MAX_RETRIES = 3
INITIAL_BACKOFF_SECONDS = 1.0
BACKOFF_MULTIPLIER = 2.0
RETRYABLE_STATUS_CODES = {429, 500, 502, 503, 504}


def retry_with_backoff(
    max_retries: int = MAX_RETRIES,
    initial_backoff: float = INITIAL_BACKOFF_SECONDS,
    backoff_multiplier: float = BACKOFF_MULTIPLIER,
) -> Callable:
    """Decorator for retrying API calls with exponential backoff.

    Args:
        max_retries: Maximum number of retry attempts
        initial_backoff: Initial backoff time in seconds
        backoff_multiplier: Multiplier for each subsequent retry

    Returns:
        Decorated function with retry logic
    """
    def decorator(func: Callable[..., T]) -> Callable[..., T]:
        @wraps(func)
        def wrapper(*args, **kwargs) -> T:
            last_exception = None
            backoff = initial_backoff

            for attempt in range(max_retries + 1):
                try:
                    return func(*args, **kwargs)
                except APIResponseError as e:
                    last_exception = e
                    # Check if error is retryable
                    if e.status not in RETRYABLE_STATUS_CODES:
                        raise

                    if attempt < max_retries:
                        logger.warning(
                            f"API error (status {e.status}), "
                            f"retrying in {backoff:.1f}s (attempt {attempt + 1}/{max_retries})"
                        )
                        time.sleep(backoff)
                        backoff *= backoff_multiplier
                    else:
                        logger.error(f"Max retries exceeded for API call")
                        raise
                except Exception as e:
                    # For network errors or other transient issues
                    last_exception = e
                    if attempt < max_retries:
                        logger.warning(
                            f"Error: {e}, "
                            f"retrying in {backoff:.1f}s (attempt {attempt + 1}/{max_retries})"
                        )
                        time.sleep(backoff)
                        backoff *= backoff_multiplier
                    else:
                        raise

            # Should not reach here, but just in case
            if last_exception:
                raise last_exception

        return wrapper
    return decorator


class NotionClient:
    """Wrapper around the Notion API client."""

    def __init__(self, api_token: str):
        """Initialize the Notion client.

        Args:
            api_token: Notion integration token
        """
        self.client = Client(auth=api_token)
        logger.info("Notion client initialized")

    def query_database(self, database_id: str) -> List[Dict[str, Any]]:
        """Query a database and return all pages.

        Args:
            database_id: The ID of the database to query

        Returns:
            List of page objects from the database
        """
        logger.info(f"Querying database: {database_id}")
        pages = []
        has_more = True
        start_cursor = None

        try:
            while has_more:
                response = self._query_database_page(database_id, start_cursor)

                pages.extend(response['results'])
                has_more = response['has_more']
                start_cursor = response.get('next_cursor')

                logger.info(f"Retrieved {len(response['results'])} pages (total: {len(pages)})")

            logger.info(f"Successfully retrieved {len(pages)} total pages from database")
            return pages

        except Exception as e:
            logger.error(f"Error querying database: {e}")
            raise

    @retry_with_backoff()
    def _query_database_page(self, database_id: str, start_cursor: Optional[str]) -> Dict[str, Any]:
        """Query a single page of results from the database with retry logic."""
        return self.client.databases.query(
            database_id=database_id,
            start_cursor=start_cursor
        )

    def get_page_content(self, page_id: str) -> List[Dict[str, Any]]:
        """Retrieve all content blocks from a page.

        Args:
            page_id: The ID of the page

        Returns:
            List of block objects
        """
        logger.debug(f"Retrieving content for page: {page_id}")
        blocks = []
        has_more = True
        start_cursor = None

        try:
            while has_more:
                response = self._get_blocks_page(page_id, start_cursor)

                blocks.extend(response['results'])
                has_more = response['has_more']
                start_cursor = response.get('next_cursor')

            return blocks

        except Exception as e:
            logger.error(f"Error retrieving page content: {e}")
            raise

    @retry_with_backoff()
    def _get_blocks_page(self, block_id: str, start_cursor: Optional[str]) -> Dict[str, Any]:
        """Get a single page of blocks with retry logic."""
        return self.client.blocks.children.list(
            block_id=block_id,
            start_cursor=start_cursor
        )

    def extract_text_from_blocks(self, blocks: List[Dict[str, Any]]) -> str:
        """Extract plain text from Notion blocks.

        Args:
            blocks: List of Notion block objects

        Returns:
            Plain text content concatenated from all blocks
        """
        text_parts = []

        for block in blocks:
            block_type = block.get('type')
            block_data = block.get(block_type, {})

            # Extract text from rich_text arrays
            if 'rich_text' in block_data:
                for text_obj in block_data['rich_text']:
                    if 'plain_text' in text_obj:
                        text_parts.append(text_obj['plain_text'])

            # Handle specific block types
            elif block_type == 'code':
                code_data = block_data.get('rich_text', [])
                for text_obj in code_data:
                    text_parts.append(text_obj.get('plain_text', ''))

            # Recursively extract from child blocks if they exist
            if block.get('has_children'):
                try:
                    child_blocks = self.get_page_content(block['id'])
                    child_text = self.extract_text_from_blocks(child_blocks)
                    if child_text:
                        text_parts.append(child_text)
                except Exception as e:
                    logger.warning(f"Could not retrieve child blocks: {e}")

        return '\n'.join(text_parts)

    def extract_properties(self, page: Dict[str, Any]) -> Dict[str, Any]:
        """Extract property values from a page.

        Args:
            page: Notion page object

        Returns:
            Dictionary of property names to their values
        """
        properties = {}
        raw_properties = page.get('properties', {})

        for prop_name, prop_data in raw_properties.items():
            prop_type = prop_data.get('type')

            try:
                if prop_type == 'title':
                    title_parts = prop_data.get('title', [])
                    properties[prop_name] = ''.join(
                        part.get('plain_text', '') for part in title_parts
                    )

                elif prop_type == 'rich_text':
                    text_parts = prop_data.get('rich_text', [])
                    properties[prop_name] = ''.join(
                        part.get('plain_text', '') for part in text_parts
                    )

                elif prop_type == 'number':
                    properties[prop_name] = prop_data.get('number')

                elif prop_type == 'select':
                    select_data = prop_data.get('select')
                    properties[prop_name] = select_data.get('name') if select_data else None

                elif prop_type == 'multi_select':
                    multi_select = prop_data.get('multi_select', [])
                    properties[prop_name] = [item.get('name') for item in multi_select]

                elif prop_type == 'date':
                    date_data = prop_data.get('date')
                    if date_data:
                        properties[prop_name] = {
                            'start': date_data.get('start'),
                            'end': date_data.get('end')
                        }

                elif prop_type == 'people':
                    people = prop_data.get('people', [])
                    properties[prop_name] = [
                        person.get('name', person.get('id')) for person in people
                    ]

                elif prop_type == 'email':
                    properties[prop_name] = prop_data.get('email')

                elif prop_type == 'phone_number':
                    properties[prop_name] = prop_data.get('phone_number')

                elif prop_type == 'url':
                    properties[prop_name] = prop_data.get('url')

                elif prop_type == 'checkbox':
                    properties[prop_name] = prop_data.get('checkbox')

                else:
                    # For unsupported types, store the raw data
                    properties[prop_name] = str(prop_data)

            except Exception as e:
                logger.warning(f"Error extracting property '{prop_name}': {e}")
                properties[prop_name] = None

        return properties

    def get_page_title(self, page: Dict[str, Any]) -> str:
        """Extract the title from a page.

        Args:
            page: Notion page object

        Returns:
            Page title
        """
        properties = page.get('properties', {})

        # Look for title property
        for prop_name, prop_data in properties.items():
            if prop_data.get('type') == 'title':
                title_parts = prop_data.get('title', [])
                title = ''.join(part.get('plain_text', '') for part in title_parts)
                return title or 'Untitled'

        return 'Untitled'

    def extract_google_docs_links(self, blocks: List[Dict[str, Any]]) -> List[str]:
        """Extract Google Docs URLs from blocks.

        Args:
            blocks: List of Notion block objects

        Returns:
            List of Google Docs URLs
        """
        google_docs_pattern = r'https://docs\.google\.com/document/d/([a-zA-Z0-9_-]+)'
        urls = set()

        for block in blocks:
            block_type = block.get('type')
            block_data = block.get(block_type, {})

            # Check rich_text for links
            if 'rich_text' in block_data:
                for text_obj in block_data['rich_text']:
                    # Check if there's a link
                    if text_obj.get('href'):
                        href = text_obj['href']
                        if 'docs.google.com/document' in href:
                            urls.add(href)

                    # Check plain text for URLs
                    plain_text = text_obj.get('plain_text', '')
                    matches = re.findall(google_docs_pattern, plain_text)
                    for match in matches:
                        urls.add(f'https://docs.google.com/document/d/{match}')

            # Check URL blocks
            elif block_type == 'bookmark' and 'url' in block_data:
                url = block_data['url']
                if 'docs.google.com/document' in url:
                    urls.add(url)

            # Recursively check child blocks
            if block.get('has_children'):
                try:
                    child_blocks = self.get_page_content(block['id'])
                    child_urls = self.extract_google_docs_links(child_blocks)
                    urls.update(child_urls)
                except Exception as e:
                    logger.warning(f"Could not check child blocks for links: {e}")

        return list(urls)

    def parse_page(self, page: Dict[str, Any]) -> NotionPage:
        """Parse a Notion page into a NotionPage object.

        Args:
            page: Raw Notion page object

        Returns:
            NotionPage object
        """
        page_id = page['id']
        logger.info(f"Parsing page: {page_id}")

        # Get basic info
        title = self.get_page_title(page)
        url = page.get('url', f"https://notion.so/{page_id.replace('-', '')}")
        properties = self.extract_properties(page)

        # Get content
        blocks = self.get_page_content(page_id)
        plain_text = self.extract_text_from_blocks(blocks)

        # Extract Google Docs links from content blocks
        google_docs_urls = self.extract_google_docs_links(blocks)

        # Also extract Google Docs URLs from properties (Gemini Notes contain call summaries)
        for prop_name in ['Gemini Notes']:
            prop_value = properties.get(prop_name)
            if prop_value and isinstance(prop_value, str):
                if 'docs.google.com/document' in prop_value:
                    google_docs_urls.append(prop_value)

        notion_page = NotionPage(
            page_id=page_id,
            url=url,
            title=title,
            properties=properties,
            content_blocks=blocks,
            plain_text_content=plain_text,
            google_docs=[],  # Will be populated by google_docs_client
            created_time=page.get('created_time'),
            last_edited_time=page.get('last_edited_time'),
            _google_docs_urls=google_docs_urls  # Store URLs for later fetching
        )

        logger.info(f"Parsed page '{title}' with {len(blocks)} blocks, {len(google_docs_urls)} Google Docs links")
        return notion_page
