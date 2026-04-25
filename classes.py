"""
classes.py
----------
Core domain classes for the Hollywood Actor Collaboration Network.

Design philosophy: filtering is the foundation of this project.
Every graph query operates on a subgraph defined by genre, year, and rating filters.
The CollaborationGraph.get_subgraph() method is the central mechanism that makes
this project more than a Kevin Bacon clone.
"""

import networkx as nx


# ---------------------------------------------------------------------------
# Movie
# ---------------------------------------------------------------------------

class Movie:
    """Represents a single film with its metadata.

    Attributes
    ----------
    movie_id : int
        Unique TMDB movie identifier.
    title : str
        Film title.
    genres : list[str]
        List of genre strings, e.g. ['Action', 'Drama'].
    year : int
        Release year (extracted from release_date).
    rating : float
        TMDB vote average (0–10).
    vote_count : int
        Number of votes; useful for filtering out low-confidence ratings.
    """

    def __init__(self, movie_id, title, genres, year, rating, vote_count):
        self.movie_id = movie_id
        self.title = title
        self.genres = genres          # list[str]
        self.year = year              # int
        self.rating = rating          # float
        self.vote_count = vote_count  # int

    def matches_filter(self, genres=None, year_range=None, min_rating=None):
        """Return True if this movie satisfies all provided filter conditions.

        Parameters
        ----------
        genres : list[str] or None
            If provided, the movie must share at least one genre with this list.
        year_range : tuple(int, int) or None
            Inclusive (start, end) year range.
        min_rating : float or None
            Minimum vote_average required.

        Returns
        -------
        bool
        """
        if genres:
            if not any(g in self.genres for g in genres):
                return False
        if year_range:
            start, end = year_range
            if not (start <= self.year <= end):
                return False
        if min_rating is not None:
            if self.rating < min_rating:
                return False
        return True

    def __repr__(self):
        genre_str = ', '.join(self.genres) if self.genres else 'Unknown'
        return f"Movie({self.movie_id}, '{self.title}', {self.year}, rating={self.rating}, genres=[{genre_str}])"


# ---------------------------------------------------------------------------
# Actor
# ---------------------------------------------------------------------------

class Actor:
    """Represents an actor/actress and their filmography.

    Attributes
    ----------
    person_id : int
        Unique TMDB person identifier.
    name : str
        Full name.
    movies : list[Movie]
        All movies this actor appears in (within the loaded dataset).
    """

    def __init__(self, person_id, name):
        self.person_id = person_id
        self.name = name
        self.movies = []   # populated by CollaborationGraph.build()

    def add_movie(self, movie):
        """Add a Movie to this actor's filmography (avoids duplicates)."""
        if movie not in self.movies:
            self.movies.append(movie)

    def get_movie_ids(self):
        """Return the set of movie_ids this actor has appeared in."""
        return {m.movie_id for m in self.movies}

    def filtered_movies(self, genres=None, year_range=None, min_rating=None):
        """Return the subset of this actor's movies that match the given filters."""
        return [m for m in self.movies if m.matches_filter(genres, year_range, min_rating)]

    def __repr__(self):
        return f"Actor({self.person_id}, '{self.name}', {len(self.movies)} movies)"


# ---------------------------------------------------------------------------
# CollaborationGraph
# ---------------------------------------------------------------------------

class CollaborationGraph:
    """Actor collaboration network built from TMDB cast and movie data.

    The full graph is built once at startup. Filtered subgraphs are derived
    on demand via get_subgraph(), which is the core analytical mechanism of
    this project: different filter combinations produce structurally different
    networks, revealing how genre, era, and quality shape Hollywood's
    collaboration patterns.

    Attributes
    ----------
    full_graph : nx.Graph
        Complete collaboration graph. Nodes are person_ids (int).
        Edge attribute 'weight' = number of shared films.
        Edge attribute 'movies' = list of Movie objects shared.
    actors : dict[int, Actor]
        person_id → Actor lookup.
    movies : dict[int, Movie]
        movie_id → Movie lookup.
    name_to_id : dict[str, list[int]]
        Lowercase actor name → list of person_ids.
        A list is used because multiple real actors can share the same name
        (e.g. there are two distinct "Eddie Murphy" entries in TMDB).
        Storing all ids prevents silent overwrite of the earlier entry.
    """

    def __init__(self):
        self.full_graph = nx.Graph()
        self.actors = {}       # person_id (int) → Actor
        self.movies = {}       # movie_id (int) → Movie
        self.name_to_id = {}   # lowercase name → list[person_id]

    # ------------------------------------------------------------------
    # Building the graph
    # ------------------------------------------------------------------

    def build(self, movies_data, cast_data):
        """Construct the full collaboration graph from loaded data.

        Parameters
        ----------
        movies_data : list[dict]
            Each dict has keys: movie_id, title, genres (list), year, rating, vote_count.
        cast_data : list[dict]
            Each dict has keys: movie_id, person_id, name, cast_order.
            Only entries with cast_order <= 9 (top 10 billed) are used to keep
            the graph tractable.

        The algorithm groups cast members by movie, then creates/updates an edge
        between every pair of actors in that movie's top-10 cast.
        """
        # 1. Build Movie objects
        for row in movies_data:
            m = Movie(
                movie_id=row['movie_id'],
                title=row['title'],
                genres=row['genres'],
                year=row['year'],
                rating=row['rating'],
                vote_count=row['vote_count'],
            )
            self.movies[m.movie_id] = m

        # 2. Build Actor objects and group cast by movie
        movie_to_cast = {}   # movie_id → list of person_ids
        for row in cast_data:
            if row['cast_order'] > 9:
                continue
            pid = row['person_id']
            mid = row['movie_id']
            name = row['name']

            if pid not in self.actors:
                self.actors[pid] = Actor(pid, name)
                # Append to list so duplicate names (different person_ids) are
                # all retained rather than the later entry silently overwriting
                # the earlier one.
                self.name_to_id.setdefault(name.lower(), []).append(pid)

            if mid in self.movies:
                self.actors[pid].add_movie(self.movies[mid])

            movie_to_cast.setdefault(mid, []).append(pid)

        # 3. Add nodes
        for pid in self.actors:
            self.full_graph.add_node(pid)

        # 4. Add/update edges: for each movie, connect every pair of top-10 cast
        for mid, cast_ids in movie_to_cast.items():
            movie = self.movies.get(mid)
            if movie is None:
                continue
            cast_ids = list(set(cast_ids))  # deduplicate
            for i in range(len(cast_ids)):
                for j in range(i + 1, len(cast_ids)):
                    a, b = cast_ids[i], cast_ids[j]
                    if self.full_graph.has_edge(a, b):
                        self.full_graph[a][b]['weight'] += 1
                        self.full_graph[a][b]['movies'].append(movie)
                    else:
                        self.full_graph.add_edge(a, b, weight=1, movies=[movie])

    # ------------------------------------------------------------------
    # Core filtering method
    # ------------------------------------------------------------------

    def get_subgraph(self, genres=None, year_range=None, min_rating=None):
        """Return a filtered subgraph containing only edges (collaborations)
        that occurred in movies matching the given criteria.

        This is the project's central method. Unlike the in-class Kevin Bacon
        exercise (which uses a static graph), every analysis here runs on a
        dynamically constructed subgraph. Changing the filters changes the
        network structure — different genres, eras, or quality thresholds
        produce structurally different Hollywood collaboration networks.

        Parameters
        ----------
        genres : list[str] or None
            E.g. ['Action', 'Thriller']. Movie must match at least one.
        year_range : tuple(int, int) or None
            Inclusive (start_year, end_year).
        min_rating : float or None
            Minimum TMDB vote_average.

        Returns
        -------
        nx.Graph
            A new graph with the same node set but only edges whose underlying
            movies pass the filter. Edge 'weight' and 'movies' attributes are
            recomputed from the filtered movie list.
        """
        # If no filters at all, return full graph (avoids unnecessary copy)
        if genres is None and year_range is None and min_rating is None:
            return self.full_graph

        sub = nx.Graph()
        sub.add_nodes_from(self.full_graph.nodes())

        for u, v, data in self.full_graph.edges(data=True):
            filtered_movies = [
                m for m in data['movies']
                if m.matches_filter(genres, year_range, min_rating)
            ]
            if filtered_movies:
                sub.add_edge(u, v, weight=len(filtered_movies), movies=filtered_movies)

        return sub

    # ------------------------------------------------------------------
    # Actor name lookup
    # ------------------------------------------------------------------

    def find_actor(self, name_query):
        """Search for an actor by name (case-insensitive, partial match).

        Because name_to_id maps each lowercase name to a *list* of person_ids,
        all actors sharing a name are returned — none are silently dropped.

        Returns
        -------
        list[Actor]
            All actors whose names contain the query string, in arbitrary order.
        """
        query = name_query.lower()
        results = []
        for name_lower, pids in self.name_to_id.items():
            if query in name_lower:
                for pid in pids:
                    results.append(self.actors[pid])
        return results

    # ------------------------------------------------------------------
    # Convenience stats
    # ------------------------------------------------------------------

    def graph_stats(self, graph=None):
        """Return a summary dict of basic network statistics.

        Parameters
        ----------
        graph : nx.Graph or None
            If None, uses the full graph.

        Returns
        -------
        dict with keys: nodes, edges, density, avg_degree, components
        """
        g = graph if graph is not None else self.full_graph
        n = g.number_of_nodes()
        e = g.number_of_edges()
        degrees = [d for _, d in g.degree()]
        avg_deg = sum(degrees) / n if n > 0 else 0
        components = nx.number_connected_components(g)
        density = nx.density(g)
        return {
            'nodes': n,
            'edges': e,
            'density': round(density, 6),
            'avg_degree': round(avg_deg, 2),
            'components': components,
        }

    def __repr__(self):
        n = self.full_graph.number_of_nodes()
        e = self.full_graph.number_of_edges()
        return f"CollaborationGraph({n} actors, {e} collaboration edges)"
