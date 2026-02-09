"""Prepare sanitized content for LLM consumption."""

import json
import logging
from pathlib import Path
from typing import List
from datetime import datetime

import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))
from config import Config

from .generate_review import ReviewGenerator


logger = logging.getLogger(__name__)


class LLMPreparer:
    """Prepares sanitized content for LLM consumption."""

    def __init__(self):
        """Initialize the LLM preparer."""
        Config.ensure_directories()

    def load_sanitized_pages(self):
        """Load sanitized pages."""
        generator = ReviewGenerator()
        return generator.load_sanitized_data()

    def generate_individual_files(self, pages):
        """Generate individual markdown files for each page.

        Args:
            pages: List of SanitizedPage objects
        """
        logger.info(f"Generating {len(pages)} individual markdown files")

        for i, page in enumerate(pages, 1):
            # Create filename
            safe_title = "".join(
                c if c.isalnum() or c in (' ', '-', '_') else '_'
                for c in page.sanitized_title
            )[:50]

            filename = f"page_{i:03d}_{safe_title}.md"
            output_file = Config.LLM_PAGES_DIR / filename

            with open(output_file, 'w', encoding='utf-8') as f:
                # Title (strip newlines)
                clean_title = page.sanitized_title.replace('\n', ' ').replace('\r', '').strip()
                f.write(f"# {clean_title}\n\n")

                # Metadata
                f.write("---\n\n")
                f.write(f"**Page {i} of {len(pages)}**\n\n")
                f.write("---\n\n")

                # Properties (if any meaningful ones)
                if page.sanitized_properties:
                    f.write("## Properties\n\n")
                    for key, value in page.sanitized_properties.items():
                        if value:  # Skip empty values
                            f.write(f"- **{key}:** {value}\n")
                    f.write("\n")

                # Main content
                if page.sanitized_content:
                    f.write("## Content\n\n")
                    f.write(page.sanitized_content)
                    f.write("\n\n")

                # Google Docs content
                if page.google_docs:
                    f.write("## Related Documents\n\n")
                    for doc in page.google_docs:
                        if doc['content']:
                            f.write(f"### {doc['title']}\n\n")
                            f.write(doc['content'])
                            f.write("\n\n")

        logger.info(f"Generated individual files in {Config.LLM_PAGES_DIR}")

    def generate_combined_file(self, pages):
        """Generate a single combined markdown file.

        Args:
            pages: List of SanitizedPage objects
        """
        logger.info("Generating combined markdown file")

        output_file = Config.LLM_READY_DIR / 'combined_content.md'

        with open(output_file, 'w', encoding='utf-8') as f:
            # Header
            f.write("# Notion Database Content - Sanitized\n\n")
            f.write(f"**Generated:** {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n\n")
            f.write(f"**Total Pages:** {len(pages)}\n\n")
            f.write("**Note:** All PII has been replaced with placeholders.\n\n")
            f.write("---\n\n")

            # Table of contents
            f.write("## Table of Contents\n\n")
            for i, page in enumerate(pages, 1):
                # Strip newlines from title to prevent broken markdown links
                clean_title = page.sanitized_title.replace('\n', ' ').replace('\r', '').strip()
                f.write(f"{i}. [{clean_title}](#page-{i})\n")
            f.write("\n---\n\n")

            # All pages
            for i, page in enumerate(pages, 1):
                clean_title = page.sanitized_title.replace('\n', ' ').replace('\r', '').strip()
                f.write(f'<a name="page-{i}"></a>\n\n')
                f.write(f"## Page {i}: {clean_title}\n\n")

                # Properties
                if page.sanitized_properties:
                    f.write("### Properties\n\n")
                    for key, value in page.sanitized_properties.items():
                        if value:
                            f.write(f"- **{key}:** {value}\n")
                    f.write("\n")

                # Content
                if page.sanitized_content:
                    f.write("### Content\n\n")
                    f.write(page.sanitized_content)
                    f.write("\n\n")

                # Google Docs
                if page.google_docs:
                    f.write("### Related Documents\n\n")
                    for doc in page.google_docs:
                        if doc['content']:
                            f.write(f"#### {doc['title']}\n\n")
                            f.write(doc['content'])
                            f.write("\n\n")

                f.write("---\n\n")

        logger.info(f"Combined file saved to {output_file}")

        # Report file size
        file_size = output_file.stat().st_size
        file_size_kb = file_size / 1024

        print(f"\n✅ Combined file generated: {output_file}")
        print(f"   Size: {file_size_kb:.2f} KB ({file_size:,} bytes)")

    def generate_metadata(self, pages):
        """Generate metadata JSON file.

        Args:
            pages: List of SanitizedPage objects
        """
        logger.info("Generating metadata file")

        metadata = {
            'generated_at': datetime.now().isoformat(),
            'total_pages': len(pages),
            'pages': []
        }

        for i, page in enumerate(pages, 1):
            page_meta = {
                'page_number': i,
                'title': page.sanitized_title,
                'pii_detected': page.pii_count,
                'has_google_docs': len(page.google_docs) > 0,
                'google_docs_count': len(page.google_docs),
                'content_length': len(page.sanitized_content),
            }
            metadata['pages'].append(page_meta)

        output_file = Config.LLM_READY_DIR / 'metadata.json'

        with open(output_file, 'w', encoding='utf-8') as f:
            json.dump(metadata, f, indent=2, ensure_ascii=False)

        logger.info(f"Metadata saved to {output_file}")

    def generate_sample_prompts(self, pages):
        """Generate sample LLM prompts.

        Args:
            pages: List of SanitizedPage objects
        """
        logger.info("Generating sample prompts")

        output_file = Config.LLM_READY_DIR / 'sample_prompts.md'

        with open(output_file, 'w', encoding='utf-8') as f:
            f.write("# Sample LLM Prompts\n\n")
            f.write("Here are some suggested prompts for summarizing and synthesizing your content.\n\n")
            f.write("---\n\n")

            f.write("## Prompt 1: Executive Summary\n\n")
            f.write("```\n")
            f.write("Please analyze the following Notion database content and provide:\n\n")
            f.write("1. An executive summary (2-3 paragraphs)\n")
            f.write("2. Key themes and patterns across all pages\n")
            f.write("3. Main takeaways and insights\n")
            f.write("4. Any notable trends or recurring topics\n\n")
            f.write("Note: This content has been sanitized - placeholders like [PERSON_1] and ")
            f.write("[EMAIL_1] represent anonymized personal information.\n\n")
            f.write("[Paste content from combined_content.md here]\n")
            f.write("```\n\n")

            f.write("## Prompt 2: Detailed Analysis by Topic\n\n")
            f.write("```\n")
            f.write("Please analyze this Notion database content and organize it by topic:\n\n")
            f.write("1. Identify the main topics/categories\n")
            f.write("2. For each topic, provide:\n")
            f.write("   - Summary of key points\n")
            f.write("   - Important details\n")
            f.write("   - Cross-references to related content\n")
            f.write("3. Highlight any gaps or areas needing more information\n\n")
            f.write("[Paste content from combined_content.md here]\n")
            f.write("```\n\n")

            f.write("## Prompt 3: Action Items and Follow-ups\n\n")
            f.write("```\n")
            f.write("Based on this Notion database content, please extract:\n\n")
            f.write("1. All action items or tasks mentioned\n")
            f.write("2. Decisions that were made\n")
            f.write("3. Open questions or unresolved issues\n")
            f.write("4. Suggested next steps\n\n")
            f.write("Organize by priority/urgency if possible.\n\n")
            f.write("[Paste content from combined_content.md here]\n")
            f.write("```\n\n")

            f.write("## Prompt 4: Synthesis and Insights\n\n")
            f.write("```\n")
            f.write("Please synthesize this Notion database content:\n\n")
            f.write("1. What are the overarching themes?\n")
            f.write("2. What patterns emerge across different pages?\n")
            f.write("3. What insights can be drawn?\n")
            f.write("4. What recommendations would you make based on this content?\n")
            f.write("5. What are the most important points someone should know?\n\n")
            f.write("[Paste content from combined_content.md here]\n")
            f.write("```\n\n")

            f.write("---\n\n")
            f.write("## Tips for LLM Usage\n\n")
            f.write("- If the combined file is too large, process individual pages first, ")
            f.write("then ask the LLM to synthesize your summaries\n")
            f.write("- You can use the page numbers to reference specific content\n")
            f.write("- Remember that placeholders represent real people/entities in your original data\n")
            f.write("- Consider using Claude's extended context window for large documents\n")

        logger.info(f"Sample prompts saved to {output_file}")


def main():
    """Main LLM preparation function."""
    # Setup
    Config.setup_logging()

    print("\n" + "="*60)
    print("PREPARING LLM-READY OUTPUT")
    print("="*60)

    # Load sanitized data
    preparer = LLMPreparer()
    pages = preparer.load_sanitized_pages()

    print(f"\nProcessing {len(pages)} pages...")

    # Generate outputs
    preparer.generate_individual_files(pages)
    preparer.generate_combined_file(pages)
    preparer.generate_metadata(pages)
    preparer.generate_sample_prompts(pages)

    print("\n" + "="*60)
    print("LLM PREPARATION COMPLETE")
    print("="*60)
    print(f"\n✅ All files saved to: {Config.LLM_READY_DIR}")
    print(f"\nGenerated files:")
    print(f"  - combined_content.md (all pages in one file)")
    print(f"  - pages/ (individual page files)")
    print(f"  - metadata.json (page metadata)")
    print(f"  - sample_prompts.md (suggested LLM prompts)")
    print(f"\n📝 You can now copy the content to your LLM for summarization!")
    print(f"\n💡 Tip: Start with combined_content.md or use individual page files")


if __name__ == '__main__':
    main()
