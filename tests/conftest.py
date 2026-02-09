"""Pytest configuration and shared fixtures."""

import pytest
import sys
from pathlib import Path

# Add the project root to the Python path for imports
PROJECT_ROOT = Path(__file__).parent.parent
sys.path.insert(0, str(PROJECT_ROOT))


def pytest_configure(config):
    """Configure custom markers."""
    config.addinivalue_line(
        "markers", "slow: marks tests as slow (deselect with '-m \"not slow\"')"
    )


@pytest.fixture(scope="session")
def project_root():
    """Return the project root directory."""
    return PROJECT_ROOT


@pytest.fixture
def sample_notion_page():
    """Create a sample NotionPage for testing."""
    from core.models import NotionPage

    return NotionPage(
        page_id="test-page-123",
        url="https://notion.so/test-page",
        title="Test Meeting with John Smith",
        properties={
            "Date": {"start": "2024-01-15"},
            "Attendees": ["John Smith", "Jane Doe"],
            "Status": "Completed"
        },
        content_blocks=[],
        plain_text_content="Meeting notes: John Smith discussed the project timeline.",
        google_docs=[]
    )


@pytest.fixture
def sample_detections():
    """Create sample PII detections for testing."""
    from core.models import PIIDetection

    return [
        PIIDetection(
            entity_type="PERSON",
            text="John Smith",
            start=0,
            end=10,
            confidence=0.95,
            context="Meeting notes: John Smith discussed",
            location="content"
        ),
        PIIDetection(
            entity_type="EMAIL_ADDRESS",
            text="john.smith@example.com",
            start=50,
            end=72,
            confidence=1.0,
            context="Contact: john.smith@example.com",
            location="content"
        )
    ]
