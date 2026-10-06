import unittest
from app.core.hardware_id import get_machine_id, format_hwid

class TestHardwareId(unittest.TestCase):
    def test_get_machine_id_format(self):
        hwid = get_machine_id()
        self.assertIsInstance(hwid, str)
        self.assertTrue(hwid.startswith("HP-"))
        parts = hwid.split("-")
        # Formato esperado: HP-XXXX-XXXX-XXXX-XXXX (5 partes)
        self.assertEqual(len(parts), 5)
        for part in parts[1:]:
            self.assertEqual(len(part), 4)
            self.assertTrue(part.isalnum())

    def test_get_machine_id_consistency(self):
        hwid1 = get_machine_id()
        hwid2 = get_machine_id()
        self.assertEqual(hwid1, hwid2)

    def test_format_hwid_custom_seed(self):
        formatted1 = format_hwid("test-seed-123")
        formatted2 = format_hwid("test-seed-123")
        formatted3 = format_hwid("other-seed-456")
        self.assertEqual(formatted1, formatted2)
        self.assertNotEqual(formatted1, formatted3)
        self.assertTrue(formatted1.startswith("HP-"))

if __name__ == "__main__":
    unittest.main()
