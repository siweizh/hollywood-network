"""
data_loader.py
--------------
Loads and cleans the TMDB CSV datasets for use in graph construction.

Cleaning decisions:
- movies: drop rows with missing title, invalid year, or zero rating/vote_count
- cast: keep only cast_order <= 9 (top 10 billed actors per film) to keep
  the graph tractable; entries whose movie_id has no matching movie are dropped.
"""

import csv
import os


# ---------------------------------------------------------------------------
# Paths (relative to this file's directory)
# ---------------------------------------------------------------------------

_HERE = os.path.dirname(os.path.abspath(__file__))

# Data files live in hollywood_network/data/ (works both locally and on Streamlit Cloud)
_DATA_DIR = os.path.join(_HERE, 'data')

MOVIES_PATH = os.path.join(_DATA_DIR, 'movies.csv')
CAST_PATH   = os.path.join(_DATA_DIR, 'cast.csv')


# ---------------------------------------------------------------------------
# Loaders
# ---------------------------------------------------------------------------

def load_movies(path=MOVIES_PATH):
    """Load and clean movies.csv.

    Returns
    -------
    list[dict]
        Each dict has keys:
            movie_id (int), title (str), genres (list[str]),
            year (int), rating (float), vote_count (int)

    Cleaning rules applied:
        - Skip rows where title is empty.
        - Skip rows where release_date cannot be parsed to a valid year.
        - Skip rows where vote_average == 0 or vote_count == 0
          (no rating data, unreliable for filtering).
        - year must be between 1900 and 2026.
    """
    movies = []
    skipped = 0

    with open(path, encoding='utf-8') as f:
        reader = csv.DictReader(f)
        for row in reader:
            # --- title ---
            title = (row.get('title') or '').strip()
            if not title:
                skipped += 1
                continue

            # --- year ---
            date_str = (row.get('release_date') or '').strip()
            try:
                year = int(date_str[:4])
                if not (1900 <= year <= 2026):
                    raise ValueError
            except (ValueError, IndexError):
                skipped += 1
                continue

            # --- rating ---
            try:
                rating = float(row.get('vote_average') or 0)
                vote_count = int(row.get('vote_count') or 0)
                if rating == 0 or vote_count == 0:
                    skipped += 1
                    continue
            except ValueError:
                skipped += 1
                continue

            # --- genres ---
            genres_raw = (row.get('genres') or '').strip()
            genres = [g.strip() for g in genres_raw.split(',') if g.strip()] if genres_raw else []

            # --- movie_id ---
            try:
                movie_id = int(row['id'])
            except (KeyError, ValueError):
                skipped += 1
                continue

            movies.append({
                'movie_id':   movie_id,
                'title':      title,
                'genres':     genres,
                'year':       year,
                'rating':     rating,
                'vote_count': vote_count,
            })

    print(f"[data_loader] movies loaded: {len(movies):,}  |  skipped: {skipped:,}")
    return movies


def load_cast(path=CAST_PATH, max_order=9):
    """Load and clean cast.csv.

    Parameters
    ----------
    max_order : int
        Maximum cast_order to include (0-indexed; default 9 keeps top 10 billed).

    Returns
    -------
    list[dict]
        Each dict has keys:
            movie_id (int), person_id (int), name (str), cast_order (int)
    """
    cast = []
    skipped = 0

    with open(path, encoding='utf-8') as f:
        reader = csv.DictReader(f)
        for row in reader:
            try:
                cast_order = int(row.get('cast_order') or 99)
            except ValueError:
                skipped += 1
                continue

            if cast_order > max_order:
                continue   # silently skip lower-billed actors

            try:
                movie_id  = int(row['movie_id'])
                person_id = int(row['person_id'])
            except (KeyError, ValueError):
                skipped += 1
                continue

            name = (row.get('name') or '').strip()
            if not name:
                skipped += 1
                continue

            cast.append({
                'movie_id':   movie_id,
                'person_id':  person_id,
                'name':       name,
                'cast_order': cast_order,
            })

    print(f"[data_loader] cast rows loaded: {len(cast):,}  |  skipped: {skipped:,}")
    return cast


# ---------------------------------------------------------------------------
# Summary helper
# ---------------------------------------------------------------------------

def dataset_summary(movies, cast):
    """Print a quick sanity-check summary of the loaded data."""
    movie_ids = {m['movie_id'] for m in movies}
    cast_in_scope = [c for c in cast if c['movie_id'] in movie_ids]
    actor_ids = {c['person_id'] for c in cast_in_scope}

    all_genres = set()
    years = [m['year'] for m in movies]
    for m in movies:
        all_genres.update(m['genres'])

    print("\n=== Dataset Summary ===")
    print(f"  Movies (valid):        {len(movies):>7,}")
    print(f"  Cast rows (top-10):    {len(cast):>7,}")
    print(f"  Cast rows (matched):   {len(cast_in_scope):>7,}")
    print(f"  Unique actors:         {len(actor_ids):>7,}")
    print(f"  Year range:            {min(years)} – {max(years)}")
    print(f"  Genres ({len(all_genres)}):  {', '.join(sorted(all_genres))}")
    print("======================\n")


# ---------------------------------------------------------------------------
# Quick test when run directly
# ---------------------------------------------------------------------------

if __name__ == '__main__':
    movies = load_movies()
    cast   = load_cast()
    dataset_summary(movies, cast)
