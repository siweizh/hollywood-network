# Who Connects Hollywood?
### A Genre- and Rating-Aware Actor Collaboration Network

SI 507 Final Project — Siwei Zhang

---

## Overview

This project builds an interactive actor collaboration network from the TMDB (The Movie Database) dataset. Actors are nodes; two actors are connected by an edge if they appeared in the same film. Edge weight equals the number of films they shared.

The key idea — and what distinguishes this project from a static Kevin Bacon graph — is **filter-first analysis**: every query runs on a dynamically constructed subgraph defined by genre, release year, and rating. Changing the filters changes the network, revealing how Hollywood's collaboration structure shifts depending on which lens you apply.

> *Action films and Drama films produce structurally different networks with different central actors. High-rated films form tighter, denser clusters than the broader dataset. This project makes those differences visible and interactive.*

---

## Project Structure

```
hollywood_network/
├── classes.py          # Core domain classes: Movie, Actor, CollaborationGraph
├── data_loader.py      # CSV loading and cleaning
├── graph_builder.py    # Graph construction entry point
├── interactions.py     # Four query functions (all filter-aware)
├── graph_viz.py        # pyvis-based network visualizations
├── app.py              # Streamlit web interface
├── test_project.py     # pytest test suite (40 tests)
├── requirements.txt    # Python dependencies
└── README.md           # This file
```

---

## Dataset

Source: [TMDB Movie Dataset on Kaggle](https://www.kaggle.com/)

Place the following files in `../Dataset/archive/` relative to this folder:

| File | Rows | Used for |
|------|------|----------|
| `movies.csv` | 9,778 | Movie metadata (title, genres, year, rating) |
| `cast.csv` | 150,044 | Actor–movie relationships |
| `crew.csv` | 63,633 | (not used in this version) |
| `reviews.csv` | 80,935 | (not used in this version) |
| `genres.csv` | 20 | Genre reference list |

**After cleaning:** 8,640 valid movies · 51,597 unique actors · 343,526 collaboration edges

Only the top 10 billed cast members per film (`cast_order <= 9`) are included to keep the graph tractable.

---

## Setup

### 1. Install dependencies

```bash
pip install -r requirements.txt
```

Or individually:

```bash
pip install networkx streamlit matplotlib pyvis streamlit-searchbox pytest
```

### 2. Verify dataset paths

Ensure your folder structure looks like:

```
Final Project/
├── Dataset/
│   └── archive/
│       ├── movies.csv
│       ├── cast.csv
│       └── ...
└── hollywood_network/
    ├── app.py
    └── ...
```

### 3. Run the app

```bash
cd hollywood_network
streamlit run app.py
```

The browser will open automatically at `http://localhost:8501`. The graph builds on first load (roughly 10–20 seconds); subsequent interactions are fast.

---

## Features

### Sidebar Filters (applied globally)
- **Genre** — multi-select from 19 genres
- **Release Year** — slider from 1920 to 2024
- **Minimum Rating** — slider from 0 to 10

Every tab reflects the currently active filters. Changing them reshapes the network in real time.

---

### Tab 1 — Overview
A bird's-eye view of the filtered network.

- Displays the top-N most connected actors as an interactive node-link graph
- Node **size** = number of unique collaborators (degree)
- Node **color** = actor's dominant genre (see legend below the graph)
- Edges connect actors who have collaborated directly
- Top-10 actors are labeled with their rank (#1, #2 …)
- Drag, zoom, and hover for details

---

### Tab 2 — Actor Explorer
Explore a single actor's collaboration world.

- **Autocomplete search box** — suggestions appear as you type (min 2 characters)
- Interactive ego-network graph centered on the searched actor
- Toggle: show or hide edges between collaborators
- Collaborator table with shared film count and movie titles
- Bar chart of top 20 collaborators by shared film count

---

### Tab 3 — Network Rankings
Discover who dominates the filtered network.

- Rank actors by **degree** (number of unique collaborators) or **betweenness centrality** (bridge/broker score)
- Interactive graph showing how the top-ranked actors connect to each other
- Bar chart for at-a-glance comparison

---

### Tab 4 — Shortest Path
Find the collaboration chain between any two actors.

- Autocomplete search boxes for both actors
- Shortest path computed within the current filtered subgraph
- Path displayed step-by-step with the connecting film for each hop
- Interactive path graph with hoverable edges showing the film title

> **Try this:** Find the path between Tom Hanks and Scarlett Johansson on the full network, then set Genre = Horror and watch the path disappear or lengthen.

---

### Tab 5 — Compare Networks
The project's signature feature.

- Configure two independent filter sets (Genre A / Genre B, different year ranges, different rating thresholds)
- Click **Compare** to run the analysis
- Side-by-side structural metrics: edge count, average degree, density, connected components
- Top-5 actors by degree for each network
- Interactive graphs for both networks
- Automatic overlap detection: are the same actors dominant in both networks?

> **Example:** Compare Action (1980–2000) vs. Drama (1980–2000). The central actors are completely different, and the Drama network is roughly twice as dense.

---

## Architecture

### Core design principle: filter-first

All four interaction functions in `interactions.py` accept a `graph` parameter rather than operating on a global graph. The caller always passes a filtered subgraph generated by `CollaborationGraph.get_subgraph()`. This means:

```python
# Same query, different network:
search_collaborators(action_subgraph, tom_hanks_id, actors)   # Action films only
search_collaborators(drama_subgraph,  tom_hanks_id, actors)   # Drama films only
```

### Class overview

**`Movie`** — title, genres (list), year, rating, vote_count. Core method: `matches_filter(genres, year_range, min_rating)`.

**`Actor`** — person_id, name, movies (list of Movie). Core method: `filtered_movies(...)`.

**`CollaborationGraph`** — wraps a `networkx.Graph`. Core method: `get_subgraph(genres, year_range, min_rating)` which rebuilds edge weights from only the movies that pass the filter.

### Graph construction

For each movie, every pair of top-10 cast members gets a weighted edge. If two actors share multiple films, the edge weight increments for each shared film. Edge metadata stores the full list of shared `Movie` objects, enabling `get_subgraph()` to recompute weights per filter without re-reading the CSV files.

---

## Running Tests

```bash
pytest test_project.py -v
```

**40 tests across 6 classes:**

| Test class | What it verifies |
|------------|-----------------|
| `TestMovieFilter` | `matches_filter()` correctly enforces genre, year, and rating conditions |
| `TestGraphBuild` | Node/edge counts, edge weights, actor filmography, name lookup |
| `TestGetSubgraph` | Filtered subgraphs exclude the right edges and recompute weights correctly |
| `TestSearchCollaborators` | Returns correct neighbors, sorted by count, respects subgraph boundaries |
| `TestShortestPath` | Finds valid paths, handles disconnected actors, detects filter-induced disconnection |
| `TestTopActorsByDegree` | Correct ranking order, n limit, isolated nodes excluded |

All tests use a small hand-crafted fixture graph (6 actors, 4 movies, 2 components) with known structure, so results are deterministic and fast (< 1 second total).

---

## Dependencies

| Package | Version | Purpose |
|---------|---------|---------|
| `networkx` | ≥ 3.2 | Graph data structure and algorithms |
| `streamlit` | ≥ 1.32 | Web interface |
| `matplotlib` | ≥ 3.8 | Bar charts |
| `pyvis` | ≥ 0.3.2 | Interactive network visualizations |
| `streamlit-searchbox` | ≥ 0.1.6 | Autocomplete search inputs |
| `pytest` | ≥ 8.0 | Test runner |

---

## Known Limitations

- The overview graph caps at 150 nodes for performance. The full 51,597-node graph is not visualized directly.
- Betweenness centrality (Tab 3) is computed on the largest connected component only and may be slow on the unfiltered full graph. It runs quickly on genre- or rating-filtered subgraphs.
- `name.basics.tsv` (937 MB IMDB file) is present in the dataset folder but not used; it was deemed too large relative to the information gain.

---

## Author

Siwei Zhang · University of Michigan Ross School of Business · SI 507 · April 2026
