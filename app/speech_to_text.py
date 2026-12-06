import time
import sounddevice as sd
import numpy as np
from math import gcd
from scipy.signal import resample_poly
from faster_whisper import WhisperModel

TARGET_SAMPLE_RATE = 16000
CHANNELS = 1
MODEL_SIZE = "small"
DEVICE = "cpu"
COMPUTE_TYPE = "int8"

def prepare_audio(audio, sample_rate):

    audio = audio.flatten()

    if sample_rate != TARGET_SAMPLE_RATE:

        factor = gcd(
            sample_rate,
            TARGET_SAMPLE_RATE
        )

        audio = resample_poly(
            audio,
            up=TARGET_SAMPLE_RATE // factor,
            down=sample_rate // factor
        )

    return audio.astype(np.float32)

#la classe pour notre super speech to text
class SpeechToText:

    def __init__(
        self,
        input_device=None,
        model_size=MODEL_SIZE,
        device=DEVICE,
        compute_type=COMPUTE_TYPE
    ):

        self.input_device = input_device

        print(f"Chargement de Whisper {model_size}...")

        start = time.perf_counter()

        self.model = WhisperModel(
            model_size,
            device=device,
            compute_type=compute_type
        )

        self.load_time = time.perf_counter() - start

        print(
            f"Modèle chargé en {self.load_time:.2f} secondes."
        )
    
    #el recordo
    def record(self, duration=5):

        device_info = sd.query_devices(
            self.input_device,
            kind="input"
        )

        sample_rate = int(
            device_info["default_samplerate"]
        )

        audio = sd.rec(
            int(duration * sample_rate),
            samplerate=sample_rate,
            channels=CHANNELS,
            dtype="float32",
            device=self.input_device
        )

        sd.wait()

        return prepare_audio(audio, sample_rate)
    
    #le boutte interessant est la la transcription ai
    def transcribe(self, audio, initial_prompt=None,hotwords=None):

        start = time.perf_counter()

        segments, info = self.model.transcribe(
            audio,
            language="fr",
            task="transcribe",
            beam_size=5,
            vad_filter=True,
            initial_prompt=initial_prompt,
            hotwords=hotwords
        )

        texts = []

        for segment in segments:

            texts.append({
                "start": segment.start,
                "end": segment.end,
                "text": segment.text.strip()
            })

        elapsed = time.perf_counter() - start

        text = " ".join(
            segment["text"]
            for segment in texts
        )

        return {
            "text": text,
            "segments": texts,
            "language": info.language,
            "audio_duration": len(audio) / TARGET_SAMPLE_RATE,
            "processing_time": elapsed
        }