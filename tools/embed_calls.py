"""Generate embeddings for call content using sentence-transformers."""

import argparse
import re
from typing import List
from tqdm import tqdm

from .call_db import CallDatabase

# Constants for embedding configuration
MAX_EMBEDDING_CHARS = 2000  # Maximum characters for embedding input
SENTENCE_BOUNDARY_PATTERN = re.compile(r'(?<=[.!?])\s+')


def truncate_at_sentence_boundary(text: str, max_chars: int = MAX_EMBEDDING_CHARS) -> str:
    """Truncate text at a sentence boundary to preserve meaning.

    Args:
        text: Text to truncate
        max_chars: Maximum number of characters

    Returns:
        Truncated text ending at a sentence boundary when possible
    """
    if len(text) <= max_chars:
        return text

    # Find a sentence boundary before the limit
    truncated = text[:max_chars]

    # Look for the last sentence boundary in the truncated text
    sentences = SENTENCE_BOUNDARY_PATTERN.split(truncated)

    if len(sentences) <= 1:
        # No sentence boundary found, just truncate at word boundary
        last_space = truncated.rfind(' ')
        if last_space > max_chars // 2:  # Only if we don't lose too much
            return truncated[:last_space].rstrip()
        return truncated.rstrip()

    # Remove the last (potentially incomplete) sentence
    complete_sentences = sentences[:-1]
    result = '. '.join(complete_sentences)

    # Make sure we end with proper punctuation
    if result and result[-1] not in '.!?':
        result += '.'

    return result

# Model is loaded lazily to avoid slow imports when not needed
_model = None


def get_model():
    """Load the embedding model (cached after first load)."""
    global _model
    if _model is None:
        from sentence_transformers import SentenceTransformer
        print("Loading embedding model (first run downloads ~90MB)...")
        _model = SentenceTransformer('all-MiniLM-L6-v2')
        print("Model loaded.\n")
    return _model


def get_embedding(text: str) -> List[float]:
    """Generate embedding for a single text."""
    model = get_model()
    embedding = model.encode(text, convert_to_numpy=True)
    return embedding.tolist()


def get_embeddings_batch(texts: List[str], batch_size: int = 32) -> List[List[float]]:
    """Generate embeddings for multiple texts efficiently."""
    model = get_model()
    embeddings = model.encode(
        texts,
        batch_size=batch_size,
        show_progress_bar=False,
        convert_to_numpy=True
    )
    return [e.tolist() for e in embeddings]


def embed_all_calls(force: bool = False):
    """Generate embeddings for all calls in the database."""
    print("\n" + "=" * 60)
    print("GENERATING CALL EMBEDDINGS")
    print("=" * 60 + "\n")

    with CallDatabase() as db:
        calls = db.get_all_calls()

        if not calls:
            print("No calls found in database.")
            print("Run 'python call_db.py' first to load calls from Notion data.")
            return

        # Filter to calls needing embeddings
        if force:
            to_embed = calls
            print(f"Force mode: re-embedding all {len(calls)} calls")
        else:
            to_embed = [c for c in calls if not db.has_embedding(c['page_id'])]
            existing = len(calls) - len(to_embed)
            if existing > 0:
                print(f"Skipping {existing} calls with existing embeddings")

        if not to_embed:
            print("\nAll calls already have embeddings.")
            print(f"Total embeddings: {db.get_embedding_count()}")
            print("\nUse --force to regenerate all embeddings.")
            return

        print(f"Generating embeddings for {len(to_embed)} calls...\n")

        # Prepare texts for embedding
        texts = []
        for call in to_embed:
            # Combine content and gdoc content for richer embedding
            text = call.get('content', '') or ''
            gdoc = call.get('gdoc_content', '') or ''
            title = call.get('title', '') or ''

            # Create a combined text with title for context
            combined = f"{title}\n\n{text}"
            if gdoc:
                combined += f"\n\n{gdoc}"

            # Truncate at sentence boundary to preserve meaning
            combined = truncate_at_sentence_boundary(combined, MAX_EMBEDDING_CHARS)

            texts.append(combined)

        # Generate embeddings in batches
        print("Encoding texts...")
        embeddings = get_embeddings_batch(texts, batch_size=32)

        # Store embeddings
        print("Storing embeddings...")
        for call, embedding in tqdm(zip(to_embed, embeddings), total=len(to_embed), desc="Saving"):
            db.insert_embedding(call['page_id'], embedding)

        print(f"\n\u2705 Generated {len(to_embed)} embeddings")
        print(f"Total embeddings in database: {db.get_embedding_count()}")
        print("\nYou can now search calls with:")
        print("  python main.py search \"your query here\"")


def main():
    """CLI entry point."""
    parser = argparse.ArgumentParser(description='Generate embeddings for call content')
    parser.add_argument(
        '--force', '-f',
        action='store_true',
        help='Regenerate embeddings even if they exist'
    )
    args = parser.parse_args()

    embed_all_calls(force=args.force)


if __name__ == '__main__':
    main()
