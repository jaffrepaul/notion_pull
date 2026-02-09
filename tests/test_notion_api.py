"""Tests for Notion API client with mocks."""

import pytest
from unittest.mock import Mock, patch, MagicMock
import time


class TestNotionClientRetry:
    """Test API retry logic."""

    def test_retry_on_rate_limit(self):
        """Test that rate limit errors trigger retry."""
        from core.notion_api import retry_with_backoff
        from notion_client.errors import APIResponseError

        call_count = 0

        @retry_with_backoff(max_retries=2, initial_backoff=0.01)
        def flaky_function():
            nonlocal call_count
            call_count += 1
            if call_count < 2:
                error = APIResponseError(
                    response=Mock(status_code=429),
                    message="Rate limited",
                    code="rate_limited"
                )
                error.status = 429
                raise error
            return "success"

        result = flaky_function()

        assert result == "success"
        assert call_count == 2

    def test_no_retry_on_client_error(self):
        """Test that client errors (4xx) don't trigger retry."""
        from core.notion_api import retry_with_backoff
        from notion_client.errors import APIResponseError

        call_count = 0

        @retry_with_backoff(max_retries=2, initial_backoff=0.01)
        def failing_function():
            nonlocal call_count
            call_count += 1
            error = APIResponseError(
                response=Mock(status_code=400),
                message="Bad request",
                code="validation_error"
            )
            error.status = 400
            raise error

        with pytest.raises(APIResponseError):
            failing_function()

        # Should not retry on 400
        assert call_count == 1

    def test_retry_on_server_error(self):
        """Test that server errors (5xx) trigger retry."""
        from core.notion_api import retry_with_backoff
        from notion_client.errors import APIResponseError

        call_count = 0

        @retry_with_backoff(max_retries=2, initial_backoff=0.01)
        def flaky_server():
            nonlocal call_count
            call_count += 1
            if call_count < 3:
                error = APIResponseError(
                    response=Mock(status_code=500),
                    message="Server error",
                    code="internal_server_error"
                )
                error.status = 500
                raise error
            return "recovered"

        result = flaky_server()

        assert result == "recovered"
        assert call_count == 3

    def test_max_retries_exceeded(self):
        """Test that exception is raised after max retries."""
        from core.notion_api import retry_with_backoff
        from notion_client.errors import APIResponseError

        call_count = 0

        @retry_with_backoff(max_retries=2, initial_backoff=0.01)
        def always_fails():
            nonlocal call_count
            call_count += 1
            error = APIResponseError(
                response=Mock(status_code=503),
                message="Service unavailable",
                code="service_unavailable"
            )
            error.status = 503
            raise error

        with pytest.raises(APIResponseError):
            always_fails()

        # Initial attempt + 2 retries = 3 calls
        assert call_count == 3


class TestNotionClientParsing:
    """Test Notion API response parsing."""

    @pytest.fixture
    def mock_client(self):
        """Create a mock Notion client."""
        with patch('core.notion_api.Client') as MockClient:
            mock = Mock()
            MockClient.return_value = mock
            yield mock

    def test_get_page_title(self, mock_client):
        """Test extracting page title from properties."""
        from core.notion_api import NotionClient

        client = NotionClient("test-token")

        page = {
            'properties': {
                'Name': {
                    'type': 'title',
                    'title': [{'plain_text': 'My Page Title'}]
                }
            }
        }

        title = client.get_page_title(page)
        assert title == "My Page Title"

    def test_get_page_title_empty(self, mock_client):
        """Test extracting title when empty."""
        from core.notion_api import NotionClient

        client = NotionClient("test-token")

        page = {
            'properties': {
                'Name': {
                    'type': 'title',
                    'title': []
                }
            }
        }

        title = client.get_page_title(page)
        assert title == "Untitled"

    def test_extract_properties_various_types(self, mock_client):
        """Test extracting various property types."""
        from core.notion_api import NotionClient

        client = NotionClient("test-token")

        page = {
            'properties': {
                'Title': {
                    'type': 'title',
                    'title': [{'plain_text': 'Test'}]
                },
                'Description': {
                    'type': 'rich_text',
                    'rich_text': [{'plain_text': 'A description'}]
                },
                'Count': {
                    'type': 'number',
                    'number': 42
                },
                'Status': {
                    'type': 'select',
                    'select': {'name': 'Active'}
                },
                'Tags': {
                    'type': 'multi_select',
                    'multi_select': [{'name': 'Tag1'}, {'name': 'Tag2'}]
                },
                'Email': {
                    'type': 'email',
                    'email': 'test@example.com'
                },
                'Done': {
                    'type': 'checkbox',
                    'checkbox': True
                }
            }
        }

        props = client.extract_properties(page)

        assert props['Title'] == 'Test'
        assert props['Description'] == 'A description'
        assert props['Count'] == 42
        assert props['Status'] == 'Active'
        assert props['Tags'] == ['Tag1', 'Tag2']
        assert props['Email'] == 'test@example.com'
        assert props['Done'] is True

    def test_extract_google_docs_links(self, mock_client):
        """Test extracting Google Docs URLs from blocks."""
        from core.notion_api import NotionClient

        client = NotionClient("test-token")
        # Mock the get_page_content to avoid recursion
        client.get_page_content = Mock(return_value=[])

        blocks = [
            {
                'type': 'paragraph',
                'paragraph': {
                    'rich_text': [
                        {
                            'href': 'https://docs.google.com/document/d/abc123',
                            'plain_text': 'Meeting notes'
                        }
                    ]
                },
                'has_children': False
            },
            {
                'type': 'bookmark',
                'bookmark': {
                    'url': 'https://docs.google.com/document/d/def456'
                },
                'has_children': False
            }
        ]

        urls = client.extract_google_docs_links(blocks)

        assert len(urls) == 2
        assert 'https://docs.google.com/document/d/abc123' in urls
        assert 'https://docs.google.com/document/d/def456' in urls

    def test_extract_text_from_blocks(self, mock_client):
        """Test extracting plain text from blocks."""
        from core.notion_api import NotionClient

        client = NotionClient("test-token")
        # Mock get_page_content to avoid recursion
        client.get_page_content = Mock(return_value=[])

        blocks = [
            {
                'type': 'paragraph',
                'paragraph': {
                    'rich_text': [
                        {'plain_text': 'First paragraph.'}
                    ]
                },
                'has_children': False
            },
            {
                'type': 'heading_1',
                'heading_1': {
                    'rich_text': [
                        {'plain_text': 'Heading'}
                    ]
                },
                'has_children': False
            }
        ]

        text = client.extract_text_from_blocks(blocks)

        assert 'First paragraph.' in text
        assert 'Heading' in text


class TestNotionClientIntegration:
    """Integration tests (require actual API access - skipped by default)."""

    @pytest.mark.skip(reason="Requires actual Notion API access")
    def test_query_database_real(self):
        """Test querying a real database."""
        import os
        from core.notion_api import NotionClient

        token = os.environ.get('NOTION_API_TOKEN')
        db_id = os.environ.get('NOTION_DATABASE_ID')

        if not token or not db_id:
            pytest.skip("Notion credentials not configured")

        client = NotionClient(token)
        pages = client.query_database(db_id)

        assert isinstance(pages, list)
