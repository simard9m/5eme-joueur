from datetime import datetime, timezone, timedelta

from .context import build_context


CONTEXT_WINDOW_SECONDS = 90


def is_recent(timestamp, cutoff, now):

    date = datetime.fromisoformat(
        timestamp.replace("Z", "+00:00")
    )

    return cutoff <= date <= now

def filter_event(event):

    payload = event.get("payload") or {}

    allowed_fields = [
        "seat",
        "before",
        "after",
        "delta",
        "player_count",
        "starting_life"
    ]

    filtered_payload = {
        key: payload[key]
        for key in allowed_fields
        if key in payload
    }

    return {
        "event_id": event["id"],
        "kind": event["kind"],
        "created_at": event["created_at"],
        "reverses_id": event.get("reverses_id"),
        "payload": filtered_payload
    }
    
def build_llm_context(store):

    context = build_context(store)

    now = datetime.now(timezone.utc)

    cutoff = now - timedelta(
        seconds=CONTEXT_WINDOW_SECONDS
    )

    official = context["official_state"]

    players = []

    for player in official["players"]:

        players.append({
            "seat": player["seat"],
            "commander": player["commander"],
            "life": player["life"]
        })


    events = []

    for event in official["recent_events"]:

        if is_recent(
            event["created_at"],
            cutoff,
            now
        ):

            events.append(
                filter_event(event)
            )


    transcripts = []

    for transcript in context[
        "observations"
    ]["recent_transcripts"]:

        if not is_recent(
            transcript["ended_at"],
            cutoff,
            now
        ):
            continue

        candidates = []

        for candidate in transcript.get(
            "card_candidates", []
        ):

            # Only explicit card mentions are
            # exported in this first version
            if candidate["match_type"] != "exact":
                continue

            candidates.append(candidate)

        transcripts.append({
            "id": transcript["id"],
            "started_at": transcript["started_at"],
            "ended_at": transcript["ended_at"],
            "text": transcript["text"],
            "card_candidates": candidates
        })

    return {
        "game_id": context["game_id"],
        "generated_at": now.isoformat(),

        "context_window_seconds": (
            CONTEXT_WINDOW_SECONDS
        ),

        "official_state": {
            "player_count": len(players),
            "players": players,
            "recent_events": events
        },

        "observations": {
            "source": "speech_to_text",
            "reliability": "unverified",
            "recent_transcripts": transcripts
        },

        "has_recent_activity": bool(
            events or transcripts
        )
    }