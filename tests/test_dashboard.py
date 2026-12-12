import sys
import unittest
from unittest.mock import Mock, patch

if sys.platform == "win32":
    import main


@unittest.skipUnless(sys.platform == "win32", "The desktop app imports Windows APIs")
class DashboardTests(unittest.TestCase):
    def setUp(self):
        self.queue = []
        self.app = Mock(_status_refresh_in_flight=True, _secure_boot_warned=False, current_language="ru")
        self.app.after.side_effect = lambda delay, fn, *args: self.queue.append((fn, args))

    def flush(self):
        while self.queue:
            callback, args = self.queue.pop(0)
            callback(*args)

    def test_error_reaches_log_after_worker_returns(self):
        with patch("main.check_system_status", side_effect=OSError("WMI unavailable")):
            main.ZernixNexusApp._refresh_status_cards_worker(self.app)

        self.assertFalse(self.app._status_refresh_in_flight)
        self.app._append_log.assert_not_called()
        self.flush()
        self.app._append_log.assert_called_once_with("Status refresh failed: WMI unavailable")
        self.app.dashboard_page.refresh_status_cards.assert_not_called()

    def test_success_updates_cards_in_current_language(self):
        snapshot = {"profile": "Standard"}
        with patch("main.check_system_status", return_value=snapshot):
            main.ZernixNexusApp._refresh_status_cards_worker(self.app)

        self.assertFalse(self.app._status_refresh_in_flight)
        self.app.dashboard_page.refresh_status_cards.assert_not_called()
        self.app.current_language = "en"
        self.flush()
        self.app.dashboard_page.refresh_status_cards.assert_called_once_with(snapshot, "en")
        self.app._append_log.assert_not_called()
