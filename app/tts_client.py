import io
import json
import time
import wave
from math import gcd
from urllib.request import Request, build_opener, ProxyHandler

import numpy as np
import sounddevice as sd
from scipy.signal import resample_poly

TTS_URL = "http://127.0.0.1:8001"
TTS_TIMEOUT = 30
opener = build_opener(ProxyHandler({}))


def check_tts():
    try:
        with opener.open(f"{TTS_URL}/health", timeout=2) as response:
            return json.loads(response.read()).get("status") == "ready"
    except Exception:
        return False


def synthesize(text):
    text = text.strip()
    if not text:
        raise ValueError("Commentaire vide.")
    request = Request(
        f"{TTS_URL}/synthesize",
        data=json.dumps({"text": text}).encode("utf-8"),
        headers={"Content-Type": "application/json"}, method="POST"
    )
    start = time.perf_counter()
    with opener.open(request, timeout=TTS_TIMEOUT) as response:
        if response.headers.get_content_type() != "audio/wav":
            raise RuntimeError("Réponse audio invalide.")
        audio = response.read()
    if audio[:4] != b"RIFF" or audio[8:12] != b"WAVE":
        raise RuntimeError("Fichier WAV invalide.")
    print(f"[TTS] Génération : {time.perf_counter() - start:.3f} s")
    print(f"[TTS] Audio reçu : {len(audio)} octets")
    return audio


def play_audio(audio, output_device=None):
    # Decode the PCM16 WAV returned by the local TTS server.
    with wave.open(io.BytesIO(audio), "rb") as source:
        if source.getsampwidth() != 2 or source.getcomptype() != "NONE":
            raise ValueError("WAV PCM 16 bits attendu.")
        rate = source.getframerate()
        channels = source.getnchannels()
        samples = np.frombuffer(source.readframes(source.getnframes()), dtype="<i2")
    if not samples.size:
        raise ValueError("Audio vide.")
    samples = samples.reshape(-1, channels).astype(np.float32) / 32768.0
    # Match the device's native sample rate (e.g. 48 kHz for WASAPI).
    info = sd.query_devices(output_device, kind="output")
    target_rate = int(round(info["default_samplerate"]))
    target_channels = min(2, int(info["max_output_channels"]))
    if target_rate <= 0 or target_channels < 1:
        raise ValueError("Périphérique de sortie indisponible.")
    if target_rate != rate:
        factor = gcd(target_rate, rate)
        samples = resample_poly(samples, target_rate // factor, rate // factor, axis=0)
    if samples.shape[1] != target_channels:
        samples = np.repeat(samples.mean(axis=1, keepdims=True), target_channels, axis=1)
    samples = np.ascontiguousarray(np.clip(samples, -1, 1), dtype=np.float32)
    # Dedicated blocking output stream; does not stop the input stream.
    with sd.OutputStream(device=output_device, samplerate=target_rate,
                         channels=target_channels, dtype="float32") as stream:
        stream.write(samples)


def make_test_audio():
    # Quiet, ramped two-tone signal. No synthesis or external request.
    rate = 24000
    def tone(freq):
        t = np.arange(int(rate * 0.23)) / rate
        envelope = np.minimum(1.0, np.minimum(t / 0.025, (t[-1] - t) / 0.025))
        return 0.12 * envelope * np.sin(2 * np.pi * freq * t)
    samples = np.concatenate((tone(440), np.zeros(int(rate * 0.08)), tone(660)))
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as output:
        output.setnchannels(1)
        output.setsampwidth(2)
        output.setframerate(rate)
        output.writeframes((samples * 32767).astype("<i2").tobytes())
    return buffer.getvalue()
