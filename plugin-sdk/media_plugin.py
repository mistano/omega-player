# =============================================================================
#  media_plugin.py - Omega Player extension template
#
#  This file is the entry point of your extension. Put it at the ROOT of your
#  ZIP, next to manifest.json. README.html (exported with it) is the full guide.
#
#  As shipped, it is a working, offline DEMO SOURCE: three fictional tracks,
#  searchable, with a settings page. Import it as is to see every part of the
#  contract in action, then replace the catalogue with your own service.
#
#  Search source - all four or none (the app refuses to load a partial source):
#    search(query, max_results=20, offset=0)
#    stream_info(url)
#    fetch_audio(url, out_dir)
#    playlist_meta(url, max_items=200)
#  Optional:
#    search_async(query, max_results, offset, emit)   streamed search, see below
#    related(source_id, max_results=10)
#    fetch_playlist(url, out_dir, max_items=200)
#    recognize(pcm, sample_rate)         (see the end of this file)
#    pages()                             (settings and free pages)
#    lyrics_search(title, artist, duration_s, query=None, max_results=10)
#    lyrics_get(id)                      synced lyrics, both or neither
#
#  Capabilities are DETECTED: the app checks callable(getattr(module, name)).
#  Define a function and the capability exists; remove it and it is gone.
#
#  Return a JSON string or a dict / list (the bridge serialises it). On failure
#  return {"error": "readable message"}. An exception does not crash the app:
#  the bridge catches it and shows "extension_error" with its type and message.
#
#  Injected by the app BEFORE this file runs (do not define them yourself):
#    extension_id            your id, from manifest.json
#    data_dir()              creates and returns <your folder>/data: the only
#                            place to write. Kept on re-import, erased on delete.
#    reglage(cle, defaut)    reads one value saved by your settings page
# =============================================================================

import json
import os

# ── Demo catalogue (replace with your service) ───────────────────────────────

_PLAYLIST_ID = "demo-playlist"
_BASE_URL = "https://example.com/demo/"


def _track(source_id, title, artist, duration_s, url, thumbnail=""):
    """One track, in the shape every list of the contract uses."""
    duration_s = int(duration_s or 0)
    minutes, seconds = divmod(duration_s, 60)
    return {
        "sourceId": source_id,            # stable: dedup key, cache key, download id
        "title": title,
        "artist": artist,
        "durationMs": duration_s * 1000,
        "duration": "%d:%02d" % (minutes, seconds) if duration_s else "",
        "thumbnailUrl": thumbnail,        # "" when you have none
        "url": url,
        "description": "",
    }


_CATALOGUE = [
    _track("demo-1", "Morning Lines", "The Placeholder Trio", 184, _BASE_URL + "demo-1"),
    _track("demo-2", "Static Garden", "Example Ensemble", 221, _BASE_URL + "demo-2"),
    _track("demo-3", "Quiet Index", "The Placeholder Trio", 197, _BASE_URL + "demo-3"),
]


def _find(url_or_id):
    """The app passes either a sourceId (download of a search result) or a URL."""
    for track in _CATALOGUE:
        if url_or_id in (track["sourceId"], track["url"]):
            return track
    return None


# ── Small cache in data_dir() ────────────────────────────────────────────────

def _cache_path():
    return os.path.join(data_dir(), "recent_searches.json")


def _read_recent():
    try:
        with open(_cache_path(), "r", encoding="utf-8") as f:
            recent = json.load(f)
    except (OSError, ValueError):
        return []
    return recent if isinstance(recent, list) else []


def _remember(query):
    recent = [q for q in _read_recent() if q != query]
    recent.insert(0, query)
    with open(_cache_path(), "w", encoding="utf-8") as f:
        json.dump(recent[:10], f)


# ── Search source ────────────────────────────────────────────────────────────

def _matches(query):
    """Every catalogue track matching the query and the saved settings."""
    q = (query or "").strip().lower()
    match_artist = reglage("match_artist", True)
    only_artist = (reglage("only_artist", "") or "").strip().lower()

    found = []
    for track in _CATALOGUE:
        if only_artist and track["artist"].lower() != only_artist:
            continue
        text = track["title"].lower()
        if match_artist:
            text += " " + track["artist"].lower()
        if q in text:
            found.append(dict(track))   # a copy: the bridge adds legacy keys

    if q:
        _remember(query.strip())
    return found


def search(query, max_results=20, offset=0):
    """The simple contract: one page, returned at once.

    {"results": [track], "nextOffset": int, "hasMore": bool}

    nextOffset and hasMore are optional. Without them the app asks for
    offset + len(results) next, and offers "Load more" only after a full page.
    Send them as soon as your pages can come back shorter than max_results
    (deduplication, filtering): nextOffset is the raw index to ask for next,
    hasMore says whether there is anything left.
    """
    found = _matches(query)
    page = found[offset:offset + max_results]
    end = offset + len(page)
    return {"results": page, "nextOffset": end, "hasMore": end < len(found)}


def search_async(query, max_results, offset, emit):
    """Optional streamed search. When it exists, the search screen uses it.

    Call emit({"results": [track, ...]}) (a dict or a JSON string) every time
    you have new results: one track or several. They appear at once, in the
    order you emit them. emit() returns False when the app has given up on this
    search (new query, screen closed): stop as soon as possible and return.
    emit() never raises; a malformed or empty batch is ignored.

    Return what search() would, minus the results:
        {"nextOffset": int, "hasMore": bool}      both optional
        {"error": "readable message"}             failure (batches already
                                                  emitted stay on screen)

    It runs on a thread of its own: blocking network calls are fine here. emit()
    may be called from any thread. search() stays required: Android Auto, the
    watch and the automatic queue use it.
    """
    found = _matches(query)
    page = found[offset:offset + max_results]
    for track in page:
        # A real source would emit each result as soon as it is resolved.
        if not emit({"results": [track]}):
            return {}                    # abandoned: nobody is listening any more
    end = offset + len(page)
    return {"nextOffset": end, "hasMore": end < len(found)}


def stream_info(url):
    """A single track, or a collection: {"_type": "playlist", ...}."""
    if url in (_PLAYLIST_ID, _BASE_URL + _PLAYLIST_ID):
        meta = playlist_meta(url)
        meta["_type"] = "playlist"
        return meta
    track = _find(url)
    if track is None:
        return {"error": "Unknown demo track: %s" % url}
    return dict(track)


def playlist_meta(url, max_items=200):
    """Collection metadata, without downloading anything."""
    if url not in (_PLAYLIST_ID, _BASE_URL + _PLAYLIST_ID):
        return {"error": "Unknown demo playlist: %s" % url}
    tracks = [dict(t) for t in _CATALOGUE[:max_items]]
    return {
        "id": _PLAYLIST_ID,
        "title": "Demo playlist",
        "artist": "Omega Player SDK",
        "trackCount": len(tracks),
        "results": tracks,
    }


def fetch_audio(url, out_dir):
    """Download one track into out_dir.

    A real source writes the file, then returns:
        {"filePath": "<absolute path, complete on return>", "sourceId": ...,
         "title": ..., "artist": ..., "durationMs": ..., "description": ...,
         "format": "m4a"}
    The demo catalogue has no audio, so this is the clear error the app shows.
    """
    if _find(url) is None:
        return {"error": "Unknown demo track: %s" % url}
    return {"error": "The demo source has no audio. Replace the catalogue with your own service."}


# ── Settings page ────────────────────────────────────────────────────────────
# Keys of the page contract are French on purpose (titre, elements, cle,
# libelle, defaut...): see the glossary in README.html.

def pages():
    recent = _read_recent()
    return [{
        "id": "settings",
        "titre": {"en": "Demo source", "fr": "Source de démonstration"},
        "elements": [
            {"type": "message",
             "texte": {"en": "Last searches: %s" % (", ".join(recent) or "none"),
                       "fr": "Dernières recherches : %s" % (", ".join(recent) or "aucune")}},
            {"type": "texte", "cle": "only_artist",
             "libelle": {"en": "Only this artist", "fr": "Seulement cet artiste"},
             "aide": {"en": "Leave empty to search everything.",
                      "fr": "Vide : tout le catalogue."}},
            {"type": "interrupteur", "cle": "match_artist", "defaut": True,
             "libelle": {"en": "Also match artist names",
                         "fr": "Chercher aussi dans les artistes"}},
            {"type": "bouton", "action": "clear_recent",
             "libelle": {"en": "Clear recent searches",
                         "fr": "Effacer les dernières recherches"}},
        ],
    }]


def clear_recent(reglages):
    """Button action: receives the saved settings, returns a message."""
    try:
        os.remove(_cache_path())
    except FileNotFoundError:
        pass
    return {"message": {"en": "Recent searches cleared.",
                        "fr": "Dernières recherches effacées."},
            "rafraichir": True}


# =============================================================================
#  OPTIONAL: lyrics_search() + lyrics_get() - synced lyrics
# =============================================================================
#  Define BOTH and the player's "Search for lyrics" button can use this
#  extension (any enabled extension, not only the search source).
#
#  lyrics_search(title, artist, duration_s, query=None, max_results=10)
#    title, artist   what the app knows about the track
#    duration_s      track length in seconds (float), or None if unknown
#    query           free text typed by the user, or None for the first search
#    returns {"results": [{
#        "id":         your key, passed back to lyrics_get()      (required)
#        "source":     where it comes from, shown to the user
#        "kind":       "word" | "line" | "plain"   (timed per word, per line, untimed)
#        "duration_s": length of the recording these lyrics were timed on
#        "title", "artist":  as your service knows them
#        "preview":    up to 3 lines of text
#        "score":      0..1, your own opinion   "reasons": short strings
#    }]}
#  The app judges relevance ITSELF (duration gap, title, artist) and shows your
#  score and reasons apart, as your opinion. Give "duration_s" whenever you can:
#  a lyric timed on another edit of the song drifts out of sync.
#
#  lyrics_get(id)
#    returns {"source": "...", "lines": [{"t": ms, "end": ms, "text": "...",
#             "words": [{"t": ms, "end": ms, "text": "..."}]}]}
#    "end" and "words" are optional; or {"source": "...", "plain": "text"}.
#    Times are milliseconds from the start of the track.
#
#  Both run off the main thread with a time limit. Return {"error": "..."}
#  rather than raising. The demo below is offline and its lyrics are invented.

_LYRICS = {
    "demo-lyrics-1": {
        "title": "Morning Lines", "artist": "The Placeholder Trio", "duration_s": 184.0,
        "lines": [
            (12000, ["Kettle ", "hums ", "a ", "borrowed ", "tune"]),
            (16000, ["Window ", "paints ", "the ", "room ", "in ", "blue"]),
            (21000, ["Every ", "line ", "a ", "placeholder"]),
        ],
    },
}


def lyrics_search(title, artist, duration_s=None, query=None, max_results=10):
    wanted = (query or "%s %s" % (title, artist)).lower()
    results = []
    for lyrics_id, item in _LYRICS.items():
        if item["title"].lower() not in wanted and item["artist"].lower() not in wanted:
            continue
        results.append({
            "id": lyrics_id,
            "source": "Demo lyrics",
            "kind": "word",
            "duration_s": item["duration_s"],
            "title": item["title"],
            "artist": item["artist"],
            "preview": ["".join(words).strip() for _, words in item["lines"][:3]],
            "reasons": ["offline demo"],
        })
    return {"results": results[:max_results]}


def lyrics_get(lyrics_id):
    item = _LYRICS.get(lyrics_id)
    if item is None:
        return {"error": "Unknown lyrics id."}
    lines = []
    for start, words in item["lines"]:
        t, timed = start, []
        for word in words:                 # 400 ms per word, for the demo
            timed.append({"t": t, "end": t + 400, "text": word.strip()})
            t += 400
        lines.append({"t": start, "end": t, "text": "".join(words).strip(),
                      "words": timed})
    return {"source": "Demo lyrics", "lines": lines}


# =============================================================================
#  OPTIONAL: recognize(pcm, sample_rate) - identify what is playing in the room
# =============================================================================
#  Define it and the app's microphone buttons can use this extension.
#
#    pcm          raw PCM, mono, signed 16-bit little-endian, no header
#                 (numpy: np.frombuffer(pcm, dtype="<i2"))
#    sample_rate  samples per second (16000 today): read it, do not assume it
#
#  Return only the result:
#    {"title": "...", "artist": "...", "artworkUrl": "https://..."}  (artworkUrl optional)
#    {"match": None}                                                 nothing recognised
#    {"error": "..."}                                                failure
#
#  This is microphone audio from someone's room. It may hold a conversation, a
#  television or silence. Do not store it, do not forward it as is, and send
#  over the network only what recognition requires.
#
# def recognize(pcm, sample_rate):
#     import numpy as np
#     samples = np.frombuffer(pcm, dtype="<i2")
#     ...
#     return {"match": None}
