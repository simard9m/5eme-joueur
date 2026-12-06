import threading
import queue
import time
import numpy as np
import requests
import sounddevice as sd

from app.audio_capture import capture_audio

from app.speech_to_text import (
    SpeechToText,
    prepare_audio
)


# Configuration
MICROPHONE = 3
TEST_DURATION = None

API_URL = "http://127.0.0.1:8000/api/admin/stt"

audio_queue = queue.Queue(maxsize=3)
stop_event = threading.Event()

errors = []


# Retrieve the current game context
response = requests.get(
    f"{API_URL}/context",
    timeout=10
)

response.raise_for_status()

context = response.json()
prompt = context["prompt"]

print("Partie :", context["game_id"])
print("Contexte :", prompt)


# Load Whisper
stt = SpeechToText(
    input_device=MICROPHONE
)


# Retrieve microphone information
device_info = sd.query_devices(
    MICROPHONE,
    kind="input"
)

sample_rate = int(
    device_info["default_samplerate"]
)

print("Microphone :", device_info["name"])
print("Fréquence native :", sample_rate)


# Transcription consumer
def transcription_worker():

    while True:

        item = audio_queue.get()

        if item is None:
            break

        (
            chunk_id,
            raw_audio,
            queued_at,
            started_at,
            ended_at
        ) = item

        try:

            waiting_time = (
                time.perf_counter() - queued_at
            )

            # Prepare audio for Whisper
            audio = prepare_audio(
                raw_audio,
                sample_rate
            )

            print(
                f"Amplitude après conversion : "
                f"{np.max(np.abs(audio)):.6f}"
            )

            # Transcribe audio
            result = stt.transcribe(
                audio,
                initial_prompt=prompt
            )

            text = result["text"].strip()

            rtf = (
                result["processing_time"]
                / result["audio_duration"]
            )

            print(f"\n[WHISPER - Segment {chunk_id}]")
            print("Texte :", text or "[Silence]")
            print(f"Inférence : {result['processing_time']:.3f} s")
            print(f"Attente : {waiting_time:.3f} s")
            print(f"RTF : {rtf:.3f}")

            # Save non-empty transcriptions
            if text:

                save_start = time.perf_counter()

                response = requests.post(
                    f"{API_URL}/transcripts",
                    json={
                        "game_id": context["game_id"],
                        "started_at": started_at,
                        "ended_at": ended_at,
                        "text": text,
                        "processing_time": result["processing_time"]
                    },
                    timeout=5
                )

                response.raise_for_status()

                save_time = (
                    time.perf_counter() - save_start
                )

                print(
                    f"Temps de sauvegarde HTTP : "
                    f"{save_time:.3f} s"
                )

                print(
                    "Transcription sauvegardée :",
                    response.json()["id"]
                )

        except Exception as error:

            errors.append(str(error))

            print(
                f"Erreur de traitement du segment {chunk_id} :",
                error
            )


# Start the application
if __name__ == "__main__":

    input("\nAppuie sur Entrée pour commencer...")

    worker = threading.Thread(
        target=transcription_worker,
        name="whisper-worker"
    )

    worker.start()

    try:

        # Start audio capture using the dedicated module
        capture_audio(
            input_device=MICROPHONE,
            sample_rate=sample_rate,
            audio_queue=audio_queue,
            stop_event=stop_event,
            duration=TEST_DURATION
        )

    except KeyboardInterrupt:

        print("\nArrêt demandé.")

    except Exception as error:

        errors.append(str(error))

        print("Erreur de capture :", error)

    finally:

        stop_event.set()

        print("\nCapture terminée.")
        print("Traitement des derniers segments...")

        # Send shutdown sentinel
        audio_queue.put(None)

        # Wait for remaining transcriptions
        worker.join()

    print("\n--- TEST TERMINÉ ---")
    print("Erreurs de traitement :", len(errors))

    if errors:

        print("\n--- DÉTAILS DES ERREURS ---")

        for error in errors:

            print("-", error)