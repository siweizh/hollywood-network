"""
graph_viz.py
------------
Network visualization helpers using pyvis.

Generates interactive HTML network graphs that can be embedded in Streamlit
via st.components.v1.html(). All graphs are rendered in-browser and support
drag, zoom, and hover tooltips.

Functions
---------
overview_html      : homepage overview of the top-N actors in the full network
ego_network_html   : local neighborhood of a single actor (Tab 2)
top_actors_html    : connections among the top-N most-connected actors (Tab 3)
"""

from pyvis.network import Network
import networkx as nx


# ---------------------------------------------------------------------------
# Color palette
# ---------------------------------------------------------------------------

COLOR_CENTER    = "#e84393"   # pink  — the searched actor
COLOR_NEIGHBOR  = "#4a90d9"   # blue  — direct collaborators
COLOR_SECONDARY = "#a8d8a8"   # green — collaborators-of-collaborators (if shown)
COLOR_EDGE      = "#cccccc"
COLOR_EDGE_HEAVY = "#888888"


# ---------------------------------------------------------------------------
# Genre color map (for overview node coloring)
# ---------------------------------------------------------------------------

GENRE_COLORS = {
    'Action':          '#e74c3c',
    'Adventure':       '#e67e22',
    'Animation':       '#f1c40f',
    'Comedy':          '#2ecc71',
    'Crime':           '#c0392b',
    'Documentary':     '#95a5a6',
    'Drama':           '#3498db',
    'Family':          '#1abc9c',
    'Fantasy':         '#9b59b6',
    'History':         '#d4a017',
    'Horror':          '#8e44ad',
    'Music':           '#16a085',
    'Mystery':         '#2980b9',
    'Romance':         '#e91e8c',
    'Science Fiction': '#00bcd4',
    'TV Movie':        '#607d8b',
    'Thriller':        '#e74c3c',
    'War':             '#795548',
    'Western':         '#ff9800',
}
DEFAULT_COLOR = '#4a90d9'


def _primary_genre_color(actor):
    """Return a color based on the actor's most frequent genre across their movies."""
    from collections import Counter
    genre_counts = Counter()
    for movie in actor.movies:
        for g in movie.genres:
            genre_counts[g] += 1
    if genre_counts:
        top_genre = genre_counts.most_common(1)[0][0]
        return GENRE_COLORS.get(top_genre, DEFAULT_COLOR)
    return DEFAULT_COLOR


# ---------------------------------------------------------------------------
# Overview network (Homepage)
# ---------------------------------------------------------------------------

def overview_html(graph, actors_dict, top_n=80, height="640px"):
    """Build an overview network of the top-N most connected actors.

    Shows Hollywood's power structure at a glance: which actors are the most
    central hubs, and how they cluster together. Node color reflects the actor's
    dominant genre. Node size reflects degree (number of unique collaborators).
    Only edges between these top-N actors are drawn.

    This graph is intentionally scoped to the top-N actors — rendering all
    50,000+ nodes would be unusable. The top-N captures the real shape of the
    network because high-degree nodes form the structural backbone.

    Parameters
    ----------
    graph : nx.Graph
        The (filtered) collaboration graph.
    actors_dict : dict[int, Actor]
    top_n : int
        Number of top actors to include. 50-100 is a good range.
    height : str
        CSS height of the iframe.

    Returns
    -------
    str  -- raw HTML string ready for st.components.v1.html()
    """
    # Rank all actors by degree, pick top_n
    degree_list = sorted(graph.degree(), key=lambda x: x[1], reverse=True)
    top_ids = [pid for pid, deg in degree_list if deg > 0][:top_n]

    if not top_ids:
        return "<p style='color:white'>No actors found in this subgraph.</p>"

    degrees   = dict(graph.degree())
    max_deg   = max(degrees.get(pid, 1) for pid in top_ids)

    net = Network(height=height, width="100%", bgcolor="#0d1117", font_color="white")
    net.set_options("""
    {
      "physics": {
        "barnesHut": {
          "gravitationalConstant": -12000,
          "centralGravity": 0.3,
          "springLength": 160,
          "springConstant": 0.04,
          "damping": 0.09
        },
        "stabilization": { "iterations": 150 }
      },
      "nodes": {
        "borderWidth": 1.5,
        "shadow": true
      },
      "edges": {
        "smooth": { "type": "continuous" },
        "shadow": false
      },
      "interaction": {
        "hover": true,
        "tooltipDelay": 100,
        "navigationButtons": true,
        "keyboard": true
      }
    }
    """)

    for pid in top_ids:
        actor  = actors_dict.get(pid)
        if actor is None:
            continue
        deg    = degrees.get(pid, 0)
        # Node size: scale between 12 and 45 based on relative degree
        size   = 12 + int(33 * deg / max_deg)
        color  = _primary_genre_color(actor)
        # Rank label for top-10
        rank   = next(i + 1 for i, (p, _) in enumerate(degree_list) if p == pid)
        label  = f"#{rank} {actor.name}" if rank <= 10 else actor.name

        # Build tooltip
        top_genres_counts = {}
        for m in actor.movies:
            for g in m.genres:
                top_genres_counts[g] = top_genres_counts.get(g, 0) + 1
        top_genres = sorted(top_genres_counts, key=top_genres_counts.get, reverse=True)[:3]

        net.add_node(
            pid,
            label=label,
            color=color,
            size=size,
            title=(
                f"{actor.name}\n"
                f"Collaborators in network: {deg}\n"
                f"Total movies in dataset: {len(actor.movies)}\n"
                f"Top genres: {', '.join(top_genres)}"
            ),
        )

    # Draw edges between the top-N actors only
    id_set = set(top_ids)
    for i, a in enumerate(top_ids):
        for b in top_ids[i + 1:]:
            if graph.has_edge(a, b):
                w = graph[a][b]['weight']
                net.add_edge(
                    a, b,
                    value=min(w, 8),          # cap thickness for readability
                    color="#ffffff22" if w == 1 else "#ffffff55",
                    title=f"{w} shared film(s)",
                )

    return net.generate_html()


# ---------------------------------------------------------------------------
# Ego network (Tab 2 -- Actor Explorer)
# ---------------------------------------------------------------------------

def ego_network_html(
    graph,
    center_id,
    actors_dict,
    max_neighbors=30,
    height="520px",
    show_secondary=False,
):
    """Build an interactive ego-network for a single actor.

    The center actor is rendered in pink. Their top collaborators (by edge
    weight) are shown in blue. If show_secondary=True, collaborations *between*
    those neighbors are also shown, making visible the clusters in the actor's
    immediate world.

    Parameters
    ----------
    graph : nx.Graph
        The (filtered) collaboration graph.
    center_id : int
        person_id of the actor to center on.
    actors_dict : dict[int, Actor]
    max_neighbors : int
        Cap the number of neighbors shown (sorted by collab count desc).
    height : str
        CSS height of the iframe, e.g. "520px".
    show_secondary : bool
        If True, also draw edges between neighbors.

    Returns
    -------
    str  — raw HTML string ready for st.components.v1.html()
    """
    if center_id not in graph:
        return "<p>Actor not found in the current subgraph.</p>"

    # Pick top-N neighbors by collaboration weight
    neighbors = sorted(
        graph.neighbors(center_id),
        key=lambda nb: graph[center_id][nb]['weight'],
        reverse=True,
    )[:max_neighbors]

    net = Network(height=height, width="100%", bgcolor="#1a1a2e", font_color="white")
    net.set_options("""
    {
      "physics": {
        "barnesHut": { "gravitationalConstant": -8000, "springLength": 120 },
        "stabilization": { "iterations": 100 }
      },
      "edges": { "smooth": { "type": "continuous" } }
    }
    """)

    # Center node
    center_actor = actors_dict[center_id]
    net.add_node(
        center_id,
        label=center_actor.name,
        color=COLOR_CENTER,
        size=28,
        title=f"{center_actor.name}\n{len(center_actor.movies)} movies in dataset",
        font={"size": 14, "bold": True},
    )

    # Neighbor nodes + edges to center
    neighbor_set = set(neighbors)
    for nb_id in neighbors:
        nb_actor = actors_dict[nb_id]
        edge_data = graph[center_id][nb_id]
        weight    = edge_data['weight']
        movies    = edge_data['movies']
        movie_titles = "\n".join(f"  • {m.title} ({m.year})" for m in movies[:5])
        if len(movies) > 5:
            movie_titles += f"\n  ... +{len(movies)-5} more"

        net.add_node(
            nb_id,
            label=nb_actor.name,
            color=COLOR_NEIGHBOR,
            size=10 + min(weight * 3, 20),
            title=f"{nb_actor.name}\n{weight} film(s) with {center_actor.name}:\n{movie_titles}",
        )
        net.add_edge(
            center_id, nb_id,
            value=weight,
            color=COLOR_EDGE_HEAVY if weight >= 3 else COLOR_EDGE,
            title=f"{weight} shared film(s)",
        )

    # Optional: edges between neighbors
    if show_secondary:
        for i, a in enumerate(neighbors):
            for b in neighbors[i+1:]:
                if graph.has_edge(a, b):
                    w = graph[a][b]['weight']
                    net.add_edge(a, b, value=w, color=COLOR_EDGE,
                                 title=f"{w} shared film(s)")

    return net.generate_html()


# ---------------------------------------------------------------------------
# Top-actors network (Tab 2 — Network Rankings)
# ---------------------------------------------------------------------------

def top_actors_html(
    graph,
    top_actor_ids,
    actors_dict,
    height="480px",
):
    """Draw the collaboration connections among the top-N ranked actors.

    Nodes are sized by degree. Edges only appear between actors who have
    actually collaborated; their thickness reflects collaboration count.
    This reveals whether the most-connected actors form a tight cluster
    or are spread across disconnected hubs.

    Parameters
    ----------
    graph : nx.Graph
    top_actor_ids : list[int]
        person_ids of the actors to include (in rank order).
    actors_dict : dict[int, Actor]
    height : str

    Returns
    -------
    str  — raw HTML string
    """
    net = Network(height=height, width="100%", bgcolor="#1a1a2e", font_color="white")
    net.set_options("""
    {
      "physics": {
        "barnesHut": { "gravitationalConstant": -5000, "springLength": 150 },
        "stabilization": { "iterations": 80 }
      }
    }
    """)

    # Compute degree within the subgraph for node sizing
    degrees = dict(graph.degree())
    max_deg  = max((degrees.get(pid, 1) for pid in top_actor_ids), default=1)

    for rank, pid in enumerate(top_actor_ids):
        actor  = actors_dict[pid]
        deg    = degrees.get(pid, 0)
        size   = 12 + int(24 * deg / max_deg)
        # Gradient from pink (rank 1) to blue (lower ranks)
        color  = COLOR_CENTER if rank == 0 else COLOR_NEIGHBOR

        net.add_node(
            pid,
            label=f"#{rank+1} {actor.name}",
            color=color,
            size=size,
            title=f"{actor.name}\nDegree: {deg} collaborators",
        )

    # Add edges that exist between these top actors
    id_set = set(top_actor_ids)
    for i, a in enumerate(top_actor_ids):
        for b in top_actor_ids[i+1:]:
            if graph.has_edge(a, b):
                w = graph[a][b]['weight']
                net.add_edge(
                    a, b,
                    value=w,
                    color=COLOR_EDGE_HEAVY if w >= 2 else COLOR_EDGE,
                    title=f"{w} shared film(s)",
                )

    return net.generate_html()
