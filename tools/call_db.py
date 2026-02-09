"""SQLite database for storing call analysis data with vector support."""

import sqlite3
import json
import sqlite_vec
from pathlib import Path
from typing import List, Dict, Any, Optional
from dataclasses import dataclass, field
import struct

DATA_DIR = Path(__file__).parent.parent / "data"
DB_PATH = DATA_DIR / "calls.db"
RAW_DATA = DATA_DIR / "raw" / "all_pages.json"


@dataclass
class Call:
    """Represents a analyzed call."""
    page_id: str
    date: str
    title: str
    org_type: str
    content: str
    gdoc_content: str
    content_length: int
    has_gdocs: bool

    # Classifications (ground truth)
    outcome: str  # Attended, No-show, Cancelled
    intent: str  # Real Needs, General, N/A
    persona: Optional[str] = None

    # Extracted data
    tech_stack: Optional[str] = None
    high_level_concepts: Optional[str] = None

    # Vector embedding (for similarity search)
    embedding: Optional[bytes] = None


def serialize_f32(vector: List[float]) -> bytes:
    """Serialize a list of floats into bytes for sqlite-vec."""
    return struct.pack(f"{len(vector)}f", *vector)


def deserialize_f32(blob: bytes) -> List[float]:
    """Deserialize bytes back to a list of floats."""
    return list(struct.unpack(f"{len(blob)//4}f", blob))


class CallDatabase:
    """Database for call analysis with vector search support."""

    def __init__(self, db_path: Path = DB_PATH):
        self.db_path = db_path
        self.conn = None

    def connect(self):
        """Connect to the database and enable sqlite-vec."""
        self.conn = sqlite3.connect(self.db_path)
        self.conn.row_factory = sqlite3.Row
        self.conn.enable_load_extension(True)
        sqlite_vec.load(self.conn)
        self.conn.enable_load_extension(False)

    def close(self):
        """Close the database connection."""
        if self.conn:
            self.conn.close()
            self.conn = None

    def __enter__(self):
        self.connect()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb):
        self.close()

    def init_schema(self):
        """Initialize the database schema."""
        cursor = self.conn.cursor()

        # Main calls table
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS calls (
                page_id TEXT PRIMARY KEY,
                date TEXT,
                title TEXT,
                org_type TEXT,
                content TEXT,
                gdoc_content TEXT,
                content_length INTEGER,
                has_gdocs BOOLEAN,

                -- Ground truth classifications
                outcome TEXT,  -- Attended, No-show, Cancelled
                intent TEXT,   -- Real Needs, General, N/A
                persona TEXT,  -- Technical Implementer, Explorer, AI Builder, etc.

                -- Extracted data
                tech_stack TEXT,
                high_level_concepts TEXT,
                technical_issues TEXT,

                -- Metadata
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)

        # Vector table for embeddings (1536 dimensions for OpenAI, 384 for MiniLM)
        # Using 384 as default for lightweight local embeddings
        cursor.execute("""
            CREATE VIRTUAL TABLE IF NOT EXISTS call_embeddings USING vec0(
                page_id TEXT PRIMARY KEY,
                embedding float[384]
            )
        """)

        # Categories table for aggregation
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS categories (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                category_type TEXT,  -- outcome, intent, persona, tech_stack, etc.
                category_value TEXT,
                description TEXT,
                count INTEGER DEFAULT 0,
                UNIQUE(category_type, category_value)
            )
        """)

        # Call-category mapping for multi-valued fields
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS call_categories (
                call_id TEXT,
                category_type TEXT,
                category_value TEXT,
                FOREIGN KEY (call_id) REFERENCES calls(page_id),
                PRIMARY KEY (call_id, category_type, category_value)
            )
        """)

        self.conn.commit()

    def clear_all(self):
        """Clear all data from the database."""
        cursor = self.conn.cursor()
        cursor.execute("DELETE FROM call_categories")
        cursor.execute("DELETE FROM categories")
        cursor.execute("DELETE FROM call_embeddings")
        cursor.execute("DELETE FROM calls")
        self.conn.commit()

    def insert_call(self, call: Dict[str, Any]):
        """Insert a call into the database."""
        cursor = self.conn.cursor()
        cursor.execute("""
            INSERT OR REPLACE INTO calls (
                page_id, date, title, org_type, content, gdoc_content,
                content_length, has_gdocs, outcome, intent, persona,
                tech_stack, high_level_concepts, technical_issues, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
        """, (
            call['page_id'],
            call['date'],
            call['title'],
            call['org_type'],
            call['content'],
            call.get('gdoc_content', ''),
            call['content_length'],
            call['has_gdocs'],
            call['outcome'],
            call['intent'],
            call.get('persona'),
            call.get('tech_stack'),
            call.get('high_level_concepts'),
            call.get('technical_issues'),
        ))
        self.conn.commit()

    def insert_embedding(self, page_id: str, embedding: List[float]):
        """Insert or update an embedding for a call."""
        cursor = self.conn.cursor()
        cursor.execute("""
            INSERT OR REPLACE INTO call_embeddings (page_id, embedding)
            VALUES (?, ?)
        """, (page_id, serialize_f32(embedding)))
        self.conn.commit()

    def has_embedding(self, page_id: str) -> bool:
        """Check if a call already has an embedding."""
        cursor = self.conn.cursor()
        cursor.execute(
            "SELECT 1 FROM call_embeddings WHERE page_id = ?",
            (page_id,)
        )
        return cursor.fetchone() is not None

    def get_embedding_count(self) -> int:
        """Get the number of calls with embeddings."""
        cursor = self.conn.cursor()
        cursor.execute("SELECT COUNT(*) FROM call_embeddings")
        return cursor.fetchone()[0]

    def find_similar(self, embedding: List[float], limit: int = 5) -> List[Dict]:
        """Find calls similar to the given embedding."""
        cursor = self.conn.cursor()
        cursor.execute("""
            SELECT
                ce.page_id,
                c.title,
                c.outcome,
                c.intent,
                ce.distance
            FROM call_embeddings ce
            JOIN calls c ON ce.page_id = c.page_id
            WHERE embedding MATCH ?
            ORDER BY distance
            LIMIT ?
        """, (serialize_f32(embedding), limit))

        results = []
        for row in cursor.fetchall():
            results.append({
                'page_id': row['page_id'],
                'title': row['title'],
                'outcome': row['outcome'],
                'intent': row['intent'],
                'distance': row['distance'],
            })
        return results

    def get_all_calls(self) -> List[Dict]:
        """Get all calls from the database."""
        cursor = self.conn.cursor()
        cursor.execute("SELECT * FROM calls ORDER BY date")
        return [dict(row) for row in cursor.fetchall()]

    def get_outcome_counts(self) -> Dict[str, int]:
        """Get counts by outcome."""
        cursor = self.conn.cursor()
        cursor.execute("""
            SELECT outcome, COUNT(*) as count
            FROM calls
            GROUP BY outcome
            ORDER BY count DESC
        """)
        return {row['outcome']: row['count'] for row in cursor.fetchall()}

    def get_intent_counts(self) -> Dict[str, int]:
        """Get counts by intent (for attended calls only)."""
        cursor = self.conn.cursor()
        cursor.execute("""
            SELECT intent, COUNT(*) as count
            FROM calls
            WHERE outcome = 'Attended'
            GROUP BY intent
            ORDER BY count DESC
        """)
        return {row['intent']: row['count'] for row in cursor.fetchall()}

    def get_org_type_counts(self) -> Dict[str, int]:
        """Get counts by org type."""
        cursor = self.conn.cursor()
        cursor.execute("""
            SELECT
                CASE WHEN org_type IS NULL OR org_type = '' OR org_type = 'None'
                     THEN 'None/Unknown'
                     ELSE org_type
                END as org,
                COUNT(*) as count
            FROM calls
            GROUP BY org
            ORDER BY count DESC
        """)
        return {row['org']: row['count'] for row in cursor.fetchall()}

    def update_category_counts(self):
        """Update category counts based on current data."""
        cursor = self.conn.cursor()

        # Clear existing counts
        cursor.execute("DELETE FROM categories")

        # Outcome counts
        for outcome, count in self.get_outcome_counts().items():
            cursor.execute("""
                INSERT INTO categories (category_type, category_value, count)
                VALUES ('outcome', ?, ?)
            """, (outcome, count))

        # Intent counts
        for intent, count in self.get_intent_counts().items():
            cursor.execute("""
                INSERT INTO categories (category_type, category_value, count)
                VALUES ('intent', ?, ?)
            """, (intent, count))

        # Org type counts
        for org, count in self.get_org_type_counts().items():
            cursor.execute("""
                INSERT INTO categories (category_type, category_value, count)
                VALUES ('org_type', ?, ?)
            """, (org, count))

        self.conn.commit()


def classify_call(content: str, gdoc_content: str = "", remarks: Optional[List[str]] = None) -> Dict[str, str]:
    """Classify a call based on its content and Remarks property.

    Returns dict with 'outcome' and 'intent' keys.
    """
    full_content = content + ' ' + gdoc_content
    full_lower = full_content.lower()
    remarks = remarks or []

    # === OUTCOME (use Remarks as source of truth) ===
    remarks_lower = [str(r).lower() for r in remarks]

    if any('no-show' in r or 'no show' in r for r in remarks_lower):
        outcome = 'No-show'
    else:
        outcome = 'Attended'

    # === INTENT ===
    if outcome != 'Attended':
        intent = 'N/A'
    else:
        # Strong indicators of General/Demo calls (weighted x3)
        strong_general = [
            'full sentry demo', 'full demo', 'sentry crash course',
            'covered everything', 'exploratory call', 'general understanding',
            'general sentry intro', 'sentry intro', 'walkthrough',
            'curious about capabilities', 'overview of'
        ]

        # Moderate indicators of General calls (weighted x1)
        moderate_general = [
            'exploratory', 'overview', 'demo for them', 'walked through',
            'just wanted to know', "didn't really understand",
            'first time', 'getting started', 'new to sentry'
        ]

        # Strong indicators of Real Needs - specific technical blockers (weighted x2)
        strong_real_needs = [
            'source maps', 'sourcemaps', 'debug id', 'not linked',
            'cannot save', 'not working', 'stack trace missing',
            'middleware conflict', 'routing conflict', 'sdk init',
            'n+1 queries', 'n+1 query', 'billing issue', 'surprise bill',
            'switching from', 'migrating from', 'alternative to datadog',
            'cloudflare worker', 'otel issue', 'opentelemetry issue',
            'microservices', 'micro services', 'not showing correct',
            'filtering by service', 'needed help with'
        ]

        # Moderate indicators of Real Needs (weighted x1)
        # Note: removed generic words like 'setup', 'helped', 'config' that appear in all calls
        moderate_real_needs = [
            'troubleshoot', 'struggling', 'confused about',
            'bug', 'fix', 'error', 'problem with',
            'quota', 'sampling rate', 'spike protection',
            'privacy concern', 'gdpr', 'hipaa'
        ]

        # Calculate weighted scores
        general_score = (
            sum(3 for ind in strong_general if ind in full_lower) +
            sum(1 for ind in moderate_general if ind in full_lower)
        )

        real_needs_score = (
            sum(2 for ind in strong_real_needs if ind in full_lower) +
            sum(1 for ind in moderate_real_needs if ind in full_lower)
        )

        # Classify based on scores
        if general_score >= 3:  # Strong general signal
            intent = 'General'
        elif real_needs_score >= 3:  # Strong real needs signal
            intent = 'Real Needs'
        elif general_score > real_needs_score:
            intent = 'General'
        elif real_needs_score > general_score:
            intent = 'Real Needs'
        elif len(content) > 500:  # Substantial content usually means real engagement
            intent = 'Real Needs'
        else:
            intent = 'General'

    return {'outcome': outcome, 'intent': intent}


def load_raw_data_to_db():
    """Load raw Notion data into the database."""
    with open(RAW_DATA, 'r') as f:
        pages = json.load(f)

    with CallDatabase() as db:
        db.init_schema()
        db.clear_all()

        for p in pages:
            content = p.get('plain_text_content', '').strip()
            title = p.get('title', '')
            page_id = p.get('page_id', '')

            date = p.get('properties', {}).get('Date', {})
            date_str = date.get('start', 'unknown') if isinstance(date, dict) else 'unknown'

            org = p.get('properties', {}).get('Org Type') or 'None'
            gdocs = p.get('google_docs', [])
            gdoc_content = ' '.join([d.get('content', '') for d in gdocs])
            remarks = p.get('properties', {}).get('Remarks', [])

            # Classify
            classification = classify_call(content, gdoc_content, remarks)

            call_data = {
                'page_id': page_id,
                'date': date_str,
                'title': title,
                'org_type': org,
                'content': content,
                'gdoc_content': gdoc_content,
                'content_length': len(content),
                'has_gdocs': len(gdocs) > 0,
                'outcome': classification['outcome'],
                'intent': classification['intent'],
            }

            db.insert_call(call_data)

        # Update category counts
        db.update_category_counts()

        print(f"Loaded {len(pages)} calls into database")
        print(f"Database: {DB_PATH}")
        print()
        print("Outcome counts:")
        for outcome, count in db.get_outcome_counts().items():
            print(f"  {outcome}: {count}")
        print()
        print("Intent counts (attended only):")
        for intent, count in db.get_intent_counts().items():
            print(f"  {intent}: {count}")


if __name__ == "__main__":
    load_raw_data_to_db()
