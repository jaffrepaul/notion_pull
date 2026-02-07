"""Configuration management for Notion PII Pipeline."""

import os
import sys
from pathlib import Path
from dotenv import load_dotenv

# Load environment variables from .env file
load_dotenv()


class Config:
    """Application configuration."""

    # Notion API Configuration
    NOTION_API_TOKEN = os.getenv('NOTION_API_TOKEN')
    NOTION_DATABASE_ID = os.getenv('NOTION_DATABASE_ID')

    # Google Cloud Configuration
    GOOGLE_CREDENTIALS_PATH = os.getenv('GOOGLE_CREDENTIALS_PATH', './google_credentials.json')

    # Logging
    LOG_LEVEL = os.getenv('LOG_LEVEL', 'INFO')

    # Directory paths
    BASE_DIR = Path(__file__).parent
    DATA_DIR = BASE_DIR / 'data'
    RAW_DATA_DIR = DATA_DIR / 'raw'
    SANITIZED_DATA_DIR = DATA_DIR / 'sanitized'
    REVIEW_DATA_DIR = DATA_DIR / 'review'
    REVIEW_PAGES_DIR = REVIEW_DATA_DIR / 'pages'
    LLM_READY_DIR = DATA_DIR / 'llm_ready'
    LLM_PAGES_DIR = LLM_READY_DIR / 'pages'
    TEMPLATES_DIR = BASE_DIR / 'templates'

    @classmethod
    def validate(cls):
        """Validate that all required configuration is present."""
        errors = []

        # Check required environment variables
        if not cls.NOTION_API_TOKEN:
            errors.append(
                "NOTION_API_TOKEN is not set. "
                "Please add it to your .env file. "
                "Get your token from: https://www.notion.so/my-integrations"
            )
        elif not (cls.NOTION_API_TOKEN.startswith('secret_') or cls.NOTION_API_TOKEN.startswith('ntn_')):
            errors.append(
                "NOTION_API_TOKEN should start with 'secret_' or 'ntn_'. "
                "Please check your token."
            )

        if not cls.NOTION_DATABASE_ID:
            errors.append(
                "NOTION_DATABASE_ID is not set. "
                "Please add it to your .env file. "
                "Find it in your Notion database URL."
            )
        elif len(cls.NOTION_DATABASE_ID.replace('-', '')) != 32:
            errors.append(
                "NOTION_DATABASE_ID should be 32 characters (without dashes). "
                "Please check your database ID."
            )

        # Check Google credentials file exists (if path is set)
        if cls.GOOGLE_CREDENTIALS_PATH:
            creds_path = Path(cls.GOOGLE_CREDENTIALS_PATH)
            if not creds_path.exists():
                errors.append(
                    f"Google credentials file not found at: {cls.GOOGLE_CREDENTIALS_PATH}. "
                    "Please download your service account JSON and update GOOGLE_CREDENTIALS_PATH."
                )

        if errors:
            print("Configuration Errors:")
            for i, error in enumerate(errors, 1):
                print(f"\n{i}. {error}")
            print("\nPlease fix these errors before continuing.")
            print("See README.md for setup instructions.")
            sys.exit(1)

        return True

    @classmethod
    def ensure_directories(cls):
        """Create necessary directories if they don't exist."""
        directories = [
            cls.DATA_DIR,
            cls.RAW_DATA_DIR,
            cls.SANITIZED_DATA_DIR,
            cls.REVIEW_DATA_DIR,
            cls.REVIEW_PAGES_DIR,
            cls.LLM_READY_DIR,
            cls.LLM_PAGES_DIR,
        ]

        for directory in directories:
            directory.mkdir(parents=True, exist_ok=True)

    @classmethod
    def setup_logging(cls):
        """Configure logging for the application."""
        import logging

        logging.basicConfig(
            level=getattr(logging, cls.LOG_LEVEL),
            format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
            datefmt='%Y-%m-%d %H:%M:%S'
        )

        return logging.getLogger('notion_pii_pipeline')


if __name__ == '__main__':
    # Test configuration
    print("Testing configuration...")
    print(f"Notion Token: {'✓ Set' if Config.NOTION_API_TOKEN else '✗ Not set'}")
    print(f"Database ID: {'✓ Set' if Config.NOTION_DATABASE_ID else '✗ Not set'}")
    print(f"Google Creds: {'✓ Found' if Path(Config.GOOGLE_CREDENTIALS_PATH).exists() else '✗ Not found'}")
    print("\nValidating...")
    Config.validate()
    print("✓ All configuration is valid!")
