import io
import unittest
import wave
from unittest.mock import Mock, patch

import numpy as np

from app.audio_service import AudioService
from app.tts_client import make_test_audio, play_audio


class AudioOutputTests(unittest.TestCase):
    def setUp(self):
        self.service = AudioService(Mock())
        self.devices = [
            {'name':'Micro', 'hostapi':0, 'max_input_channels':1,
             'max_output_channels':0, 'default_samplerate':44100},
            {'name':'Speaker', 'hostapi':0, 'max_input_channels':0,
             'max_output_channels':2, 'default_samplerate':48000}
        ]

    def test_output_device_filter(self):
        with patch('app.audio_service.sd.query_devices', return_value=self.devices), \
             patch('app.audio_service.sd.query_hostapis', return_value=[{'name':'WASAPI'}]):
            self.assertEqual([d['id'] for d in self.service.list_output_devices()], [1])
            self.assertEqual(self.service.set_output_device(1), {'output_device':1})
            self.assertEqual(self.service.output_settings()['output_device'], 1)
            with self.assertRaises(ValueError):
                self.service.set_output_device(0)
            self.assertEqual(self.service.set_output_device(None), {'output_device':None})

    def test_selected_output_and_microphone_gate(self):
        self.service.output_device = 1
        def play(audio, output_device):
            self.assertTrue(self.service.status()['capture_suspended'])
            self.assertEqual(output_device, 1)
        with patch('app.audio_service.play_audio', side_effect=play) as mocked, \
             patch('app.audio_service.time.sleep'):
            self.assertTrue(self.service.play_commentary(b'wave'))
            mocked.assert_called_once_with(b'wave', output_device=1)
        self.assertFalse(self.service.playback_event.is_set())

    def test_error_releases_gate(self):
        with patch('app.audio_service.play_audio', side_effect=RuntimeError('device')), \
             patch('app.audio_service.time.sleep'):
            with self.assertRaises(RuntimeError):
                self.service.play_commentary(b'wave')
        self.assertFalse(self.service.playback_event.is_set())

    def test_tone_is_pcm16(self):
        with wave.open(io.BytesIO(make_test_audio()), 'rb') as wav:
            self.assertEqual(wav.getsampwidth(), 2)
            self.assertEqual(wav.getnchannels(), 1)
            self.assertEqual(wav.getframerate(), 24000)
            self.assertEqual(wav.getnframes(), 12960)

    def test_resample_and_route(self):
        stream = Mock()
        with patch('app.tts_client.sd.query_devices', return_value=self.devices[1]), \
             patch('app.tts_client.sd.OutputStream') as output:
            output.return_value.__enter__.return_value = stream
            play_audio(make_test_audio(), output_device=1)
            output.assert_called_once_with(device=1, samplerate=48000, channels=2, dtype='float32')
            samples = stream.write.call_args.args[0]
            self.assertEqual(samples.shape, (25920, 2))
            self.assertEqual(samples.dtype, np.float32)
            self.assertTrue(np.allclose(samples[:, 0], samples[:, 1]))


if __name__ == '__main__':
    unittest.main(verbosity=2)
