"""
graph_builder.py
----------------
Entry point for constructing the CollaborationGraph.

Provides build_graph() — the single function that loads data and returns
a fully constructed CollaborationGraph ready for querying.

Also acts as a runnable script for verifying the build is sane:
    python graph_builder.py
"""

from data_loader import load_movies, load_cast, dataset_summary
from classes import CollaborationGraph


def build_graph(verbose=True):
    """Load data and construct the full actor collaboration graph.

    Parameters
    ----------
    verbose : bool
        If True, prints loading progress and a stats summary.

    Returns
    -------
    CollaborationGraph
        Fully populated graph with all actors and collaboration edges.
    """
    if verbose:
        print("Loading data...")
    movies_data = load_movies()
    cast_data   = load_cast()

    if verbose:
        dataset_summary(movies_data, cast_data)
        print("Building collaboration graph...")

    cg = CollaborationGraph()
    cg.build(movies_data, cast_data)

    if verbose:
        stats = cg.graph_stats()
        print(f"Graph built: {stats['nodes']:,} actors, {stats['edges']:,} edges")
        print(f"  Avg collaborations per actor: {stats['avg_degree']}")
        print(f"  Network density:              {stats['density']}")
        print(f"  Connected components:         {stats['components']}")

    return cg


# ---------------------------------------------------------------------------
# Sanity checks when run directly
# ---------------------------------------------------------------------------

if __name__ == '__main__':
    cg = build_graph(verbose=True)

    print("\n--- Subgraph filter checks ---")

    # Action subgraph
    action_sub = cg.get_subgraph(genres=['Action'])
    action_stats = cg.graph_stats(action_sub)
    print(f"Action subgraph:  {action_stats['edges']:,} edges, "
          f"avg_degree={action_stats['avg_degree']}")

    # Drama subgraph
    drama_sub = cg.get_subgraph(genres=['Drama'])
    drama_stats = cg.graph_stats(drama_sub)
    print(f"Drama subgraph:   {drama_stats['edges']:,} edges, "
          f"avg_degree={drama_stats['avg_degree']}")

    # High-rated (>=8.0) subgraph
    hq_sub = cg.get_subgraph(min_rating=8.0)
    hq_stats = cg.graph_stats(hq_sub)
    print(f"Rating>=8 subgraph: {hq_stats['edges']:,} edges, "
          f"avg_degree={hq_stats['avg_degree']}")

    # Post-2000 Action subgraph
    modern_action = cg.get_subgraph(genres=['Action'], year_range=(2000, 2026))
    ma_stats = cg.graph_stats(modern_action)
    print(f"Action+2000s:     {ma_stats['edges']:,} edges, "
          f"avg_degree={ma_stats['avg_degree']}")

    # Actor name search
    print("\n--- Actor search check ---")
    results = cg.find_actor("tom hanks")
    if results:
        actor = results[0]
        print(f"Found: {actor}, {len(actor.movies)} movies")
    else:
        print("Tom Hanks not found in dataset")
