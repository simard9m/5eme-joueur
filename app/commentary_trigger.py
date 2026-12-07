import re
from collections import defaultdict


MIN_LIFE_CHANGE = 10
MIN_COMMENT_INTERVAL = 45

GAME_KEYWORDS = re.compile(
    r"\b("
    r"attaque|attaquer|damage|dégâts|"
    r"commander|commandant|mana|"
    r"cast|lancer|sacrifice|"
    r"counterspell|trigger|"
    r"exile|détruire|destroy"
    r")\b",
    re.IGNORECASE
)


def evaluate_trigger(
    context,
    last_event_id=0,
    last_transcript_id=0,
    seconds_since_attempt=None,
    include_transcripts=False
):

    
    new_events = [
        event
        for event in context["official_state"]["recent_events"]
        if event["event_id"] > last_event_id
    ]

    
    new_transcripts = []

    if include_transcripts:

        new_transcripts = [
            transcript
            for transcript in context[
                "observations"
            ]["recent_transcripts"]
            if transcript["id"] > last_transcript_id
        ]

    
    if not new_events and not new_transcripts:
        return {
            "should_generate": False,
            "reason": "no_new_activity"
        }

    
    if (
        seconds_since_attempt is not None
        and seconds_since_attempt < MIN_COMMENT_INTERVAL
    ):
        return {
            "should_generate": False,
            "reason": "cooldown"
        }

    
    reversed_ids = {
        event["reverses_id"]
        for event in new_events
        if event.get("reverses_id") is not None
    }

    #aggr les life change
    life_changes = defaultdict(int)

    for event in new_events:

        if event["event_id"] in reversed_ids:
            continue

        if event.get("reverses_id") is not None:
            continue

        if event["kind"] == "life_changed":

            payload = event["payload"]

            life_changes[payload["seat"]] += (
                payload["delta"]
            )

    #detect changement de vie 
    for seat, delta in life_changes.items():

        if abs(delta) >= MIN_LIFE_CHANGE:

            return {
                "should_generate": True,
                "reason": "significant_life_change",
                "seat": seat,
                "delta": delta
            }

    
    for transcript in new_transcripts:

        if transcript.get("card_candidates"):

            return {
                "should_generate": True,
                "reason": "card_mention",
                "transcript_id": transcript["id"]
            }

        if GAME_KEYWORDS.search(transcript["text"]):

            return {
                "should_generate": True,
                "reason": "game_related_speech",
                "transcript_id": transcript["id"]
            }

    return {
        "should_generate": False,
        "reason": "low_importance"
    }