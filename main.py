"""Main orchestrator for Notion PII Pipeline."""

import sys
import argparse
import logging
from pathlib import Path

from config import Config


def setup():
    """Setup the application."""
    Config.setup_logging()
    Config.ensure_directories()


def test_config():
    """Test configuration and API connections."""
    print("\n" + "="*60)
    print("CONFIGURATION TEST")
    print("="*60 + "\n")

    print("Testing configuration...")

    try:
        Config.validate()
        print("✅ Configuration is valid\n")

        # Test Notion API
        print("Testing Notion API connection...")
        from core.notion_api import NotionClient
        notion_client = NotionClient(Config.NOTION_API_TOKEN)
        print("✅ Notion API connection successful\n")

        # Test Google Docs API
        print("Testing Google Docs API...")
        from core.google_docs_client import GoogleDocsClient
        google_client = GoogleDocsClient(Config.GOOGLE_CREDENTIALS_PATH)
        print("✅ Google Docs API connection successful\n")

        print("="*60)
        print("ALL TESTS PASSED")
        print("="*60)
        print("\nYou're ready to start extracting!")
        print("Run: python main.py extract")

    except Exception as e:
        print(f"\n❌ Configuration test failed: {e}")
        print("\nPlease fix the errors above before continuing.")
        sys.exit(1)


def extract():
    """Extract content from Notion."""
    from core.extract_notion import main as extract_main
    extract_main()


def sanitize():
    """Sanitize extracted content."""
    from core.sanitizer import main as sanitize_main
    sanitize_main()


def review():
    """Generate review report."""
    from core.generate_review import main as review_main
    review_main()


def prepare():
    """Prepare LLM-ready output."""
    from core.prepare_for_llm import main as prepare_main
    prepare_main()


def clean():
    """Clean all data directories."""
    import shutil

    print("\n" + "="*60)
    print("CLEANING DATA DIRECTORIES")
    print("="*60)

    response = input("\n⚠️  This will delete all extracted data. Continue? (yes/no): ")

    if response.lower() != 'yes':
        print("Cancelled.")
        return

    directories = [
        Config.RAW_DATA_DIR,
        Config.SANITIZED_DATA_DIR,
        Config.REVIEW_DATA_DIR,
        Config.LLM_READY_DIR,
    ]

    for directory in directories:
        if directory.exists():
            shutil.rmtree(directory)
            print(f"✓ Removed {directory}")

    # Recreate empty directories
    Config.ensure_directories()

    print("\n✅ All data directories cleaned!")
    print("You can now run a fresh extraction.")


def archive():
    """Archive current data to timestamped folder."""
    import shutil
    from datetime import datetime

    print("\n" + "="*60)
    print("ARCHIVING CURRENT DATA")
    print("="*60)

    # Check if there's data to archive
    if not Config.RAW_DATA_DIR.exists() or not list(Config.RAW_DATA_DIR.glob('*')):
        print("\n⚠️  No data to archive.")
        return

    # Create archive directory with timestamp
    timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
    archive_dir = Config.DATA_DIR / f'archive_{timestamp}'
    archive_dir.mkdir(exist_ok=True)

    # Move each data directory to archive
    directories = [
        ('raw', Config.RAW_DATA_DIR),
        ('sanitized', Config.SANITIZED_DATA_DIR),
        ('review', Config.REVIEW_DATA_DIR),
        ('llm_ready', Config.LLM_READY_DIR),
    ]

    for name, directory in directories:
        if directory.exists() and list(directory.glob('*')):
            dest = archive_dir / name
            shutil.move(str(directory), str(dest))
            print(f"✓ Archived {name}/ → {dest}")

    # Recreate empty directories
    Config.ensure_directories()

    print(f"\n✅ Data archived to: {archive_dir}")
    print("You can now run a fresh extraction.")


def embed():
    """Generate embeddings for call content."""
    from tools.embed_calls import embed_all_calls
    embed_all_calls()


def search(extra_args=None):
    """Search calls semantically."""
    import sys
    # Temporarily replace sys.argv for search_calls argparse
    if extra_args:
        original_argv = sys.argv
        sys.argv = ['search_calls.py'] + extra_args
    try:
        from tools.search_calls import main as search_main
        search_main()
    finally:
        if extra_args:
            sys.argv = original_argv


def run_all():
    """Run the complete pipeline."""
    print("\n" + "="*60)
    print("RUNNING COMPLETE PIPELINE")
    print("="*60)

    print("\n📥 Step 1: Extracting from Notion...")
    extract()

    print("\n\n🔍 Step 2: Detecting and sanitizing PII...")
    sanitize()

    print("\n\n📋 Step 3: Generating review report...")
    review()

    print("\n\n✅ Pipeline complete!")
    print("\nPlease review the report at:")
    print(f"  {Config.REVIEW_DATA_DIR / 'review_report.md'}")
    print("\nOnce you've reviewed and are satisfied, run:")
    print("  python main.py prepare")
    print("\nTo generate LLM-ready output.")


def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(
        description='Notion PII Pipeline - Extract, sanitize, and prepare Notion content for LLM',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Commands:
  test      Test configuration and API connections
  extract   Extract content from Notion database
  sanitize  Detect and sanitize PII in extracted content
  review    Generate review report for manual verification
  prepare   Prepare LLM-ready output files
  all       Run the complete pipeline (extract → sanitize → review)
  archive   Archive current data to timestamped folder
  clean     Delete all data (prompts for confirmation)
  embed     Generate embeddings for semantic search
  search    Search calls by natural language query

Examples:
  python main.py test           # Test your setup
  python main.py all            # Run full pipeline
  python main.py extract        # Extract from Notion only
  python main.py sanitize       # Sanitize extracted data
  python main.py review         # Generate review report
  python main.py prepare        # Prepare LLM output (after review)
  python main.py archive        # Save current run before new extraction
  python main.py clean          # Delete all data to start fresh
  python main.py embed          # Generate embeddings for semantic search
  python main.py search "query" # Search calls by natural language

Workflow:
  1. python main.py test        # Verify setup
  2. python main.py all         # Run extraction, sanitization, review
  3. Review the report manually
  4. python main.py prepare     # Generate LLM-ready files
  5. Copy sanitized content to your LLM
  6. python main.py archive     # Archive this run (optional)
  7. python main.py all         # Run new extraction
        """
    )

    parser.add_argument(
        'command',
        choices=['test', 'extract', 'sanitize', 'review', 'prepare', 'all', 'archive', 'clean', 'embed', 'search'],
        help='Command to execute'
    )

    parser.add_argument(
        '--skip-google-docs',
        action='store_true',
        help='Skip fetching Google Docs (extract command only)'
    )

    parser.add_argument(
        'extra_args',
        nargs='*',
        help='Additional arguments for search command'
    )

    args = parser.parse_args()

    # Setup
    setup()

    # Execute command
    commands = {
        'test': test_config,
        'extract': extract,
        'sanitize': sanitize,
        'review': review,
        'prepare': prepare,
        'all': run_all,
        'archive': archive,
        'clean': clean,
        'embed': embed,
        'search': search,
    }

    try:
        if args.command == 'search':
            search(args.extra_args)
        else:
            commands[args.command]()
    except KeyboardInterrupt:
        print("\n\n⚠️  Operation cancelled by user")
        sys.exit(1)
    except Exception as e:
        logger = logging.getLogger(__name__)
        logger.exception("Error executing command")
        print(f"\n\n❌ Error: {e}")
        print("\nSee logs above for details.")
        sys.exit(1)


if __name__ == '__main__':
    main()
