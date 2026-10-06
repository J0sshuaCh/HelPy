import sys
import unittest
from PyQt5.QtWidgets import QApplication

from app.core.license_manager import license_manager
from app.ui.shared import ui_settings
from app.ui.overlay_window.preferences_dialog import PreferencesDialog

app = QApplication.instance() or QApplication(sys.argv)

class DummyOverlay:
    pass

class DummyThemeManager:
    def cambiar_tema_interfaz(self, theme):
        pass

class TestPreferencesLicense(unittest.TestCase):
    def setUp(self):
        self.dialog = PreferencesDialog(ui_settings, DummyThemeManager(), DummyOverlay())
        self.dialog.show()

    def tearDown(self):
        self.dialog.close()

    def test_license_nav_button_exists(self):
        self.assertIn("licencia", self.dialog._nav_buttons)
        btn = self.dialog._nav_buttons["licencia"]
        self.assertTrue(btn.isCheckable())

    def test_switch_to_license_section(self):
        self.dialog._switch_section("licencia")
        self.assertTrue(self.dialog.license_panel.isVisible())
        self.assertFalse(self.dialog.panel.isVisible())

        # Volver a IA
        self.dialog._switch_section("ia")
        self.assertFalse(self.dialog.license_panel.isVisible())
        self.assertTrue(self.dialog.panel.isVisible())

    def test_license_panel_reflects_state(self):
        self.dialog.license_panel.refresh_license_info()
        self.assertIsNotNone(self.dialog.license_panel.status_label.text())
        self.assertTrue(len(self.dialog.license_panel.hwid_display.text()) > 0)

if __name__ == "__main__":
    unittest.main()
