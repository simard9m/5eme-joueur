import threading
import queue
import time

import sounddevice as sd

from .audio_capture import capture_audio
from .speech_to_text import SpeechToText, prepare_audio
from .stt_context import build_stt_prompt
from .tts_client import play_audio

ECHO_TAIL_SECONDS = 0.3


class AudioService:

    def __init__(self, store):

        self.store = store

        self.lock = threading.Lock()
        self.stop_event = threading.Event()
        self.playback_event = threading.Event()
        self.playback_lock = threading.Lock()

        self.thread = None

        self.state = "idle"
        self.game_id = None
        self.input_device = None
        self.output_device = None

        self.transcript_count = 0
        self.last_transcript = None
        self.last_error = None
        
    @staticmethod
    def list_devices():

        devices = sd.query_devices()
        hostapis = sd.query_hostapis()

        results = []

        for index, device in enumerate(devices):

            if device["max_input_channels"] > 0:

                results.append({
                    "id": index,
                    "name": device["name"],
                    "hostapi": hostapis[
                        device["hostapi"]
                    ]["name"],
                    "channels": device["max_input_channels"],
                    "sample_rate": device["default_samplerate"]
                })

        return results
    
    @staticmethod
    def list_output_devices():
        hostapis = sd.query_hostapis()
        return [
            {"id": index, "name": device["name"],
             "hostapi": hostapis[device["hostapi"]]["name"],
             "channels": device["max_output_channels"],
             "sample_rate": device["default_samplerate"]}
            for index, device in enumerate(sd.query_devices())
            if device["max_output_channels"] > 0
        ]

    def output_settings(self):
        devices = self.list_output_devices()
        with self.lock:
            selected = self.output_device
        return {"output_device": selected, "devices": devices}

    def set_output_device(self, output_device):
        if output_device is not None:
            if not any(d["id"] == output_device for d in self.list_output_devices()):
                raise ValueError("Périphérique de sortie introuvable.")
        with self.lock:
            self.output_device = output_device
        return {"output_device": output_device}

    def status(self):

        with self.lock:

            return {
                "state": self.state,
                "game_id": self.game_id,
                "input_device": self.input_device,
                "output_device": self.output_device,
                "transcript_count": self.transcript_count,
                "last_transcript": self.last_transcript,
                "last_error": self.last_error,
                "capture_suspended": self.playback_event.is_set()
            }

    def play_commentary(self, audio, should_play=None):
        # Do not stop or reload Whisper: only discard microphone blocks
        # while the speaker is active and during the short echo tail.
        with self.playback_lock:
            if should_play is not None and not should_play():
                return False

            self.playback_event.set()
            try:
                if should_play is not None and not should_play():
                    return False
                with self.lock:
                    device = self.output_device
                if device is None:
                    play_audio(audio)
                else:
                    play_audio(audio, output_device=device)
                return True
            finally:
                try:
                    time.sleep(ECHO_TAIL_SECONDS)
                finally:
                    self.playback_event.clear()

    def start(self, input_device):

        with self.lock:

            if (
                self.thread is not None
                and self.thread.is_alive()
            ):

                raise RuntimeError(
                    "Le service audio est déjà actif."
                )

            self.stop_event.clear()

            self.state = "starting"
            self.input_device = input_device
            self.game_id = None

            self.transcript_count = 0
            self.last_transcript = None
            self.last_error = None

            self.thread = threading.Thread(
                target=self._run,
                args=(input_device,),
                name="audio-service"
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
    
    def _run(self, input_device):

        audio_queue = queue.Queue(maxsize=3)

        worker = None

        try:

            #get les decks analyse
            state, analyses = (
                self.store.get_commentary_data()
            )

            game_id = state["game_id"]

            if game_id is None:

                raise RuntimeError(
                    "Aucune partie active."
                )

            prompt = build_stt_prompt(
                state,
                analyses
            )

            with self.lock:

                self.game_id = game_id

            #get al config micro
            device_info = sd.query_devices(
                input_device,
                kind="input"
            )

            sample_rate = int(
                device_info["default_samplerate"]
            )

            #load whisper
            stt = SpeechToText(
                input_device=input_device
            )

            if self.stop_event.is_set():
                return

            #start le transcription
            worker = threading.Thread(
                target=self._transcription_worker,
                args=(
                    audio_queue,
                    stt,
                    sample_rate,
                    prompt,
                    game_id
                ),
                name="whisper-worker"
            )

            worker.start()

            with self.lock:

                if not self.stop_event.is_set():
                    self.state = "running"

            print("Service audio démarré.")

            #capture coninuee
            capture_audio(
                input_device=input_device,
                sample_rate=sample_rate,
                audio_queue=audio_queue,
                stop_event=self.stop_event,
                duration=None,
                playback_event=self.playback_event
            )

        except Exception as error:

            with self.lock:

                self.last_error = str(error)
                self.state = "error"

            print("Erreur du service audio :", error)

        finally:

            self.stop_event.set()

            if worker is not None:

                audio_queue.put(None)
                worker.join()

            with self.lock:

                if self.last_error is not None:
                    self.state = "error"
                else:
                    self.state = "idle"

            print("Service audio arrêté.")
            
    def _transcription_worker(self,audio_queue,stt,sample_rate,prompt,game_id):
        failed = False

        while True:

            item = audio_queue.get()

            if item is None:
                break

            if failed:
                continue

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

                #prepare l'audio
                audio = prepare_audio(
                    raw_audio,
                    sample_rate
                )

                #transcrit l'audio
                result = stt.transcribe(
                    audio,
                    initial_prompt=prompt
                )

                text = result["text"].strip()

                if not text:
                    continue

                #la criss direct dans sqlite
                save_start = time.perf_counter()

                transcript_id = (
                    self.store.save_transcript(
                        game_id=game_id,
                        started_at=started_at,
                        ended_at=ended_at,
                        text=text,
                        processing_time=result[
                            "processing_time"
                        ]
                    )
                )

                save_time = (
                    time.perf_counter() - save_start
                )

                with self.lock:

                    self.transcript_count += 1
                    self.last_transcript = text

                rtf = (
                    result["processing_time"]
                    / result["audio_duration"]
                )

                print(f"\n[WHISPER - Segment {chunk_id}]")
                print("Texte :", text)
                print("ID SQLite :", transcript_id)

                print(
                    f"Inférence : "
                    f"{result['processing_time']:.3f} s"
                )

                print(f"Attente : {waiting_time:.3f} s")
                print(f"RTF : {rtf:.3f}")
                print(f"Sauvegarde SQLite : {save_time:.3f} s")

            except Exception as error:

                with self.lock:

                    self.last_error = str(error)
                    self.state = "error"

                print("Erreur de transcription :", error)

                failed = True
                self.stop_event.set()