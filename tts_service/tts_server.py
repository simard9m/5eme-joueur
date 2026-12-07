import os
import io
import json
import time

from pathlib import Path
from http.server import HTTPServer, BaseHTTPRequestHandler

os.environ["HF_HUB_OFFLINE"] = "1"

import torch
import soundfile as sf

from faster_qwen3_tts import FasterQwen3TTS


BASE = Path(__file__).resolve().parent

HOST = "127.0.0.1"
PORT = 8001

MODEL_ID = "Qwen/Qwen3-TTS-12Hz-0.6B-Base"

REFERENCE_AUDIO = BASE / "vercheval.mp3"
REFERENCE_TEXT = BASE / "vercheval.txt"

MAX_TEXT_LENGTH = 1000

model = None
voice_prompt = None


def initialize():

    global model, voice_prompt

    if not torch.cuda.is_available():
        raise RuntimeError("CUDA non disponible.")

    print("GPU :", torch.cuda.get_device_name(0))

    print("Chargement de Faster Qwen...")

    start = time.perf_counter()

    model = FasterQwen3TTS.from_pretrained(
        MODEL_ID
    )

    print("Préparation de la voix...")

    voice_prompt = model.model.create_voice_clone_prompt(
        ref_audio=str(REFERENCE_AUDIO),
        ref_text=REFERENCE_TEXT.read_text(
            encoding="utf-8"
        ).strip(),
        x_vector_only_mode=False
    )

    print("Préchauffage du modèle...")

    generate_audio(
        "Bienvenue à cette nouvelle partie de Magic."
    )

    print(
        f"Initialisation terminée : "
        f"{time.perf_counter() - start:.3f} s"
    )


def generate_audio(text):

    torch.cuda.synchronize()

    start = time.perf_counter()

    with torch.inference_mode():

        wavs, sample_rate = model.generate_voice_clone(
            text=text,
            language="French",
            voice_clone_prompt=voice_prompt
        )

    torch.cuda.synchronize()

    elapsed = time.perf_counter() - start

    audio = wavs[0]

    duration = len(audio) / sample_rate

    # Encode the waveform directly in memory
    buffer = io.BytesIO()

    sf.write(
        buffer,
        audio,
        sample_rate,
        format="WAV",
        subtype="PCM_16"
    )

    print(f"Génération : {elapsed:.3f} s")
    print(f"Durée audio : {duration:.3f} s")

    return buffer.getvalue()


class TTSHandler(BaseHTTPRequestHandler):

    def send_json(self, status, data):

        body = json.dumps(
            data,
            ensure_ascii=False
        ).encode("utf-8")

        self.send_response(status)

        self.send_header(
            "Content-Type",
            "application/json; charset=utf-8"
        )

        self.send_header(
            "Content-Length",
            str(len(body))
        )

        self.end_headers()
        self.wfile.write(body)


    def do_GET(self):

        if self.path == "/health":

            self.send_json(200, {
                "status": "ready",
                "model": MODEL_ID,
                "device": "cuda"
            })

        else:

            self.send_json(404, {
                "error": "Route inconnue."
            })


    def do_POST(self):

        if self.path != "/synthesize":

            self.send_json(404, {
                "error": "Route inconnue."
            })

            return

        # Reject browser-originated synthesis requests
        if self.headers.get("Origin"):

            self.send_json(403, {
                "error": "Origine non autorisée."
            })

            return

        if self.headers.get_content_type() != "application/json":

            self.send_json(415, {
                "error": "JSON attendu."
            })

            return

        try:

            length = int(
                self.headers.get("Content-Length", "0")
            )

            if not 0 < length <= 8192:
                raise ValueError("Requête invalide.")

            data = json.loads(
                self.rfile.read(length).decode("utf-8")
            )

            if not isinstance(data, dict):
                raise ValueError("JSON invalide.")

            text = data.get("text", "")

            if not isinstance(text, str):
                raise ValueError("Texte invalide.")

            text = text.strip()

            if not text:
                raise ValueError("Texte vide.")

            if len(text) > MAX_TEXT_LENGTH:
                raise ValueError("Texte trop long.")

        except (ValueError, UnicodeError) as error:

            self.send_json(400, {
                "error": str(error)
            })

            return

        try:

            audio = generate_audio(text)

        except Exception as error:

            print("Erreur TTS :", error)

            self.send_json(500, {
                "error": "Échec de la synthèse vocale."
            })

            return

        self.send_response(200)

        self.send_header(
            "Content-Type",
            "audio/wav"
        )

        self.send_header(
            "Content-Length",
            str(len(audio))
        )

        self.end_headers()
        self.wfile.write(audio)


def main():

    initialize()

    # Process one synthesis request at a time
    server = HTTPServer(
        (HOST, PORT),
        TTSHandler
    )

    print("\n" + "=" * 60)
    print("SERVICE TTS PRÊT")
    print(f"Adresse : http://{HOST}:{PORT}")
    print("Modèle :", MODEL_ID)
    print("Mode : local, hors ligne")
    print("=" * 60)

    try:

        server.serve_forever()

    except KeyboardInterrupt:

        print("\nArrêt du service TTS.")

    finally:

        server.server_close()


if __name__ == "__main__":
    main()