import queue
import threading
import unittest
from unittest.mock import Mock, patch

import numpy as np

from app.audio_capture import capture_audio
from app.audio_service import AudioService
from app.commentary_engine import CommentaryEngine


class IntegrationTests(unittest.TestCase):
    def setUp(self):
        self.store = Mock()
        self.store.state.return_value = {"game_id": 1}

    def engine(self, synth=None, player=None):
        return CommentaryEngine(
            self.store,
            synthesizer=synth or Mock(return_value=b"wave"),
            player=player or Mock(return_value=True),
            poll_interval=0
        )

    def test_capture_discards_playback_and_partial_segment(self):
        playback = threading.Event()
        stop = threading.Event()
        captured = queue.Queue()
        # Clean speech, silence, interrupted speech, playback, transition,
        # then a second clean segment. Different amplitudes identify blocks.
        blocks = ([0.02] * 4 + [0.0] * 13 + [0.03] * 4 +
                  [0.9] * 8 + [0.9] + [0.04] * 4 + [0.0] * 13)
        class Stream:
            read_available = 0
            index = 0
            def __enter__(self):
                return self
            def __exit__(self, *args):
                pass
            def read(self, frames):
                i = self.index
                self.index += 1
                if i == 21:
                    playback.set()
                elif i == 29:
                    playback.clear()
                return np.full((frames, 1), blocks[i], dtype=np.float32), False
        with patch("app.audio_capture.sd.InputStream", return_value=Stream()):
            capture_audio(0, 1000, captured, stop,
                          duration=len(blocks) / 10, playback_event=playback)
        self.assertEqual(captured.qsize(), 2)
        first = captured.get()[1]
        second = captured.get()[1]
        self.assertTrue(np.isclose(first.max(), 0.02))
        self.assertTrue(np.isclose(second.max(), 0.04))
        self.assertFalse(np.any(np.isclose(second, 0.03)))

    def test_playback_gate_and_echo_tail(self):
        service = AudioService(self.store)
        def play(_):
            self.assertTrue(service.status()["capture_suspended"])
        def tail(seconds):
            self.assertGreaterEqual(seconds, 0.3)
            self.assertTrue(service.playback_event.is_set())
        with patch("app.audio_service.play_audio", side_effect=play), \
                patch("app.audio_service.time.sleep", side_effect=tail):
            self.assertTrue(service.play_commentary(b"wave"))
        self.assertFalse(service.playback_event.is_set())

    def test_playback_error_releases_microphone(self):
        service = AudioService(self.store)
        with patch("app.audio_service.play_audio", side_effect=RuntimeError("audio")), \
                patch("app.audio_service.time.sleep"):
            with self.assertRaises(RuntimeError):
                service.play_commentary(b"wave")
        self.assertFalse(service.playback_event.is_set())

    def test_synthesis_failure_then_recovery(self):
        synth = Mock(side_effect=[ConnectionError(), b"wave"])
        player = Mock(return_value=True)
        engine = self.engine(synth, player)
        engine._speak("Premier commentaire", 1)
        self.assertEqual(engine.status()["tts_state"], "error")
        player.assert_not_called()
        engine._speak("Deuxième commentaire", 1)
        self.assertEqual(engine.status()["tts_state"], "idle")
        self.assertEqual(engine.status()["spoken_count"], 1)
        self.assertIsNone(engine.status()["last_tts_error"])

    def test_stop_during_synthesis(self):
        engine = self.engine()
        def synth(_):
            engine.stop_event.set()
            return b"wave"
        engine.synthesizer = synth
        engine._speak("Commentaire", 1)
        engine.player.assert_not_called()
        self.assertEqual(engine.status()["spoken_count"], 0)

    def test_game_change_during_synthesis(self):
        engine = self.engine()
        def synth(_):
            self.store.state.return_value = {"game_id": 2}
            return b"wave"
        engine.synthesizer = synth
        engine._speak("Commentaire", 1)
        engine.player.assert_not_called()

    def test_cancel_before_playback(self):
        service = AudioService(self.store)
        with patch("app.audio_service.play_audio") as play:
            self.assertFalse(service.play_commentary(b"wave", should_play=lambda: False))
            play.assert_not_called()
        self.assertFalse(service.playback_event.is_set())

    def test_engine_speaks_only_non_silent_results(self):
        for silent in (True, False):
            with self.subTest(silent=silent):
                context = {"game_id": 1,
                           "official_state": {"recent_events": [{"event_id": 1}]},
                           "observations": {"recent_transcripts": []}}
                engine = self.engine()
                engine.context_builder = Mock(return_value=context)
                engine.generator = Mock(return_value={"silent": silent, "comment": "Test", "total_tokens": 5})
                def decision(*args, **kwargs):
                    if engine.attempt_count:
                        engine.stop_event.set()
                        return {"should_generate": False, "reason": "stop"}
                    return {"should_generate": True, "reason": "test"}
                with patch("app.commentary_engine.evaluate_trigger", side_effect=decision):
                    engine._run(1, False, 0, 0)
                self.assertEqual(engine.synthesizer.call_count, int(not silent))
                self.assertEqual(engine.status()["spoken_count"], int(not silent))
                self.assertEqual(engine.status()["comment_count"], int(not silent))


if __name__ == "__main__":
    unittest.main(verbosity=2)
