import queue
import time
import numpy as np
import sounddevice as sd

from collections import deque
from datetime import datetime, timezone, timedelta


BLOCK_DURATION = 0.1
SILENCE_DURATION = 1.3
PRE_ROLL_DURATION = 0.3

MAX_CHUNK_DURATION = 12
MIN_VOICE_DURATION = 0.3

RMS_THRESHOLD = 0.004


def capture_audio(
    input_device,
    sample_rate,
    audio_queue,
    stop_event,
    duration=None,
    playback_event=None
):

    frames_per_block = int(
        sample_rate * BLOCK_DURATION
    )

    total_blocks = (
        round(duration / BLOCK_DURATION)
        if duration is not None
        else None
    )

    silence_limit = round(
        SILENCE_DURATION / BLOCK_DURATION
    )

    max_blocks = round(
        MAX_CHUNK_DURATION / BLOCK_DURATION
    )

    min_voice_blocks = round(
        MIN_VOICE_DURATION / BLOCK_DURATION
    )

    pre_roll = deque(
        maxlen=round(
            PRE_ROLL_DURATION / BLOCK_DURATION
        )
    )

    active_blocks = []

    silence_blocks = 0
    voice_blocks = 0
    chunk_id = 0
    block_index = 0
    was_suspended = False

    def capture_suspended():
        return playback_event is not None and playback_event.is_set()

    def emit_chunk(reason):

        nonlocal chunk_id

        chunk_id += 1

        audio = np.concatenate(
            active_blocks,
            axis=0
        )

        audio_duration = len(audio) / sample_rate

        ended_at = capture_start + timedelta(
            seconds=(
                block_index
                * frames_per_block
                / sample_rate
            )
        )

        started_at = ended_at - timedelta(
            seconds=audio_duration
        )

        try:

            audio_queue.put_nowait((
                chunk_id,
                audio,
                time.perf_counter(),
                started_at.isoformat(),
                ended_at.isoformat()
            ))

        except queue.Full:

            raise RuntimeError(
                "Whisper accumule trop de retard."
            )

        print(f"\n[CAPTURE - Segment {chunk_id}]")
        print(f"Durée : {audio_duration:.2f} s")
        print(f"Raison : {reason}")
        print(f"Début : {started_at.isoformat()}")
        print(f"Fin : {ended_at.isoformat()}")


    with sd.InputStream(
        device=input_device,
        samplerate=sample_rate,
        channels=1,
        dtype="float32"
    ) as stream:

        capture_start = datetime.now(timezone.utc)

        print("Écoute dynamique démarrée...")

        try:

            while not stop_event.is_set():

                if (
                    total_blocks is not None
                    and block_index >= total_blocks
                ):
                    break

                muted_before_read = capture_suspended()

                block, overflowed = stream.read(
                    frames_per_block
                )

                if overflowed:

                    raise RuntimeError(
                        "Débordement du flux audio."
                    )

                block_index += 1

                # Keep draining the microphone during playback. Never feed
                # speaker audio or a partially captured segment to Whisper.
                if muted_before_read or capture_suspended():
                    if not was_suspended:
                        print("[CAPTURE] Suspendue pendant le commentaire.")
                    was_suspended = True
                    active_blocks = []
                    pre_roll.clear()
                    silence_blocks = 0
                    voice_blocks = 0
                    continue

                if was_suspended:
                    # Discard any complete blocks still buffered by PortAudio.
                    if stream.read_available >= frames_per_block:
                        continue
                    was_suspended = False
                    print("[CAPTURE] Écoute réactivée.")
                    # Drop the transition block as an extra echo margin.
                    continue

                rms = np.sqrt(
                    np.mean(block ** 2)
                )

                is_voice = rms >= RMS_THRESHOLD

                # No active segment
                if not active_blocks:

                    if is_voice:

                        active_blocks = list(pre_roll)
                        active_blocks.append(block)

                        pre_roll.clear()

                        voice_blocks = 1
                        silence_blocks = 0

                    else:

                        pre_roll.append(block)

                    continue

                # Active segment
                active_blocks.append(block)

                if is_voice:

                    voice_blocks += 1
                    silence_blocks = 0

                else:

                    silence_blocks += 1

                reached_silence = (
                    silence_blocks >= silence_limit
                )

                reached_max = (
                    len(active_blocks) >= max_blocks
                )

                if reached_silence or reached_max:

                    if voice_blocks >= min_voice_blocks:

                        reason = (
                            "Silence détecté"
                            if reached_silence
                            else "Durée maximale"
                        )

                        emit_chunk(reason)

                    active_blocks = []
                    silence_blocks = 0
                    voice_blocks = 0
                    pre_roll.clear()

        except KeyboardInterrupt:

            stop_event.set()

            print("\nArrêt demandé.")

        # Flush remaining speech
        if active_blocks and not capture_suspended():

            if voice_blocks >= min_voice_blocks:

                emit_chunk("Arrêt de l'écoute")