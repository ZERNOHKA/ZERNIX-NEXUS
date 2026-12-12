import os
import sys
import unittest
from unittest.mock import Mock, patch

if sys.platform == "win32":
    import licensing
    import main


@unittest.skipUnless(sys.platform == "win32", "Desktop integration tests run on Windows")
class DemoTests(unittest.TestCase):
    def setUp(self):
        self.enterContext(patch.dict(os.environ, {"ZERNIX_PORTFOLIO_MODE": "1"}))
        self.enterContext(patch("main.get_system_info", return_value={"gpu": "Test GPU"}))
        self.enterContext(patch("main.is_admin", return_value=False))
        self.enterContext(patch("main.ZernixNexusApp._refresh_status_cards"))
        self.enterContext(patch("main.ZernixNexusApp._hardware_worker_loop"))
        self.hwid = self.enterContext(patch("main.get_server_hwid", return_value="TEST-HWID"))
        self.read_prefs = self.enterContext(patch("ui.screens.presets.preserve_virtualization_enabled"))
        self.write_prefs = self.enterContext(patch("ui.screens.presets.set_preserve_virtualization_enabled"))
        self.check_license = self.enterContext(patch("licensing.check_license"))
        self.read_key = self.enterContext(patch("main.read_saved_license_key"))
        result = licensing.ensure_license_or_exit()
        self.assertEqual(result, licensing.DEMO_MODE_RESULT)
        self.app = main.ZernixNexusApp(demo_mode=True)
        self.addCleanup(self.close_window)
        self.app.withdraw()
        self.app.report_callback_exception = Mock()
        self.app.update()

    def close_window(self):
        # Cancel timers first so Tk cannot call destroyed widgets during the next test.
        for job in self.app.tk.call("after", "info"):
            self.app.tk.call("after", "cancel", job)
        self.app.destroy()

    def test_demo_opens_and_stays_in_preview_after_language_change(self):
        app = self.app
        self.assertEqual(app.current_page_key, "dashboard")
        for page in ("advanced", "license"):
            app.nav_buttons[page].invoke()
            self.assertEqual(app.current_page_key, page)
        for _ in range(2):
            app.change_language()
            app.update()
            self.assertIn(app.tr("license_demo"), app.license_page.status_label.cget("text"))
            self.assertEqual(app.license_page.server_hint_label.cget("text"), app.tr("license_demo_hint"))
        self.hwid.assert_not_called()
        self.check_license.assert_not_called()
        self.read_key.assert_not_called()
        self.assertIsNone(app.license_overlay)
        self.assertFalse(hasattr(app.license_page, "entry"))
        self.assertFalse(hasattr(app.license_page, "hwid_label"))
        app.report_callback_exception.assert_not_called()

    def test_demo_actions_do_not_start_jobs_or_save_preferences(self):
        app = self.app
        presets = app.advanced_page.presets_page
        with (
            patch("main.threading.Thread.start") as start,
            patch("main.messagebox") as dialogs,
            patch.object(app, "_confirm_faceit_sensitive_action") as confirm,
        ):
            app.dashboard_page.boost_button.command()
            app.dashboard_page.rollback_button.command()
            for card in presets.cards.values():
                card["button"].invoke()
            self.assertEqual(presets._dev_switch.cget("state"), "disabled")
            presets._dev_switch.toggle()
            for page in (app.advanced_page.system_page, app.advanced_page.gaming_page):
                self.assertTrue(page._pending_rows)
                for action in page._pending_rows:
                    action.handler()

        start.assert_not_called()
        confirm.assert_not_called()
        self.assertEqual(dialogs.mock_calls, [])
        self.read_prefs.assert_not_called()
        self.write_prefs.assert_not_called()
        self.assertEqual(app.status_log_lines[-1], app.tr("demo_mode_banner"))

    def test_regular_license_screen_still_shows_activation_controls(self):
        app = self.app
        screen = main.LicenseFrame(
            app, app.tr, "example.txt", "TEST-ID", False, Mock(), Mock(), Mock()
        )
        self.assertIn(app.tr("license_inactive"), screen.status_label.cget("text"))
        self.assertIn("TEST-ID", screen.hwid_label.cget("text"))
        screen.apply_language(app.tr, True)
        self.assertIn(app.tr("license_active"), screen.status_label.cget("text"))
        self.assertEqual(screen.activate_button.cget("text"), app.tr("license_activate"))
        self.assertEqual(screen.deactivate_button.cget("text"), app.tr("license_remove"))

    def test_dashboard_clears_stale_gpu_reading_then_recovers(self):
        app = self.app
        card = app.dashboard_page.monitor_cards["gpu"]
        with (
            patch("main.psutil.cpu_percent", return_value=15),
            patch("main.psutil.virtual_memory", return_value=Mock(percent=50, used=1024, total=2048)),
            patch.object(app, "_get_cpu_temp", return_value=None),
            patch("main.read_gpu_stats", side_effect=[(80, 73), (None, None), (0, 42)]),
        ):
            for expected in ("80%", "\u2014", "0%"):
                snapshot = app._get_hardware_snapshot()
                app.dashboard_page.update_hardware_snapshot(snapshot)
                self.assertEqual(card["value"].cget("text"), expected)
                if snapshot["gpu"] is None:
                    self.assertEqual(card["sub"].cget("text"), app.tr("temperature_na"))
                    self.assertEqual(card["progress"].get(), 0)
