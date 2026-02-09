"""Custom regex patterns for PII detection."""

import re
from pathlib import Path
from typing import List, Tuple, Set

# Path to external custom names configuration
_CUSTOM_NAMES_FILE = Path(__file__).parent.parent / 'data' / 'custom_names.txt'


def _load_custom_names_from_file() -> Set[str]:
    """Load custom names from external configuration file.

    Returns:
        Set of custom names, or fallback set if file not found
    """
    # Empty fallback - custom names should be configured in data/custom_names.txt
    fallback_names: Set[str] = set()

    if not _CUSTOM_NAMES_FILE.exists():
        return fallback_names

    names = set()
    try:
        with open(_CUSTOM_NAMES_FILE, 'r', encoding='utf-8') as f:
            for line in f:
                line = line.strip()
                # Skip empty lines and comments
                if line and not line.startswith('#'):
                    names.add(line)
        return names if names else fallback_names
    except Exception:
        return fallback_names


# =============================================================================
# CONSOLIDATED FALSE POSITIVE WORD LISTS
# =============================================================================
# These sets are the single source of truth for words that should NOT be
# treated as PII. Used by both PII detection (is_likely_false_positive) and
# sanitization (_apply_global_replacements).

# Common words that are also names - skip these to avoid false positives
# Used in global replacement to avoid replacing common English words
COMMON_NAME_WORDS: Set[str] = {
    # Modal verbs and common verbs
    'will', 'may', 'can', 'ray', 'gun',
    # Common first names that are also words
    'grace', 'hope', 'joy', 'faith', 'max', 'mark',
    'april', 'june', 'august', 'ruby', 'jade', 'amber', 'jasper',
    'chase', 'hunter', 'mason', 'carter', 'cooper', 'tucker',
    'summer', 'autumn', 'winter', 'spring', 'dawn', 'eve',
    'bill', 'bob', 'don', 'pat', 'rob', 'ted', 'tom', 'ben',
    # Tech terms that might appear in compound detections
    'seer', 'spotlight', 'winston', 'pino', 'django', 'flask',
    'react', 'vue', 'node', 'deno', 'bun', 'repos', 'sdk',
    'tracing', 'debugging', 'logging', 'profiling', 'monitoring',
}

# Words that should never be detected as PERSON entities
# This is the comprehensive list used by is_likely_false_positive
FALSE_POSITIVE_PERSON_WORDS: Set[str] = {
    # Modal verbs that look like names
    'will', 'Will', 'may', 'May', 'can', 'Can',
    # Months and days
    'January', 'February', 'March', 'April', 'May', 'June',
    'July', 'August', 'September', 'October', 'November', 'December',
    'Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday', 'Sunday',
    # Big tech companies
    'Google', 'Microsoft', 'Apple', 'Amazon', 'Facebook', 'Twitter',
    'Meta', 'Netflix', 'Uber', 'Lyft', 'Stripe', 'Shopify',
    # Document terms
    'Note', 'Notes', 'Page', 'Section', 'Chapter', 'Part',
    'Introduction', 'Conclusion', 'Summary', 'Overview',
    # Observability & monitoring
    'Sentry', 'PostHog', 'Datadog', 'Splunk', 'Grafana', 'Prometheus',
    'NewRelic', 'Rollbar', 'Bugsnag', 'LogRocket', 'FullStory',
    # Sentry-specific features
    'Seer', 'Spotlight', 'Crons', 'Uptime',
    # Databases & ORMs
    'Postgres', 'PostgreSQL', 'MySQL', 'MongoDB', 'Redis', 'SQLite',
    'Drizzle', 'Prisma', 'Sequelize', 'TypeORM', 'Knex', 'ORM',
    # JS/TS frameworks & tools
    'React', 'NextJS', 'Remix', 'SvelteKit', 'Svelte', 'Vue', 'Nuxt',
    'Angular', 'Express', 'Fastify', 'NestJS', 'Hono',
    # Python frameworks
    'Django', 'Flask', 'FastAPI', 'Celery', 'Pydantic',
    # Infrastructure & platforms
    'Vercel', 'Netlify', 'Cloudflare', 'Heroku', 'Railway', 'Render',
    'AWS', 'Azure', 'GCP', 'DigitalOcean', 'Hyperdrive', 'Supabase',
    # Logging libraries
    'pino', 'Pino', 'winston', 'Winston', 'bunyan', 'log4js', 'morgan', 'debug',
    # Common dev terms that look like names
    'OAuth', 'API', 'SDK', 'CLI', 'OTel', 'OpenTelemetry',
    'npm', 'yarn', 'pnpm', 'Bun', 'Deno', 'Node',
    # Activity words that get combined with names
    'Tracing', 'Debugging', 'Logging', 'Profiling', 'Monitoring',
    # Other monitoring tools
    'Raygun', 'Ray Gun', 'AppCenter', 'LangFuse',
}


class PIIPatterns:
    """Custom regex patterns for detecting PII."""

    # Email pattern (comprehensive)
    EMAIL_PATTERN = re.compile(
        r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b'
    )

    # @ mention pattern (catches @FirstName LastName or @Name)
    AT_MENTION_PATTERN = re.compile(
        r'@([A-Z][a-z]+(?:\s+[A-Z][a-z]+)?)'
    )

    # Custom name list - names that spaCy's English model doesn't recognize
    # Loaded from external config file (custom_names.txt) for easy updates
    # NOTE: Be careful not to add common words that could cause false positives
    CUSTOM_NAMES: Set[str] = _load_custom_names_from_file()

    @staticmethod
    def find_emails(text: str) -> List[Tuple[str, int, int]]:
        """Find all email addresses in text.

        Args:
            text: Text to search

        Returns:
            List of (email, start_pos, end_pos) tuples
        """
        matches = []
        for match in PIIPatterns.EMAIL_PATTERN.finditer(text):
            matches.append((match.group(), match.start(), match.end()))
        return matches

    @staticmethod
    def find_at_mentions(text: str) -> List[Tuple[str, int, int]]:
        """Find all @ mentions in text (e.g., @Kyle Tryon).

        Args:
            text: Text to search

        Returns:
            List of (name, start_pos, end_pos) tuples - includes the @ symbol
        """
        matches = []
        for match in PIIPatterns.AT_MENTION_PATTERN.finditer(text):
            # Include the @ in the match for replacement
            matches.append((match.group(), match.start(), match.end()))
        return matches

    @staticmethod
    def find_custom_names(text: str) -> List[Tuple[str, int, int]]:
        """Find names from the custom name list that spaCy misses.

        Args:
            text: Text to search

        Returns:
            List of (name, start_pos, end_pos) tuples
        """
        matches = []
        for name in PIIPatterns.CUSTOM_NAMES:
            # Use word boundary matching to avoid partial matches
            pattern = re.compile(r'\b' + re.escape(name) + r'\b', re.IGNORECASE)
            for match in pattern.finditer(text):
                matches.append((match.group(), match.start(), match.end()))
        return matches

    @staticmethod
    def get_context(text: str, start: int, end: int, context_size: int = 50) -> str:
        """Get surrounding context for a match.

        Args:
            text: Full text
            start: Start position of match
            end: End position of match
            context_size: Number of characters to include on each side

        Returns:
            Context string with match highlighted
        """
        context_start = max(0, start - context_size)
        context_end = min(len(text), end + context_size)

        before = text[context_start:start]
        match = text[start:end]
        after = text[end:context_end]

        # Add ellipsis if truncated
        if context_start > 0:
            before = '...' + before
        if context_end < len(text):
            after = after + '...'

        return f"{before}**{match}**{after}"

    @staticmethod
    def is_likely_false_positive(entity_type: str, text: str) -> bool:
        """Check if a detection is likely a false positive.

        Args:
            entity_type: Type of entity detected
            text: The detected text

        Returns:
            True if likely a false positive
        """
        # Common false positives for email
        if entity_type == 'EMAIL_ADDRESS':
            # Check for common placeholder/example emails
            example_patterns = [
                'example.com',
                'test.com',
                'sample.com',
                'placeholder',
                'noreply@',
                'no-reply@'
            ]
            text_lower = text.lower()
            if any(pattern in text_lower for pattern in example_patterns):
                return True

        # Common false positives for person names
        if entity_type == 'PERSON':
            # Single letter names
            if len(text) <= 1:
                return True

            # All caps (might be acronyms)
            if text.isupper() and len(text) <= 4:
                return True

            # Dot notation (code patterns like Sentry.log, console.error)
            if '.' in text:
                return True

            # Contains underscores or camelCase with numbers (likely code)
            if '_' in text or any(c.isdigit() for c in text):
                return True

            # Check against consolidated false positive word list
            if text in FALSE_POSITIVE_PERSON_WORDS:
                return True

            # Check if the detected text starts with a common non-name word
            # This catches cases like "Tracing Sergiy Dybskiy" or "Debugging John Smith"
            first_word = text.split()[0] if ' ' in text else None
            if first_word and first_word in FALSE_POSITIVE_PERSON_WORDS:
                return True

        return False
