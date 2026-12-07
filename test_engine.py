import time

from copy import deepcopy

from app.commentary_engine import CommentaryEngine


class FakeStore:

    def __init__(self):

        self.context = {
            "game_id": 1,

            "official_state": {
                "recent_events": []
            },

            "observations": {
                "recent_transcripts": []
            }
        }

    def state(self):

        return {
            "game_id": self.context["game_id"]
        }


def fake_context_builder(store):

    return deepcopy(store.context)


def fake_generator(
    store,
    include_transcripts=False,
    context=None
):

    return {
        "comment": "AYOYE ! Quelle perte de points de vie !",
        "silent": False,
        "reason": None,
        "total_tokens": 1000
    }


def wait_until(condition, timeout=3):

    deadline = time.monotonic() + timeout

    while time.monotonic() < deadline:

        if condition():
            return True

        time.sleep(0.05)

    return condition()


store = FakeStore()

engine = CommentaryEngine(
    store,
    poll_interval=0.1,
    context_builder=fake_context_builder,
    generator=fake_generator
)


try:

    # Test 1: Reject unauthorized startup
    try:

        engine.start(
            external_processing_confirmed=False
        )

        raise AssertionError(
            "Le démarrage aurait dû être refusé."
        )

    except PermissionError:

        print("Test 1 : PASS")


    # Test 2: Start without activity
    engine.start(
        external_processing_confirmed=True,
        include_transcripts=False
    )

    time.sleep(0.3)

    assert engine.status()["attempt_count"] == 0

    print("Test 2 : PASS")


    # Test 3: Insignificant life change
    store.context["official_state"][
        "recent_events"
    ] = [
        {
            "event_id": 1,
            "kind": "life_changed",
            "reverses_id": None,
            "payload": {
                "seat": 1,
                "delta": -1
            }
        }
    ]

    time.sleep(0.3)

    assert engine.status()["attempt_count"] == 0

    print("Test 3 : PASS")


    # Test 4: Significant life change
    store.context["official_state"][
        "recent_events"
    ].append({
        "event_id": 2,
        "kind": "life_changed",
        "reverses_id": None,
        "payload": {
            "seat": 1,
            "delta": -15
        }
    })

    assert wait_until(
        lambda: engine.status()["comment_count"] == 1
    )

    print("Test 4 : PASS")


    # Test 5: Prevent immediate duplicate generation
    time.sleep(0.5)

    assert engine.status()["attempt_count"] == 1

    print("Test 5 : PASS")


    # Test 6: Track token consumption
    assert engine.status()["total_tokens"] == 1000

    print("Test 6 : PASS")


    # Test 7: Automatically stop on game change
    store.context["game_id"] = 2

    assert wait_until(
        lambda: engine.status()["state"] == "idle"
    )

    assert engine.status()["last_reason"] == "game_changed"

    print("Test 7 : PASS")


    print("\n--- STATUT FINAL ---")
    print(engine.status())

    print("\nTests réussis : 7/7")

finally:

    engine.stop(wait=True)