import json
import time
import winsound

from urllib.request import (
    Request,
    build_opener,
    ProxyHandler
)


TTS_URL = "http://127.0.0.1:8001"
TTS_TIMEOUT = 30

# Ensure that requests never use an external proxy
opener = build_opener(ProxyHandler({}))


def check_tts():

    try:

        with opener.open(
            f"{TTS_URL}/health",
            timeout=2
        ) as response:

            data = json.loads(response.read())

            return data.get("status") == "ready"

    except Exception:

        return False


def synthesize(text):

    text = text.strip()

    if not text:
        raise ValueError("Commentaire vide.")

    request = Request(
        f"{TTS_URL}/synthesize",
        data=json.dumps({
            "text": text
        }).encode("utf-8"),
        headers={
            "Content-Type": "application/json"
        },
        method="POST"
    )

    start = time.perf_counter()

    with opener.open(
        request,
        timeout=TTS_TIMEOUT
    ) as response:

        if response.headers.get_content_type() != "audio/wav":
            raise RuntimeError("Réponse audio invalide.")

        audio = response.read()

    if audio[:4] != b"RIFF" or audio[8:12] != b"WAVE":
        raise RuntimeError("Fichier WAV invalide.")

    elapsed = time.perf_counter() - start

    print(f"[TTS] Génération : {elapsed:.3f} s")
    print(f"[TTS] Audio reçu : {len(audio)} octets")

    return audio


def play_audio(audio):

    # Synchronous playback
    winsound.PlaySound(
        audio,
        winsound.SND_MEMORY | winsound.SND_NODEFAULT
    )