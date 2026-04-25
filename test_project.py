"""
test_project.py
---------------
Test suite for the Hollywood Actor Collaboration Network.

Reading these tests tells you what the program does:
  - Movie.matches_filter() enforces genre, year, and rating conditions
  - CollaborationGraph.get_subgraph() returns a smaller, valid subgraph
  - Collaboration edges have correct weights (= number of shared films)
  - search_collaborators() returns only actors reachable in the subgraph
  - shortest_path() returns valid paths and handles disconnected actors gracefully
  - top_actors_by_degree() returns correct ranking order

Run with:
    pytest test_project.py -v
"""

import pytest
import networkx as nx

from classes import Movie, Actor, CollaborationGraph
from interactions import (
    search_collaborators,
    shortest_path,
    top_actors_by_degree,
    compare_networks,
)


# ---------------------------------------------------------------------------
# Fixtures: build a small, controlled graph for deterministic tests
# ---------------------------------------------------------------------------

@pytest.fixture(scope='module')
def small_graph():
    """
    Build a tiny collaboration graph with known structure:

    Movies:
        M1 — Action, 2005, rating=8.0 — cast: A1, A2, A3
        M2 — Drama,  2005, rating=7.0 — cast: A2, A3, A4
        M3 — Action, 1990, rating=6.0 — cast: A1, A4
        M4 — Horror, 2010, rating=5.0 — cast: A5, A6

    Expected full-graph edges (and weights):
        A1–A2: 1  (M1)
        A1–A3: 1  (M1)
        A2–A3: 2  (M1, M2)
        A2–A4: 1  (M2)
        A3–A4: 1  (M2)
        A1–A4: 1  (M3)
        A5–A6: 1  (M4)

    A5 and A6 form a separate component.
    """
    movies_data = [
        {'movie_id': 1, 'title': 'Alpha',   'genres': ['Action'],         'year': 2005, 'rating': 8.0, 'vote_count': 500},
        {'movie_id': 2, 'title': 'Beta',    'genres': ['Drama'],          'year': 2005, 'rating': 7.0, 'vote_count': 300},
        {'movie_id': 3, 'title': 'Gamma',   'genres': ['Action'],         'year': 1990, 'rating': 6.0, 'vote_count': 200},
        {'movie_id': 4, 'title': 'Delta',   'genres': ['Horror'],         'year': 2010, 'rating': 5.0, 'vote_count': 100},
    ]
    cast_data = [
        # M1
        {'movie_id': 1, 'person_id': 1, 'name': 'Actor One',   'cast_order': 0},
        {'movie_id': 1, 'person_id': 2, 'name': 'Actor Two',   'cast_order': 1},
        {'movie_id': 1, 'person_id': 3, 'name': 'Actor Three', 'cast_order': 2},
        # M2
        {'movie_id': 2, 'person_id': 2, 'name': 'Actor Two',   'cast_order': 0},
        {'movie_id': 2, 'person_id': 3, 'name': 'Actor Three', 'cast_order': 1},
        {'movie_id': 2, 'person_id': 4, 'name': 'Actor Four',  'cast_order': 2},
        # M3
        {'movie_id': 3, 'person_id': 1, 'name': 'Actor One',   'cast_order': 0},
        {'movie_id': 3, 'person_id': 4, 'name': 'Actor Four',  'cast_order': 1},
        # M4
        {'movie_id': 4, 'person_id': 5, 'name': 'Actor Five',  'cast_order': 0},
        {'movie_id': 4, 'person_id': 6, 'name': 'Actor Six',   'cast_order': 1},
    ]
    cg = CollaborationGraph()
    cg.build(movies_data, cast_data)
    return cg


# ---------------------------------------------------------------------------
# Movie.matches_filter tests
# ---------------------------------------------------------------------------

class TestMovieFilter:

    def test_no_filter_always_matches(self):
        m = Movie(1, 'Test', ['Action'], 2005, 7.0, 100)
        assert m.matches_filter() is True

    def test_genre_match(self):
        m = Movie(1, 'Test', ['Action', 'Drama'], 2005, 7.0, 100)
        assert m.matches_filter(genres=['Drama']) is True

    def test_genre_no_match(self):
        m = Movie(1, 'Test', ['Comedy'], 2005, 7.0, 100)
        assert m.matches_filter(genres=['Action']) is False

    def test_year_range_match(self):
        m = Movie(1, 'Test', ['Drama'], 2000, 7.0, 100)
        assert m.matches_filter(year_range=(1990, 2010)) is True

    def test_year_range_boundary_inclusive(self):
        m = Movie(1, 'Test', ['Drama'], 1990, 7.0, 100)
        assert m.matches_filter(year_range=(1990, 2010)) is True

    def test_year_range_out(self):
        m = Movie(1, 'Test', ['Drama'], 1985, 7.0, 100)
        assert m.matches_filter(year_range=(1990, 2010)) is False

    def test_min_rating_match(self):
        m = Movie(1, 'Test', ['Drama'], 2000, 8.5, 100)
        assert m.matches_filter(min_rating=8.0) is True

    def test_min_rating_exact(self):
        m = Movie(1, 'Test', ['Drama'], 2000, 8.0, 100)
        assert m.matches_filter(min_rating=8.0) is True

    def test_min_rating_fail(self):
        m = Movie(1, 'Test', ['Drama'], 2000, 6.0, 100)
        assert m.matches_filter(min_rating=8.0) is False

    def test_combined_all_pass(self):
        m = Movie(1, 'Test', ['Action'], 2005, 8.0, 100)
        assert m.matches_filter(genres=['Action'], year_range=(2000, 2010), min_rating=7.0) is True

    def test_combined_one_fail(self):
        m = Movie(1, 'Test', ['Action'], 2005, 6.0, 100)
        # rating fails
        assert m.matches_filter(genres=['Action'], year_range=(2000, 2010), min_rating=7.0) is False


# ---------------------------------------------------------------------------
# CollaborationGraph.build tests
# ---------------------------------------------------------------------------

class TestGraphBuild:

    def test_node_count(self, small_graph):
        """All 6 unique actors should be nodes."""
        assert small_graph.full_graph.number_of_nodes() == 6

    def test_edge_count(self, small_graph):
        """7 distinct collaboration edges expected (see fixture docstring)."""
        assert small_graph.full_graph.number_of_edges() == 7

    def test_edge_weight_single_film(self, small_graph):
        """A1–A2 shared only M1, so weight should be 1."""
        assert small_graph.full_graph[1][2]['weight'] == 1

    def test_edge_weight_two_films(self, small_graph):
        """A2–A3 shared M1 and M2, so weight should be 2."""
        assert small_graph.full_graph[2][3]['weight'] == 2

    def test_actor_filmography(self, small_graph):
        """Actor Two appeared in M1 and M2."""
        actor = small_graph.actors[2]
        movie_ids = actor.get_movie_ids()
        assert 1 in movie_ids and 2 in movie_ids

    def test_name_lookup(self, small_graph):
        """Name index should find Actor One by lowercase partial match."""
        results = small_graph.find_actor('actor one')
        assert len(results) == 1
        assert results[0].person_id == 1

    def test_duplicate_name_both_returned(self):
        """Two actors with the same name must both appear in find_actor results.

        This guards against the silent-overwrite bug where name_to_id was a
        plain dict (name -> single pid), causing the second actor to replace
        the first and making one of them unfindable by name search.
        """
        movies_data = [
            {'movie_id': 10, 'title': 'Film X', 'genres': ['Action'], 'year': 2000, 'rating': 7.0, 'vote_count': 100},
            {'movie_id': 11, 'title': 'Film Y', 'genres': ['Drama'],  'year': 2001, 'rating': 7.5, 'vote_count': 100},
        ]
        cast_data = [
            # Two completely different actors who happen to share the same name
            {'movie_id': 10, 'person_id': 101, 'name': 'John Smith', 'cast_order': 0},
            {'movie_id': 11, 'person_id': 102, 'name': 'John Smith', 'cast_order': 0},
        ]
        cg = CollaborationGraph()
        cg.build(movies_data, cast_data)

        results = cg.find_actor('john smith')
        result_ids = {a.person_id for a in results}

        # Both actors must be findable — neither should be silently dropped
        assert 101 in result_ids, "First 'John Smith' (pid=101) was lost due to name collision"
        assert 102 in result_ids, "Second 'John Smith' (pid=102) was lost due to name collision"
        assert len(results) == 2


# ---------------------------------------------------------------------------
# CollaborationGraph.get_subgraph tests
# ---------------------------------------------------------------------------

class TestGetSubgraph:

    def test_action_subgraph_excludes_drama_edge(self, small_graph):
        """A2–A4 collaborated only in the Drama film (M2); edge absent in Action subgraph."""
        sub = small_graph.get_subgraph(genres=['Action'])
        assert not sub.has_edge(2, 4)

    def test_action_subgraph_includes_action_edge(self, small_graph):
        """A1–A2 collaborated in Action film M1; edge present."""
        sub = small_graph.get_subgraph(genres=['Action'])
        assert sub.has_edge(1, 2)

    def test_subgraph_smaller_than_full(self, small_graph):
        """A genre-filtered subgraph should have fewer or equal edges than the full graph."""
        sub = small_graph.get_subgraph(genres=['Action'])
        assert sub.number_of_edges() <= small_graph.full_graph.number_of_edges()

    def test_year_filter_excludes_old_film(self, small_graph):
        """M3 is from 1990; year_range=(2000,2026) should exclude A1–A4 edge."""
        sub = small_graph.get_subgraph(year_range=(2000, 2026))
        assert not sub.has_edge(1, 4)

    def test_rating_filter_excludes_low_rated(self, small_graph):
        """M4 (Horror, rating=5.0) should be excluded when min_rating=6.0; A5–A6 edge gone."""
        sub = small_graph.get_subgraph(min_rating=6.0)
        assert not sub.has_edge(5, 6)

    def test_high_rating_subgraph_only_has_M1_edges(self, small_graph):
        """min_rating=8.0 only leaves M1 (rating=8.0). Only M1 edges should remain."""
        sub = small_graph.get_subgraph(min_rating=8.0)
        # M1 edges: A1-A2, A1-A3, A2-A3
        assert sub.has_edge(1, 2)
        assert sub.has_edge(1, 3)
        assert sub.has_edge(2, 3)
        # M2, M3, M4 edges should be gone
        assert not sub.has_edge(2, 4)
        assert not sub.has_edge(1, 4)
        assert not sub.has_edge(5, 6)

    def test_no_filter_returns_full_graph(self, small_graph):
        """Calling get_subgraph with no args should return the full graph."""
        result = small_graph.get_subgraph()
        assert result is small_graph.full_graph

    def test_subgraph_edge_weight_recomputed(self, small_graph):
        """A2–A3 weight=2 in full graph; in Action-only subgraph it should be 1 (only M1)."""
        sub = small_graph.get_subgraph(genres=['Action'])
        assert sub[2][3]['weight'] == 1


# ---------------------------------------------------------------------------
# search_collaborators tests
# ---------------------------------------------------------------------------

class TestSearchCollaborators:

    def test_returns_correct_neighbors(self, small_graph):
        """Actor One's collaborators in the full graph: A2, A3, A4."""
        results = search_collaborators(small_graph.full_graph, 1, small_graph.actors)
        ids = {r['actor'].person_id for r in results}
        assert ids == {2, 3, 4}

    def test_sorted_by_collab_count(self, small_graph):
        """Actor Two has the highest collab count with Actor Three (weight=2); should be first."""
        results = search_collaborators(small_graph.full_graph, 2, small_graph.actors)
        assert results[0]['actor'].person_id == 3
        assert results[0]['collab_count'] == 2

    def test_filtered_subgraph_fewer_collaborators(self, small_graph):
        """In Drama-only subgraph, Actor One has no collaborators (they only acted in Action films)."""
        drama_sub = small_graph.get_subgraph(genres=['Drama'])
        results = search_collaborators(drama_sub, 1, small_graph.actors)
        assert results == []

    def test_nonexistent_actor_returns_empty(self, small_graph):
        """A person_id not in the graph should return an empty list, not raise an error."""
        results = search_collaborators(small_graph.full_graph, 9999, small_graph.actors)
        assert results == []


# ---------------------------------------------------------------------------
# shortest_path tests
# ---------------------------------------------------------------------------

class TestShortestPath:

    def test_direct_connection(self, small_graph):
        """A1 and A2 both in M1 — path length should be 1."""
        result = shortest_path(small_graph.full_graph, 1, 2, small_graph.actors)
        assert result['found'] is True
        assert result['length'] == 1

    def test_two_hop_path(self, small_graph):
        """A1 and A3 are directly connected (both in M1) — path length 1."""
        result = shortest_path(small_graph.full_graph, 1, 3, small_graph.actors)
        assert result['found'] is True
        assert result['length'] == 1

    def test_path_crosses_components(self, small_graph):
        """A1 and A5 are in separate components — no path should exist."""
        result = shortest_path(small_graph.full_graph, 1, 5, small_graph.actors)
        assert result['found'] is False

    def test_filter_disconnects_actors(self, small_graph):
        """A1–A4 are connected via M3 (Action, 1990).
        With year_range=(2000, 2026), M3 is excluded, so A1 and A4 must go through A2 or A3.
        Path should still exist but be longer."""
        sub = small_graph.get_subgraph(year_range=(2000, 2026))
        # Direct A1-A4 edge (via M3) should be gone
        assert not sub.has_edge(1, 4)
        # But path A1 -> A2/A3 -> A4 should still exist
        result = shortest_path(sub, 1, 4, small_graph.actors)
        assert result['found'] is True
        assert result['length'] == 2

    def test_same_actor_returns_error(self, small_graph):
        """Searching the path from an actor to themselves should return found=False."""
        result = shortest_path(small_graph.full_graph, 1, 1, small_graph.actors)
        assert result['found'] is False


# ---------------------------------------------------------------------------
# top_actors_by_degree tests
# ---------------------------------------------------------------------------

class TestTopActorsByDegree:

    def test_correct_ranking_order(self, small_graph):
        """A1–A4 all have degree 3; they should all rank above A5 and A6 (degree 1)."""
        ranked = top_actors_by_degree(small_graph.full_graph, small_graph.actors, n=6)
        top4_ids = {r['actor'].person_id for r in ranked[:4]}
        assert top4_ids == {1, 2, 3, 4}
        # A5 and A6 should be at the bottom
        bottom2_ids = {r['actor'].person_id for r in ranked[4:]}
        assert bottom2_ids == {5, 6}

    def test_respects_n_limit(self, small_graph):
        ranked = top_actors_by_degree(small_graph.full_graph, small_graph.actors, n=3)
        assert len(ranked) <= 3

    def test_isolated_nodes_excluded(self, small_graph):
        """Actors with degree 0 in the subgraph should not appear in rankings."""
        # In Action subgraph, A5 and A6 don't appear (M4 is Horror)
        sub = small_graph.get_subgraph(genres=['Action'])
        ranked = top_actors_by_degree(sub, small_graph.actors, n=10)
        ids = {r['actor'].person_id for r in ranked}
        assert 5 not in ids
        assert 6 not in ids


# ---------------------------------------------------------------------------
# graph_stats tests
# ---------------------------------------------------------------------------

class TestGraphStats:

    def test_stats_keys_present(self, small_graph):
        stats = small_graph.graph_stats()
        for key in ('nodes', 'edges', 'density', 'avg_degree', 'components'):
            assert key in stats

    def test_full_graph_components(self, small_graph):
        """Full graph has 2 components: {A1,A2,A3,A4} and {A5,A6}."""
        stats = small_graph.graph_stats()
        assert stats['components'] == 2

    def test_subgraph_stats_use_subgraph(self, small_graph):
        """graph_stats() on the Action subgraph should reflect Action data."""
        sub = small_graph.get_subgraph(genres=['Action'])
        full_stats = small_graph.graph_stats()
        sub_stats  = small_graph.graph_stats(sub)
        assert sub_stats['edges'] <= full_stats['edges']
