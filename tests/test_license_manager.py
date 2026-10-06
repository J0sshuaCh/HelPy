import os
import unittest
from datetime import date, timedelta
from pathlib import Path
from cryptography.hazmat.primitives.asymmetric import ed25519
from cryptography.hazmat.primitives import serialization

from app.core.license_manager import LicenseManager, create_license_token
from app.core.hardware_id import get_machine_id

class TestLicenseManager(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Cargar la clave privada de prueba para emitir tokens
        key_path = Path("keys/helpy_private_key.pem")
        if not key_path.exists():
            cls.private_key = ed25519.Ed25519PrivateKey.generate()
        else:
            cls.private_key = serialization.load_pem_private_key(
                key_path.read_bytes(),
                password=None
            )
        # La clave pública correspondiente
        cls.public_key = cls.private_key.public_key()
        cls.current_hwid = get_machine_id()

    def setUp(self):
        self.manager = LicenseManager(public_key=self.public_key)

    def test_valid_license(self):
        future_date = (date.today() + timedelta(days=30)).isoformat()
        token = create_license_token(
            self.private_key,
            user_name="Usuario Valido",
            hwid=self.current_hwid,
            expiry=future_date,
            plan="pro"
        )
        is_valid, msg, payload = self.manager.validate_license_string(token, current_hwid=self.current_hwid)
        self.assertTrue(is_valid, f"Debería ser válida: {msg}")
        self.assertEqual(payload["user"], "Usuario Valido")
        self.assertEqual(payload["hwid"], self.current_hwid)
        self.assertGreater(payload["days_remaining"], 0)

    def test_lifetime_license(self):
        token = create_license_token(
            self.private_key,
            user_name="Usuario Vitalicio",
            hwid=self.current_hwid,
            expiry="never",
            plan="lifetime"
        )
        is_valid, msg, payload = self.manager.validate_license_string(token, current_hwid=self.current_hwid)
        self.assertTrue(is_valid)
        self.assertEqual(payload["expiry"], "never")
        self.assertEqual(payload["days_remaining"], -1)

    def test_expired_license(self):
        past_date = (date.today() - timedelta(days=5)).isoformat()
        token = create_license_token(
            self.private_key,
            user_name="Usuario Expirado",
            hwid=self.current_hwid,
            expiry=past_date,
            plan="pro"
        )
        is_valid, msg, payload = self.manager.validate_license_string(token, current_hwid=self.current_hwid)
        self.assertFalse(is_valid)
        self.assertIn("expir", msg.lower())

    def test_mismatched_hwid(self):
        other_hwid = "HP-9999-8888-7777-6666"
        future_date = (date.today() + timedelta(days=30)).isoformat()
        token = create_license_token(
            self.private_key,
            user_name="Usuario Otra PC",
            hwid=other_hwid,
            expiry=future_date,
            plan="pro"
        )
        is_valid, msg, payload = self.manager.validate_license_string(token, current_hwid=self.current_hwid)
        self.assertFalse(is_valid)
        self.assertIn("equipo", msg.lower())

    def test_wildcard_hwid_allows_any_machine(self):
        future_date = (date.today() + timedelta(days=30)).isoformat()
        token = create_license_token(
            self.private_key,
            user_name="Usuario Libre",
            hwid="*",
            expiry=future_date,
            plan="pro"
        )
        is_valid, msg, payload = self.manager.validate_license_string(token, current_hwid=self.current_hwid)
        self.assertTrue(is_valid)

    def test_tampered_token_fails(self):
        future_date = (date.today() + timedelta(days=30)).isoformat()
        token = create_license_token(
            self.private_key,
            user_name="Hacker",
            hwid=self.current_hwid,
            expiry=future_date,
            plan="pro"
        )
        # Modificar un caracter del token
        tampered = token[:-2] + ("X" if token[-2] != "X" else "Y") + token[-1]
        is_valid, msg, payload = self.manager.validate_license_string(tampered, current_hwid=self.current_hwid)
        self.assertFalse(is_valid)
        self.assertIn("inválid", msg.lower())

if __name__ == "__main__":
    unittest.main()
