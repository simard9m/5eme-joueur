import threading
import time

from copy import deepcopy

from .llm_context import build_llm_context
from .commentary_trigger import evaluate_trigger
from .commentary import generate_commentary


POLL_INTERVAL = 2.0


class CommentaryEngine:

    def __init__(
        self,
        store,
        poll_interval=POLL_INTERVAL,
        context_builder=build_llm_context,
        generator=generate_commentary,
        synthesizer=None,
        player=None
    ):

        self.store = store
        self.poll_interval = poll_interval

        self.context_builder = context_builder
        self.generator = generator
        if (synthesizer is None) != (player is None):
            raise ValueError("Le synthétiseur et le lecteur doivent être fournis ensemble.")
        self.synthesizer = synthesizer
        self.player = player

        self.lock = threading.Lock()
        self.stop_event = threading.Event()

        self.thread = None

        self.state = "idle"
        self.game_id = None
        self.include_transcripts = False

        self.attempt_count = 0
        self.comment_count = 0
        self.total_tokens = 0

        self.last_comment = None
        self.last_result = None
        self.last_reason = None
        self.last_error = None
        self.tts_state = "idle" if self.synthesizer else "disabled"
        self.spoken_count = 0
        self.last_tts_error = None
        self.last_tts_latency = None


    def status(self):

        with self.lock:

            return deepcopy({
                "state": self.state,
                "game_id": self.game_id,
                "include_transcripts": self.include_transcripts,
                "attempt_count": self.attempt_count,
                "comment_count": self.comment_count,
                "total_tokens": self.total_tokens,
                "last_comment": self.last_comment,
                "last_result": self.last_result,
                "last_reason": self.last_reason,
                "last_error": self.last_error,
                "tts_state": self.tts_state,
                "spoken_count": self.spoken_count,
                "last_tts_error": self.last_tts_error,
                "last_tts_latency": self.last_tts_latency
            })


    def start(
        self,
        external_processing_confirmed=False,
        include_transcripts=False
    ):

        if not external_processing_confirmed:

            raise PermissionError(
                "Le traitement externe doit être autorisé."
            )

        with self.lock:

            if (
                self.thread is not None
                and self.thread.is_alive()
            ):

                raise RuntimeError(
                    "Le moteur est déjà actif."
                )

            # Retrieve the initial game snapshot
            initial_context = self.context_builder(
                self.store
            )

            self.game_id = initial_context["game_id"]

            if self.game_id is None:
                raise ValueError("Aucune partie active.")

            self.include_transcripts = include_transcripts

            # Ignore activity preceding engine startup
            last_event_id = max(
                (
                    event["event_id"]
                    for event in initial_context[
                        "official_state"
                    ]["recent_events"]
                ),
                default=0
            )

            last_transcript_id = max(
                (
                    transcript["id"]
                    for transcript in initial_context[
                        "observations"
                    ]["recent_transcripts"]
                ),
                default=0
            )

            self.attempt_count = 0
            self.comment_count = 0
            self.total_tokens = 0

            self.last_comment = None
            self.last_result = None
            self.last_reason = None
            self.last_error = None
            self.tts_state = "idle" if self.synthesizer else "disabled"
            self.spoken_count = 0
            self.last_tts_error = None
            self.last_tts_latency = None

            self.stop_event.clear()

            self.state = "running"

            self.thread = threading.Thread(
                target=self._run,
                args=(
                    self.game_id,
                    include_transcripts,
                    last_event_id,
                    last_transcript_id
                ),
                name="commentary-engine"
            )

            self.thread.start()

        return self.status()


    def stop(self, wait=False):

        with self.lock:

            thread = self.thread

            if thread is not None and thread.is_alive():

                if self.state != "error":
                    self.state = "stopping"

                self.stop_event.set()

        if wait and thread is not None:

            thread.join()

        return self.status()


    def _speak(self, text, game_id):
        if self.synthesizer is None:
            return

        def should_play():
            return (not self.stop_event.is_set()
                    and self.store.state()["game_id"] == game_id)

        if not should_play():
            return

        with self.lock:
            self.tts_state = "generating"
            self.last_tts_error = None
            self.last_tts_latency = None

        try:
            start = time.perf_counter()
            audio = self.synthesizer(text)
            elapsed = time.perf_counter() - start

            with self.lock:
                self.last_tts_latency = round(elapsed, 3)

            # A stop or a new game during synthesis invalidates the audio.
            if not should_play():
                return

            with self.lock:
                self.tts_state = "playing"

            if self.player(audio, should_play=should_play):
                with self.lock:
                    self.spoken_count += 1

        except Exception as error:
            # A TTS failure must not stop text commentary or the life tracker.
            with self.lock:
                self.last_tts_error = type(error).__name__
            print("[TTS] Commentaire audio indisponible :", type(error).__name__)

        finally:
            with self.lock:
                self.tts_state = "error" if self.last_tts_error else "idle"

    def _run(
        self,
        game_id,
        include_transcripts,
        last_event_id,
        last_transcript_id
    ):

        last_attempt_at = None

        print("\nMoteur de commentaires démarré.")
        print("Partie :", game_id)

        try:

            while not self.stop_event.is_set():

                context = self.context_builder(
                    self.store
                )

                # Stop when the active game changes
                if context["game_id"] != game_id:

                    with self.lock:

                        self.last_reason = "game_changed"

                    break

                now = time.monotonic()

                seconds_since_attempt = (
                    None
                    if last_attempt_at is None
                    else now - last_attempt_at
                )

                # Evaluate whether an API call is justified
                decision = evaluate_trigger(
                    context,
                    last_event_id=last_event_id,
                    last_transcript_id=last_transcript_id,
                    seconds_since_attempt=seconds_since_attempt,
                    include_transcripts=include_transcripts
                )

                with self.lock:

                    self.last_reason = decision["reason"]

                if not decision["should_generate"]:

                    self.stop_event.wait(
                        self.poll_interval
                    )

                    continue

                # Keep only previously unprocessed events
                new_events = [
                    event
                    for event in context[
                        "official_state"
                    ]["recent_events"]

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

                generation_context = deepcopy(context)

                generation_context["official_state"][
                    "recent_events"
                ] = new_events

                generation_context["observations"][
                    "recent_transcripts"
                ] = new_transcripts

                # Advance cursors before making the API call
                last_event_id = max(
                    (
                        event["event_id"]
                        for event in new_events
                    ),
                    default=last_event_id
                )

                last_transcript_id = max(
                    (
                        transcript["id"]
                        for transcript in new_transcripts
                    ),
                    default=last_transcript_id
                )

                if self.stop_event.is_set():
                    break

                last_attempt_at = time.monotonic()

                with self.lock:

                    self.attempt_count += 1

                print("\n--- COMMENTARY TRIGGER ---")
                print("Raison :", decision["reason"])

                # Generate the commentary using LangChain
                result = self.generator(
                    self.store,
                    include_transcripts=include_transcripts,
                    context=generation_context
                )

                with self.lock:

                    self.total_tokens += result.get(
                        "total_tokens",
                        0
                    )

                # Discard results if the engine stopped
                # or the active game changed during generation
                if self.stop_event.is_set():
                    break

                if self.store.state()["game_id"] != game_id:

                    with self.lock:

                        self.last_reason = "game_changed"

                    break

                with self.lock:

                    self.last_result = result

                    if not result["silent"]:

                        self.comment_count += 1

                        self.last_comment = result[
                            "comment"
                        ]

                if not result["silent"]:

                    print("\n--- CINQUIÈME JOUEUR ---")
                    print(result["comment"])
                    self._speak(result["comment"], game_id)

                else:

                    print(
                        "Silence :",
                        result.get("reason")
                    )

                self.stop_event.wait(
                    self.poll_interval
                )

        except Exception as error:

            with self.lock:

                self.state = "error"

                # Avoid exposing provider request details
                self.last_error = type(error).__name__

            print(
                "Erreur du moteur :",
                type(error).__name__
            )

        finally:

            self.stop_event.set()

            with self.lock:

                if self.state != "error":
                    self.state = "idle"

            print("\nMoteur de commentaires arrêté.")