import subprocess
import unittest
from unittest.mock import patch

from core.monitoring import read_gpu_names, read_gpu_stats, read_thermal_zone


def output(text, code=0):
    return subprocess.CompletedProcess([], code, stdout=text)


@patch("core.monitoring.subprocess.run")
class MonitoringTests(unittest.TestCase):
    def test_timeout_drops_old_sample_and_next_poll_recovers(self, run):
        run.side_effect = [
            output("80, 73\n"),
            subprocess.TimeoutExpired("nvidia-smi", 3),
            output("0, 42\n"),
        ]
        self.assertEqual(read_gpu_stats(), (80, 73))
        self.assertEqual(read_gpu_stats(), (None, None))
        self.assertEqual(read_gpu_stats(), (0, 42))

    def test_unavailable_fields_do_not_hide_valid_readings(self, run):
        run.side_effect = [output("12, N/A"), output("N/A, 48"), output("nan, inf")]
        self.assertEqual(read_gpu_stats(), (12, None))
        self.assertEqual(read_gpu_stats(), (None, 48))
        self.assertEqual(read_gpu_stats(), (None, None))

    def test_missing_tools_and_unsuccessful_commands(self, run):
        run.side_effect = [FileNotFoundError(), FileNotFoundError(), output("70, 50", code=1)]
        self.assertEqual(read_gpu_names(), [])
        self.assertIsNone(read_thermal_zone())
        self.assertEqual(read_gpu_stats(), (None, None))
        for call in run.call_args_list:
            self.assertGreater(call.kwargs["timeout"], 0)
            self.assertLessEqual(call.kwargs["timeout"], 3)
            self.assertFalse(call.kwargs.get("shell", False))

    def test_video_controller_names(self, run):
        run.return_value = output("Name\nGPU A  \n\nGPU B\nGPU A\n")
        self.assertEqual(read_gpu_names(), ["GPU A", "GPU B"])

    def test_highest_valid_thermal_reading(self, run):
        run.return_value = output(
            "CurrentTemperature=3100\nCurrentTemperature=bad\n"
            "CurrentTemperature=3250\nCurrentTemperature=9999\n"
        )
        self.assertAlmostEqual(read_thermal_zone(), 51.85)
