"""Custom regex patterns for PII detection."""

import re
from typing import List, Tuple


class PIIPatterns:
    """Custom regex patterns for detecting PII."""

    # Email pattern (comprehensive)
    EMAIL_PATTERN = re.compile(
        r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b'
    )

    # Phone number patterns (various formats)
    PHONE_PATTERNS = [
        re.compile(r'\b\d{3}[-.\s]?\d{3}[-.\s]?\d{4}\b'),  # 555-123-4567
        re.compile(r'\(\d{3}\)\s*\d{3}[-.\s]?\d{4}\b'),    # (555) 123-4567
        re.compile(r'\b\d{10}\b'),                          # 5551234567
        re.compile(r'\+1[-.\s]?\d{3}[-.\s]?\d{3}[-.\s]?\d{4}\b'),  # +1-555-123-4567
    ]

    # SSN pattern
    SSN_PATTERN = re.compile(r'\b\d{3}-\d{2}-\d{4}\b')

    # Credit card pattern (basic - catches common formats)
    CREDIT_CARD_PATTERN = re.compile(r'\b\d{4}[-\s]?\d{4}[-\s]?\d{4}[-\s]?\d{4}\b')

    # URL pattern (for catching personal URLs that might contain names)
    URL_PATTERN = re.compile(
        r'https?://(?:www\.)?[-a-zA-Z0-9@:%._\+~#=]{1,256}\.[a-zA-Z0-9()]{1,6}\b(?:[-a-zA-Z0-9()@:%_\+.~#?&/=]*)'
    )

    # @ mention pattern (catches @FirstName LastName or @Name)
    AT_MENTION_PATTERN = re.compile(
        r'@([A-Z][a-z]+(?:\s+[A-Z][a-z]+)?)'
    )

    # Custom name list - names that spaCy's English model doesn't recognize
    # Add names here that slip through detection
    # NOTE: Be careful not to add common words that could cause false positives
    CUSTOM_NAMES = {
        # First names (unusual names that spaCy misses)
        'Aksht', 'Abioye', 'Gines', 'Rodel', 'Sina', 'Hebrew', 'Holle',
        # Last names
        'Bankole', 'Sanz', 'Yumul', 'Kaiabe', 'Jain',
        # Names with numbers or unusual patterns
        'Jan3',
        # Compound names / aliases / org names used as identifiers
        'True Blue', 'Naples',
    }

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
    def find_phone_numbers(text: str) -> List[Tuple[str, int, int]]:
        """Find all phone numbers in text.

        Args:
            text: Text to search

        Returns:
            List of (phone, start_pos, end_pos) tuples
        """
        matches = []
        for pattern in PIIPatterns.PHONE_PATTERNS:
            for match in pattern.finditer(text):
                phone = match.group()
                # Avoid false positives (e.g., dates, IDs)
                if PIIPatterns._looks_like_phone(phone):
                    matches.append((phone, match.start(), match.end()))
        return matches

    @staticmethod
    def find_ssns(text: str) -> List[Tuple[str, int, int]]:
        """Find all SSNs in text.

        Args:
            text: Text to search

        Returns:
            List of (ssn, start_pos, end_pos) tuples
        """
        matches = []
        for match in PIIPatterns.SSN_PATTERN.finditer(text):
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
    def _looks_like_phone(text: str) -> bool:
        """Heuristic to determine if a number looks like a phone number.

        Args:
            text: Text to check

        Returns:
            True if it looks like a phone number
        """
        # Remove all non-digit characters
        digits = re.sub(r'\D', '', text)

        # Should have 10 or 11 digits (with country code)
        if len(digits) not in [10, 11]:
            return False

        # First digit should not be 0 or 1 (in US)
        if digits[0] in ['0', '1'] and len(digits) == 10:
            return False

        return True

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

            # Common non-name words that get detected
            common_words = {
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
            if text in common_words:
                return True

            # Check if the detected text starts with a common non-name word
            # This catches cases like "Tracing Sergiy Dybskiy" or "Debugging John Smith"
            first_word = text.split()[0] if ' ' in text else None
            if first_word and first_word in common_words:
                return True

        return False
