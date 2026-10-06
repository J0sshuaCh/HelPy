import sys
import unittest
from datetime import date, timedelta
from pathlib import Path

from PyQt5.QtWidgets import QApplication
from PyQt5.QtCore import QTimer

from app.core.hardware_id import get_machine_id
from app.core.license_manager import license_manager, create_license_token
from app.ui.activation_dialog import ActivationDialog
from cryptography.hazmat.primitives import serialization

app = QApplication.instance() or QApplication(sys.argv)

class TestActivationDialog(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        key_path = Path("keys/helpy_private_key.pem")
        cls.private_key = serialization.load_pem_private_key(
            key_path.read_bytes(),
            password=None
        )
        cls.hwid = get_machine_id()

    def setUp(self):
        # Limpiar cualquier licencia previa antes de cada prueba
        license_manager.remove_license()

    def tearDown(self):
        license_manager.remove_license()

    def test_dialog_instantiation_and_hwid(self):
        dialog = ActivationDialog()
        self.assertIsNotNone(dialog)
        self.assertEqual(dialog.hwid_display.text(), self.hwid)

    def test_invalid_key_shows_error(self):
        dialog = ActivationDialog()
        dialog.show()
        dialog.key_input.setPlainText("HELPY-INVALID-KEY-12345")
        dialog._on_activate_clicked()
        self.assertTrue(dialog.status_msg.isVisible())
        self.assertIn("✕", dialog.status_msg.text())
        self.assertIsNone(dialog.activated_payload)

    def test_valid_key_accepts(self):
        dialog = ActivationDialog()
        dialog.show()
        future_date = (date.today() + timedelta(days=30)).isoformat()
        token = create_license_token(
            self.private_key,
            user_name="Usuario UI Test",
            hwid=self.hwid,
            expiry=future_date,
            plan="pro"
        )
        dialog.key_input.setPlainText(token)
        dialog._on_activate_clicked()
        self.assertTrue(dialog.status_msg.isVisible())
        self.assertIn("✓", dialog.status_msg.text())
        self.assertIsNotNone(dialog.activated_payload)
        self.assertEqual(dialog.activated_payload["user"], "Usuario UI Test")
        # Verificar que se guardó en el archivo
        is_stored_valid, _, _ = license_manager.load_stored_license()
        self.assertTrue(is_stored_valid)

if __name__ == "__main__":
    unittest.main()
