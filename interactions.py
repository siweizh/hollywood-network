"""
interactions.py
---------------
The four user-facing interaction modes.

IMPORTANT DESIGN NOTE
---------------------
Every function here accepts a `graph` parameter — a networkx.Graph that has
already been filtered by genre, year, and/or rating in get_subgraph().
This means the same query (e.g. "who are Tom Hanks's collaborators?") will
return different results depending on which lens you apply, which is the
core analytical claim of this project.

Functions
---------
1. search_collaborators   — who has this actor worked with (in this subgraph)?
2. shortest_path          — what is the shortest collaboration chain between two actors?
3. top_actors_by_degree   — who are the most-connected actors in this network?
4. compare_networks       — how do two differently-filtered networks differ structurally?
"""

import networkx as nx


# ---------------------------------------------------------------------------
# Mode 1 — Actor Explorer
# ---------------------------------------------------------------------------

def search_collaborators(graph, person_id, actors_dict, top_n=None):
    """Return the collaborators of an actor within the given subgraph.

    Parameters
    ----------
    graph : nx.Graph
        The (potentially filtered) collaboration graph.
    person_id : int
        The actor to query.
    actors_dict : dict[int, Actor]
        Lookup from person_id to Actor object.
    top_n : int or None
        If provided, return only the top-N collaborators by collaboration count.

    Returns
    -------
    list[dict]
        Sorted by collaboration count (descending). Each dict has keys:
            actor (Actor), collab_count (int), shared_movies (list[Movie])
    """
    if person_id not in graph:
        return []

    results = []
    for neighbor_id in graph.neighbors(person_id):
        edge_data = graph[person_id][neighbor_id]
        results.append({
            'actor':        actors_dict[neighbor_id],
            'collab_count': edge_data['weight'],
            'shared_movies': edge_data['movies'],
        })

    results.sort(key=lambda x: x['collab_count'], reverse=True)

    if top_n is not None:
        results = results[:top_n]

    return results


# ---------------------------------------------------------------------------
# Mode 2 — Shortest Collaboration Path
# ---------------------------------------------------------------------------

def shortest_path(graph, person_id_a, person_id_b, actors_dict):
    """Find the shortest collaboration path between two actors.

    Uses unweighted BFS (nx.shortest_path) so each hop = one co-appearance,
    regardless of how many films they shared. This mirrors the Kevin Bacon
    "degrees of separation" concept, but operates on whatever subgraph is
    passed in — meaning the path (or its existence) changes based on filters.

    Parameters
    ----------
    graph : nx.Graph
    person_id_a, person_id_b : int
    actors_dict : dict[int, Actor]

    Returns
    -------
    dict with keys:
        'found' (bool),
        'path_actors' (list[Actor]),  # ordered from A to B
        'path_edges' (list[dict]),    # each dict: actor_a, actor_b, shared_movies
        'length' (int)                # number of hops
    If not found: {'found': False, 'reason': str}
    """
    if person_id_a not in graph:
        return {'found': False, 'reason': f"Actor A not in this subgraph's network."}
    if person_id_b not in graph:
        return {'found': False, 'reason': f"Actor B not in this subgraph's network."}
    if person_id_a == person_id_b:
        return {'found': False, 'reason': "Same actor on both sides."}

    try:
        path_ids = nx.shortest_path(graph, person_id_a, person_id_b)
    except nx.NetworkXNoPath:
        return {
            'found': False,
            'reason': (
                "No connection found in this subgraph. "
                "Try relaxing the genre, year, or rating filters."
            ),
        }

    path_actors = [actors_dict[pid] for pid in path_ids]

    path_edges = []
    for i in range(len(path_ids) - 1):
        a, b = path_ids[i], path_ids[i + 1]
        edge_data = graph[a][b]
        path_edges.append({
            'actor_a':      actors_dict[a],
            'actor_b':      actors_dict[b],
            'shared_movies': edge_data['movies'],
        })

    return {
        'found':       True,
        'path_actors': path_actors,
        'path_edges':  path_edges,
        'length':      len(path_ids) - 1,
    }


# ---------------------------------------------------------------------------
# Mode 3 — Network Rankings
# ---------------------------------------------------------------------------

def top_actors_by_degree(graph, actors_dict, n=15):
    """Return the top-N actors by degree (number of unique collaborators)
    in the given subgraph.

    Parameters
    ----------
    graph : nx.Graph
    actors_dict : dict[int, Actor]
    n : int

    Returns
    -------
    list[dict]
        Each dict: actor (Actor), degree (int), total_collabs (int)
        total_collabs = sum of edge weights = total number of shared films
        (an actor who worked with the same person in 5 movies has weight 5
        on that edge, so total_collabs >= degree).
    """
    degree_data = []
    for pid, deg in graph.degree():
        if deg == 0:
            continue
        total = sum(
            graph[pid][nb]['weight'] for nb in graph.neighbors(pid)
        )
        degree_data.append({
            'actor':         actors_dict[pid],
            'degree':        deg,
            'total_collabs': total,
        })

    degree_data.sort(key=lambda x: x['degree'], reverse=True)
    return degree_data[:n]


def top_actors_by_centrality(graph, actors_dict, n=15):
    """Return the top-N actors by betweenness centrality.

    Betweenness centrality measures how often an actor lies on the shortest
    path between other actors — a "broker" or "connector" role in the network.
    This is computationally expensive on the full graph; it runs quickly on
    filtered subgraphs.

    Parameters
    ----------
    graph : nx.Graph
    actors_dict : dict[int, Actor]
    n : int

    Returns
    -------
    list[dict]
        Each dict: actor (Actor), centrality (float)
    """
    # Use the largest connected component to avoid divide-by-zero issues
    largest_cc = max(nx.connected_components(graph), key=len)
    subg = graph.subgraph(largest_cc)

    centrality = nx.betweenness_centrality(subg, normalized=True)
    ranked = sorted(centrality.items(), key=lambda x: x[1], reverse=True)[:n]

    return [
        {'actor': actors_dict[pid], 'centrality': round(score, 6)}
        for pid, score in ranked
        if pid in actors_dict
    ]


# ---------------------------------------------------------------------------
# Mode 4 — Compare Networks
# ---------------------------------------------------------------------------

def compare_networks(cg, filter_a, filter_b, actors_dict, top_n=5):
    """Compare two differently-filtered subgraphs side by side.

    This is the project's signature feature: the same underlying data produces
    structurally different networks depending on the analytical lens applied.

    Parameters
    ----------
    cg : CollaborationGraph
        The full graph object (needed to call get_subgraph).
    filter_a, filter_b : dict
        Each is a dict with optional keys: 'genres', 'year_range', 'min_rating'.
        Example: {'genres': ['Action'], 'min_rating': 7.0}
    actors_dict : dict[int, Actor]
    top_n : int
        How many top actors to include in each side's summary.

    Returns
    -------
    dict with keys:
        'graph_a', 'graph_b'     — the two nx.Graph subgraphs
        'stats_a', 'stats_b'     — graph_stats() dicts
        'top_degree_a', 'top_degree_b'  — top actors by degree
        'label_a', 'label_b'     — human-readable filter descriptions
    """
    graph_a = cg.get_subgraph(**filter_a)
    graph_b = cg.get_subgraph(**filter_b)

    return {
        'graph_a':      graph_a,
        'graph_b':      graph_b,
        'stats_a':      cg.graph_stats(graph_a),
        'stats_b':      cg.graph_stats(graph_b),
        'top_degree_a': top_actors_by_degree(graph_a, actors_dict, n=top_n),
        'top_degree_b': top_actors_by_degree(graph_b, actors_dict, n=top_n),
        'label_a':      _filter_label(filter_a),
        'label_b':      _filter_label(filter_b),
    }


def _filter_label(filter_dict):
    """Generate a readable label from a filter dict."""
    parts = []
    if filter_dict.get('genres'):
        parts.append(', '.join(filter_dict['genres']))
    if filter_dict.get('year_range'):
        parts.append(f"{filter_dict['year_range'][0]}–{filter_dict['year_range'][1]}")
    if filter_dict.get('min_rating') is not None:
        parts.append(f"Rating ≥ {filter_dict['min_rating']}")
    return ' | '.join(parts) if parts else 'Full Network'
