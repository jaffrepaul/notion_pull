"""Semantic search for calls using embeddings."""

import argparse
import sys
from typing import List, Dict, Optional

from .call_db import CallDatabase


def search_by_text(query: str, limit: int = 5) -> List[Dict]:
    """Search calls by natural language query."""
    # Import embedding function (lazy load to avoid slow startup)
    from .embed_calls import get_embedding

    print(f"Searching for: \"{query}\"\n")

    embedding = get_embedding(query)

    with CallDatabase() as db:
        # Check if we have embeddings
        count = db.get_embedding_count()
        if count == 0:
            print("No embeddings found in database.")
            print("Run 'python main.py embed' first to generate embeddings.")
            return []

        results = db.find_similar(embedding, limit=limit)

    return results


def search_by_page_id(page_id: str, limit: int = 5) -> List[Dict]:
    """Find calls similar to a specific call."""
    from call_db import deserialize_f32

    with CallDatabase() as db:
        # Get the embedding for the target call
        cursor = db.conn.cursor()
        cursor.execute(
            "SELECT embedding FROM call_embeddings WHERE page_id = ?",
            (page_id,)
        )
        row = cursor.fetchone()

        if not row:
            print(f"No embedding found for page_id: {page_id}")
            print("Make sure the call exists and embeddings have been generated.")
            return []

        embedding = deserialize_f32(row[0])

        # Find similar (excluding the query call itself)
        results = db.find_similar(embedding, limit=limit + 1)

        # Filter out the query call
        results = [r for r in results if r['page_id'] != page_id][:limit]

    return results


def get_call_title(page_id: str) -> Optional[str]:
    """Get the title of a call by page_id."""
    with CallDatabase() as db:
        cursor = db.conn.cursor()
        cursor.execute("SELECT title FROM calls WHERE page_id = ?", (page_id,))
        row = cursor.fetchone()
        return row[0] if row else None


def print_results(results: List[Dict], query_type: str = "query"):
    """Pretty print search results."""
    if not results:
        print("No results found.")
        return

    print(f"Found {len(results)} similar calls:\n")
    print("-" * 70)

    for i, result in enumerate(results, 1):
        title = result.get('title', 'Untitled')
        outcome = result.get('outcome', 'Unknown')
        intent = result.get('intent', 'Unknown')
        distance = result.get('distance', 0)

        # Convert distance to similarity score (lower distance = higher similarity)
        # For cosine distance, similarity = 1 - distance
        similarity = max(0, 1 - distance) * 100

        print(f"{i}. {title}")
        print(f"   Similarity: {similarity:.1f}%  |  Outcome: {outcome}  |  Intent: {intent}")
        print(f"   Page ID: {result.get('page_id', 'N/A')}")
        print()

    print("-" * 70)


def interactive_search():
    """Run an interactive search loop."""
    print("\n" + "=" * 60)
    print("SEMANTIC CALL SEARCH")
    print("=" * 60)
    print("\nEnter a query to find similar calls.")
    print("Type 'quit' or 'exit' to stop.\n")

    while True:
        try:
            query = input("Search: ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nGoodbye!")
            break

        if not query:
            continue
        if query.lower() in ('quit', 'exit', 'q'):
            print("Goodbye!")
            break

        results = search_by_text(query, limit=5)
        print_results(results)
        print()


def _create_parser():
    """Create the argument parser."""
    parser = argparse.ArgumentParser(
        description='Search calls semantically',
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python main.py search "source maps not working"
  python main.py search "customer confused about pricing"
  python main.py search --similar-to abc123  # Find calls similar to page abc123
  python main.py search --interactive        # Interactive search mode
        """
    )

    parser.add_argument(
        'query',
        nargs='?',
        help='Search query (natural language)'
    )

    parser.add_argument(
        '--similar-to',
        metavar='PAGE_ID',
        help='Find calls similar to a specific call by page_id'
    )

    parser.add_argument(
        '--limit', '-n',
        type=int,
        default=5,
        help='Number of results to return (default: 5)'
    )

    parser.add_argument(
        '--interactive', '-i',
        action='store_true',
        help='Run interactive search mode'
    )

    return parser


def run_search(args_list: List[str]):
    """Run search with provided arguments list.

    Args:
        args_list: List of command-line arguments
    """
    parser = _create_parser()
    args = parser.parse_args(args_list)

    # Interactive mode
    if args.interactive:
        interactive_search()
        return

    # Similar-to mode
    if args.similar_to:
        title = get_call_title(args.similar_to)
        if title:
            print(f"\nFinding calls similar to: \"{title}\"\n")
        results = search_by_page_id(args.similar_to, limit=args.limit)
        print_results(results, query_type="similar")
        return

    # Query mode
    if args.query:
        results = search_by_text(args.query, limit=args.limit)
        print_results(results)
        return

    # No arguments - show help or start interactive
    parser.print_help()
    print("\n" + "-" * 60)
    response = input("\nNo query provided. Start interactive search? (y/n): ").strip().lower()
    if response in ('y', 'yes'):
        interactive_search()


def main():
    """CLI entry point."""
    run_search(sys.argv[1:])


if __name__ == '__main__':
    main()
