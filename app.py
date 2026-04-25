"""
app.py
------
Streamlit interface for the Hollywood Actor Collaboration Network.

Run with:
    streamlit run app.py

Layout
------
Sidebar  : global filter controls (genre, year range, min rating)
Tab 1    : Actor Explorer   -- search an actor, see their ego network graph + collaborator table
Tab 2    : Network Rankings -- top actors by degree, with an interactive graph of their connections
Tab 3    : Shortest Path    -- collaboration chain between two actors
Tab 4    : Compare Networks -- side-by-side structural comparison of two filter configurations
"""

import streamlit as st
import streamlit.components.v1 as components
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt

from graph_builder import build_graph
from interactions import (
    search_collaborators,
    shortest_path,
    top_actors_by_degree,
    top_actors_by_centrality,
    compare_networks,
)
from graph_viz import overview_html, ego_network_html, top_actors_html
from streamlit_searchbox import st_searchbox

# ---------------------------------------------------------------------------
# Page config
# ---------------------------------------------------------------------------

st.set_page_config(
    page_title="Hollywood Collaboration Network",
    page_icon="🎬",
    layout="wide",
)

# ---------------------------------------------------------------------------
# Load graph (cached -- built once per session)
# ---------------------------------------------------------------------------

@st.cache_resource(show_spinner="Building collaboration graph (one-time setup)...")
def get_graph():
    return build_graph(verbose=False)

cg = get_graph()

ALL_GENRES = sorted([
    'Action', 'Adventure', 'Animation', 'Comedy', 'Crime', 'Documentary',
    'Drama', 'Family', 'Fantasy', 'History', 'Horror', 'Music', 'Mystery',
    'Romance', 'Science Fiction', 'TV Movie', 'Thriller', 'War', 'Western'
])

# ---------------------------------------------------------------------------
# Sidebar -- global filters
# ---------------------------------------------------------------------------

st.sidebar.title("🎬 Hollywood Network")
st.sidebar.markdown("Adjust the filters below. Every tab updates to reflect the filtered network.")
st.sidebar.markdown("### Filters")

selected_genres = st.sidebar.multiselect(
    "Genre (leave blank = all genres)",
    options=ALL_GENRES,
    default=[],
)

year_range = st.sidebar.slider(
    "Release Year",
    min_value=1920,
    max_value=2024,
    value=(1980, 2024),
    step=1,
)

min_rating = st.sidebar.slider(
    "Minimum Rating (TMDB)",
    min_value=0.0,
    max_value=10.0,
    value=0.0,
    step=0.5,
)

# Build the active subgraph from sidebar filters
@st.cache_data(show_spinner="Filtering network...")
def get_subgraph(genres_tuple, year_range, min_rating):
    genres = list(genres_tuple) if genres_tuple else None
    rating = min_rating if min_rating > 0 else None
    return cg.get_subgraph(genres=genres, year_range=year_range, min_rating=rating)

active_genres = tuple(selected_genres) if selected_genres else ()
active_graph  = get_subgraph(active_genres, year_range, min_rating)
active_stats  = cg.graph_stats(active_graph)

# Sidebar stats
st.sidebar.markdown("---")
st.sidebar.markdown("### Active Network")
st.sidebar.metric("Actors (nodes)", f"{active_stats['nodes']:,}")
st.sidebar.metric("Collaboration edges", f"{active_stats['edges']:,}")
st.sidebar.metric("Avg collaborators", active_stats['avg_degree'])
st.sidebar.metric("Network density", active_stats['density'])

# ---------------------------------------------------------------------------
# Main title
# ---------------------------------------------------------------------------

st.title("Who Connects Hollywood?")
st.markdown(
    "A **genre- and rating-aware** actor collaboration network. "
    "Use the sidebar filters to change the analytical lens -- watch how "
    "the network structure and its central actors shift."
)

tab0, tab1, tab2, tab3, tab4 = st.tabs([
    "🌐 Overview",
    "🎭 Actor Explorer",
    "🏆 Network Rankings",
    "🔗 Shortest Path",
    "⚖️ Compare Networks",
])

# ---------------------------------------------------------------------------
# Tab 0 -- Overview
# ---------------------------------------------------------------------------

with tab0:
    st.header("Hollywood Collaboration Network — Overview")
    st.markdown(
        "This graph shows the **most connected actors** in the current filtered network. "
        "Node **size** = number of unique collaborators. Node **color** = dominant genre. "
        "Edges appear only between actors who have worked together directly. "
        "Use the sidebar filters to reshape the network and watch who rises or falls."
    )

    top_n = st.slider(
        "Number of top actors to display", min_value=20, max_value=150, value=80, step=10
    )

    with st.spinner("Rendering overview graph..."):
        html_overview = overview_html(active_graph, cg.actors, top_n=top_n)
    components.html(html_overview, height=660, scrolling=False)

    st.caption(
        "Drag nodes to rearrange. Scroll to zoom. Hover a node for details. "
        "Top-10 actors are labeled with their rank (#1, #2 ...)."
    )

    # Genre color legend
    st.markdown("**Node color legend (dominant genre):**")
    from graph_viz import GENRE_COLORS
    legend_cols = st.columns(5)
    for i, (genre, color) in enumerate(sorted(GENRE_COLORS.items())):
        legend_cols[i % 5].markdown(
            f"<span style='color:{color}; font-size:18px'>&#9632;</span> {genre}",
            unsafe_allow_html=True,
        )

# ---------------------------------------------------------------------------
# Tab 1 -- Actor Explorer
# ---------------------------------------------------------------------------

with tab1:
    st.header("Actor Explorer")
    st.markdown(
        "Search for an actor to see their **interactive collaboration network** "
        "and a ranked list of collaborators within the current filter."
    )

    def search_actors(query: str):
        """Return a list of actor name strings matching the query.
        Called on every keystroke by st_searchbox."""
        if not query or len(query) < 2:
            return []
        matches = cg.find_actor(query)
        return [a.name for a in matches[:40]]

    selected_name = st_searchbox(
        search_actors,
        placeholder="Start typing a name, e.g. Tom Hanks ...",
        label="Search actor",
        key="actor_searchbox",
    )

    actor = None
    if selected_name:
        results = cg.find_actor(selected_name)
        if results:
            # find exact match first, then fall back to first result
            actor = next((a for a in results if a.name == selected_name), results[0])

    if actor is not None:
        st.subheader(f"{actor.name}")
        col1, col2 = st.columns(2)
        col1.metric("Total movies in dataset", len(actor.movies))

        filtered_movies = actor.filtered_movies(
            genres=list(active_genres) or None,
            year_range=year_range,
            min_rating=min_rating if min_rating > 0 else None,
        )
        col2.metric("Movies in filtered network", len(filtered_movies))

        collabs = search_collaborators(active_graph, actor.person_id, cg.actors)

        if not collabs:
            st.info("No collaborators found in this filtered network. Try relaxing the filters.")
        else:
            # -- Interactive network graph --
            st.markdown("#### Collaboration Network")
            max_nb = st.slider(
                "Max neighbors to display in graph",
                min_value=5, max_value=50, value=20, key="tab1_nb"
            )
            show_sec = st.checkbox(
                "Show connections between collaborators", value=False, key="tab1_sec"
            )

            html = ego_network_html(
                active_graph,
                actor.person_id,
                cg.actors,
                max_neighbors=max_nb,
                show_secondary=show_sec,
            )
            components.html(html, height=540, scrolling=False)

            st.caption(
                "Pink node = searched actor. Blue nodes = collaborators. "
                "Node size reflects collaboration count. Hover for details. Drag to rearrange."
            )

            # -- Collaborator table --
            st.markdown(f"#### All {len(collabs)} Collaborators")
            rows = []
            for c in collabs[:50]:
                movies_str = ', '.join(
                    f"{m.title} ({m.year})"
                    for m in sorted(c['shared_movies'], key=lambda m: m.year)
                )
                rows.append({
                    'Collaborator': c['actor'].name,
                    'Shared Films': c['collab_count'],
                    'Movies':       movies_str,
                })
            st.dataframe(rows, use_container_width=True, hide_index=True)

            # -- Bar chart --
            if len(collabs) > 1:
                top20 = collabs[:20]
                fig, ax = plt.subplots(figsize=(8, max(3, len(top20) * 0.35)))
                names_  = [c['actor'].name for c in reversed(top20)]
                counts_ = [c['collab_count'] for c in reversed(top20)]
                ax.barh(names_, counts_, color='steelblue')
                ax.set_xlabel("Number of shared films")
                ax.set_title(f"Top collaborators of {actor.name}")
                plt.tight_layout()
                st.pyplot(fig)
                plt.close(fig)

# ---------------------------------------------------------------------------
# Tab 2 -- Network Rankings
# ---------------------------------------------------------------------------

with tab2:
    st.header("Network Rankings")
    st.markdown(
        "Who are the most **connected** actors in the filtered network? "
        "Notice how the rankings change as you apply different genre or rating filters."
    )

    n_results = st.slider("Number of actors to show", min_value=5, max_value=30, value=15)
    rank_mode = st.radio(
        "Rank by",
        ["Degree (# unique collaborators)", "Betweenness Centrality (broker score)"],
        horizontal=True,
    )

    if rank_mode.startswith("Degree"):
        ranked = top_actors_by_degree(active_graph, cg.actors, n=n_results)

        rows = [
            {
                'Rank':                i + 1,
                'Actor':               r['actor'].name,
                'Collaborators':       r['degree'],
                'Total Films Together': r['total_collabs'],
            }
            for i, r in enumerate(ranked)
        ]
        st.dataframe(rows, use_container_width=True, hide_index=True)

        # Interactive graph of top actors
        st.markdown("#### How the top actors connect to each other")
        top_ids = [r['actor'].person_id for r in ranked]
        html = top_actors_html(active_graph, top_ids, cg.actors)
        components.html(html, height=500, scrolling=False)
        st.caption(
            "Each node is a top-ranked actor. Edges appear only where two top actors "
            "have collaborated directly. Hover for details. Drag to rearrange."
        )

        # Bar chart
        fig, ax = plt.subplots(figsize=(8, max(4, n_results * 0.4)))
        names_  = [r['actor'].name for r in reversed(ranked)]
        degrees = [r['degree'] for r in reversed(ranked)]
        ax.barh(names_, degrees, color='darkorange')
        ax.set_xlabel("Number of unique collaborators")
        ax.set_title("Most Connected Actors")
        plt.tight_layout()
        st.pyplot(fig)
        plt.close(fig)

    else:
        with st.spinner("Computing betweenness centrality (this may take a moment)..."):
            ranked = top_actors_by_centrality(active_graph, cg.actors, n=n_results)

        rows = [
            {'Rank': i + 1, 'Actor': r['actor'].name, 'Centrality': r['centrality']}
            for i, r in enumerate(ranked)
        ]
        st.dataframe(rows, use_container_width=True, hide_index=True)

        # Interactive graph
        top_ids = [r['actor'].person_id for r in ranked]
        html = top_actors_html(active_graph, top_ids, cg.actors)
        components.html(html, height=500, scrolling=False)
        st.caption("Hover nodes for details. Drag to rearrange.")

        fig, ax = plt.subplots(figsize=(8, max(4, n_results * 0.4)))
        names_ = [r['actor'].name for r in reversed(ranked)]
        scores = [r['centrality'] for r in reversed(ranked)]
        ax.barh(names_, scores, color='seagreen')
        ax.set_xlabel("Betweenness Centrality")
        ax.set_title("Top Broker/Connector Actors")
        plt.tight_layout()
        st.pyplot(fig)
        plt.close(fig)

# ---------------------------------------------------------------------------
# Tab 3 -- Shortest Path
# ---------------------------------------------------------------------------

with tab3:
    st.header("Shortest Collaboration Path")
    st.markdown(
        "Find the shortest collaboration chain between two actors **within the current filter**. "
        "Unlike a static Kevin Bacon graph, this path can disappear or change length "
        "when you tighten the genre or rating filters -- try it!"
    )

    def search_actors_path(query: str):
        if not query or len(query) < 2:
            return []
        return [a.name for a in cg.find_actor(query)[:40]]

    col_a, col_b = st.columns(2)
    with col_a:
        name_a = st_searchbox(
            search_actors_path,
            placeholder="e.g. Tom Hanks",
            label="Actor A",
            key="path_searchbox_a",
        )
    with col_b:
        name_b = st_searchbox(
            search_actors_path,
            placeholder="e.g. Scarlett Johansson",
            label="Actor B",
            key="path_searchbox_b",
        )

    if name_a and name_b:
        matches_a = cg.find_actor(name_a)
        matches_b = cg.find_actor(name_b)

        if not matches_a:
            st.warning(f"'{name_a}' not found.")
        elif not matches_b:
            st.warning(f"'{name_b}' not found.")
        else:
            actor_a = next((a for a in matches_a if a.name == name_a), matches_a[0])
            actor_b = next((a for a in matches_b if a.name == name_b), matches_b[0])

            result = shortest_path(active_graph, actor_a.person_id, actor_b.person_id, cg.actors)

            if not result['found']:
                st.error(f"No path found: {result['reason']}")
            else:
                st.success(f"Connected in **{result['length']} hop(s)**!")

                # Path steps as text
                for i, step in enumerate(result['path_edges']):
                    movie = step['shared_movies'][0]
                    extra = (
                        f" (+{len(step['shared_movies'])-1} more)"
                        if len(step['shared_movies']) > 1 else ""
                    )
                    st.markdown(
                        f"**{i+1}.** {step['actor_a'].name} -> **{step['actor_b'].name}** "
                        f"via *{movie.title}* ({movie.year}, rating {movie.rating}){extra}"
                    )

                # Path as a small interactive graph
                st.markdown("#### Path Graph")
                from pyvis.network import Network as PNet
                pnet = PNet(height="300px", width="100%", bgcolor="#1a1a2e", font_color="white")
                pnet.set_options('{"physics":{"stabilization":{"iterations":50}}}')

                path_ids = [step['actor_a'].person_id for step in result['path_edges']]
                path_ids.append(result['path_edges'][-1]['actor_b'].person_id)

                for idx, pid in enumerate(path_ids):
                    a = cg.actors[pid]
                    is_end = (idx == 0 or idx == len(path_ids) - 1)
                    pnet.add_node(
                        pid,
                        label=a.name,
                        color="#e84393" if is_end else "#4a90d9",
                        size=20 if is_end else 15,
                    )

                for step in result['path_edges']:
                    movie = step['shared_movies'][0]
                    pnet.add_edge(
                        step['actor_a'].person_id,
                        step['actor_b'].person_id,
                        title=f"{movie.title} ({movie.year})",
                        color="#cccccc",
                    )

                components.html(pnet.generate_html(), height=320, scrolling=False)
                st.caption("Pink = start/end actors. Blue = intermediate actors. Hover edges for the connecting film.")

# ---------------------------------------------------------------------------
# Tab 4 -- Compare Networks
# ---------------------------------------------------------------------------

with tab4:
    st.header("Compare Networks")
    st.markdown(
        "Set two different filter configurations and compare how the network structure changes. "
        "This is the core insight of the project: **the same actors, different lenses, different Hollywood.**"
    )

    col_left, col_right = st.columns(2)

    with col_left:
        st.subheader("Network A")
        genres_a = st.multiselect("Genre(s) A", ALL_GENRES, key="genres_a")
        year_a   = st.slider("Year Range A", 1920, 2024, (1980, 2024), key="year_a")
        rating_a = st.slider("Min Rating A", 0.0, 10.0, 0.0, 0.5, key="rating_a")

    with col_right:
        st.subheader("Network B")
        genres_b = st.multiselect("Genre(s) B", ALL_GENRES, key="genres_b")
        year_b   = st.slider("Year Range B", 1920, 2024, (1980, 2024), key="year_b")
        rating_b = st.slider("Min Rating B", 0.0, 10.0, 0.0, 0.5, key="rating_b")

    # Build current filter keys to detect when settings change
    current_filter_key = str((
        tuple(sorted(genres_a)), year_a, rating_a,
        tuple(sorted(genres_b)), year_b, rating_b,
    ))

    # Show a stale-result warning if user changed filters after last compare
    if (
        'compare_result' in st.session_state
        and st.session_state.get('compare_filter_key') != current_filter_key
    ):
        st.warning("Filter settings changed since last comparison -- click Compare to refresh.")

    if st.button("Compare", type="primary"):
        filter_a = {
            'genres':     genres_a or None,
            'year_range': year_a,
            'min_rating': rating_a if rating_a > 0 else None,
        }
        filter_b = {
            'genres':     genres_b or None,
            'year_range': year_b,
            'min_rating': rating_b if rating_b > 0 else None,
        }

        with st.spinner("Comparing networks..."):
            comp = compare_networks(cg, filter_a, filter_b, cg.actors, top_n=5)

            # Pre-render the pyvis HTML now (while spinner is active)
            top_ids_a = [r['actor'].person_id for r in comp['top_degree_a']]
            top_ids_b = [r['actor'].person_id for r in comp['top_degree_b']]
            html_a = top_actors_html(comp['graph_a'], top_ids_a, cg.actors, height="320px")
            html_b = top_actors_html(comp['graph_b'], top_ids_b, cg.actors, height="320px")

        # Persist everything in session_state so results survive Streamlit reruns
        st.session_state['compare_result']     = comp
        st.session_state['compare_html_a']     = html_a
        st.session_state['compare_html_b']     = html_b
        st.session_state['compare_filter_key'] = current_filter_key

    # Display results from session_state (persists across reruns)
    if 'compare_result' in st.session_state:
        comp   = st.session_state['compare_result']
        html_a = st.session_state['compare_html_a']
        html_b = st.session_state['compare_html_b']

        st.markdown("---")
        st.subheader("Structural Comparison")

        col1, col2 = st.columns(2)
        with col1:
            st.markdown(f"**Network A: {comp['label_a']}**")
            sa = comp['stats_a']
            st.metric("Edges", f"{sa['edges']:,}")
            st.metric("Avg Degree", sa['avg_degree'])
            st.metric("Density", sa['density'])
            st.metric("Components", sa['components'])
            st.markdown("**Top 5 actors by degree:**")
            for i, r in enumerate(comp['top_degree_a']):
                st.markdown(f"{i+1}. {r['actor'].name} ({r['degree']} collaborators)")
            components.html(html_a, height=330, scrolling=False)

        with col2:
            st.markdown(f"**Network B: {comp['label_b']}**")
            sb = comp['stats_b']
            st.metric("Edges", f"{sb['edges']:,}")
            st.metric("Avg Degree", sb['avg_degree'])
            st.metric("Density", sb['density'])
            st.metric("Components", sb['components'])
            st.markdown("**Top 5 actors by degree:**")
            for i, r in enumerate(comp['top_degree_b']):
                st.markdown(f"{i+1}. {r['actor'].name} ({r['degree']} collaborators)")
            components.html(html_b, height=330, scrolling=False)

        # Overlap insight
        names_a = {r['actor'].name for r in comp['top_degree_a']}
        names_b = {r['actor'].name for r in comp['top_degree_b']}
        overlap  = names_a & names_b
        if overlap:
            st.info(f"Actors in both top-5 lists: **{', '.join(overlap)}**")
        else:
            st.success("No overlap in top-5 actors -- these networks have very different power structures.")
