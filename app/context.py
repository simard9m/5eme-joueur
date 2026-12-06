from datetime import datetime, timezone

from .card_resolver import (
    build_card_catalog,
    enrich_matches
)


MAX_RECENT_EVENTS = 10
MAX_RECENT_TRANSCRIPTS = 10
MAX_MATCHES_PER_TRANSCRIPT = 5


def build_context(store):

    
    state, analyses = store.get_commentary_data()

    game_id = state["game_id"]

    if game_id is None:

        raise ValueError(
            "Aucune partie active."
        )

    
    catalog = build_card_catalog(analyses)

    
    transcripts = store.get_recent_transcripts(
        game_id,
        limit=MAX_RECENT_TRANSCRIPTS
    )

   
    players = []

    for player in state["players"]:

        players.append({
            "seat": player["seat"],
            "name": player["name"],
            "commander": player["commander"],
            "life": player["life"]
        })

    
    recent_events = state.get("events", [])[
        :MAX_RECENT_EVENTS
    ]

    recent_events = list(
        reversed(recent_events)
    )

    
    recent_transcripts = []

    for transcript in transcripts:

        text = transcript["text"]

        card_matches = enrich_matches(
            text,
            catalog,
            max_matches=MAX_MATCHES_PER_TRANSCRIPT
        )

        recent_transcripts.append({
            "id": transcript["id"],
            "started_at": transcript["started_at"],
            "ended_at": transcript["ended_at"],

            "text": text,

            "card_candidates": card_matches
        })

    
    return {
        "game_id": game_id,

        "generated_at": datetime.now(
            timezone.utc
        ).isoformat(),

        "official_state": {
            "player_count": len(players),
            "players": players,
            "recent_events": recent_events
        },

        "observations": {
            "source": "speech_to_text",
            "reliability": "unverified",
            "recent_transcripts": recent_transcripts
        }
    }