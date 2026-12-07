from app.commentary_trigger import evaluate_trigger


def make_event(event_id, delta, seat=1):

    return {
        "event_id": event_id,
        "kind": "life_changed",
        "reverses_id": None,
        "payload": {
            "seat": seat,
            "delta": delta
        }
    }


def make_transcript(
    transcript_id,
    text,
    card_candidates=None
):

    return {
        "id": transcript_id,
        "text": text,
        "card_candidates": card_candidates or []
    }


def make_context(events=None, transcripts=None):

    return {
        "official_state": {
            "recent_events": events or []
        },
        "observations": {
            "recent_transcripts": transcripts or []
        }
    }


TESTS = [
    (
        "Aucune activité",
        make_context(),
        {},
        False
    ),
    (
        "Perte de 1 PV",
        make_context(
            events=[make_event(1, -1)]
        ),
        {},
        False
    ),
    (
        "Perte de 15 PV",
        make_context(
            events=[make_event(1, -15)]
        ),
        {},
        True
    ),
    (
        "Trois pertes de 5 PV",
        make_context(
            events=[
                make_event(1, -5),
                make_event(2, -5),
                make_event(3, -5)
            ]
        ),
        {},
        True
    ),
    (
        "Événement déjà traité",
        make_context(
            events=[make_event(1, -15)]
        ),
        {"last_event_id": 1},
        False
    ),
    (
        "Cooldown actif",
        make_context(
            events=[make_event(2, -20)]
        ),
        {"seconds_since_attempt": 10},
        False
    ),
    (
        "Mention de carte",
        make_context(
            transcripts=[
                make_transcript(
                    1,
                    "Je joue Sol Ring.",
                    [{"card_name": "Sol Ring"}]
                )
            ]
        ),
        {"include_transcripts": True},
        True
    ),
    (
        "Annonce d'une attaque",
        make_context(
            transcripts=[
                make_transcript(
                    1,
                    "Je vais attaquer pour 15."
                )
            ]
        ),
        {"include_transcripts": True},
        True
    ),
    (
        "Conversation normale",
        make_context(
            transcripts=[
                make_transcript(
                    1,
                    "Qu'est-ce qu'on mange ce soir?"
                )
            ]
        ),
        {"include_transcripts": True},
        False
    ),
    (
        "Transcription déjà traitée",
        make_context(
            transcripts=[
                make_transcript(
                    1,
                    "Je vais attaquer pour 15."
                )
            ]
        ),
        {
            "include_transcripts": True,
            "last_transcript_id": 1
        },
        False
    ),
    (
        "Traitement vocal non autorisé",
        make_context(
            transcripts=[
                make_transcript(
                    1,
                    "Je vais attaquer pour 15."
                )
            ]
        ),
        {"include_transcripts": False},
        False
    )
]


passed = 0


for name, context, options, expected in TESTS:

    result = evaluate_trigger(
        context,
        **options
    )

    success = (
        result["should_generate"] == expected
    )

    if success:
        passed += 1

    print("\n" + "=" * 60)
    print("Test :", name)
    print("Résultat :", result)
    print("Attendu :", expected)
    print("Validation :", "PASS" if success else "FAIL")


print("\n" + "=" * 60)
print(f"Tests réussis : {passed}/{len(TESTS)}")