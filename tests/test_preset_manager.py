import os
import unittest
import tempfile
import json

from app.core.preset_manager import PresetManager, DEFAULT_PRESETS
from app.core.llm_client import get_llm_client


class TestPresetManager(unittest.TestCase):
    def setUp(self):
        self.tmp_dir = tempfile.TemporaryDirectory()
        self.tmp_file = os.path.join(self.tmp_dir.name, "test_presets.json")
        self.manager = PresetManager(filename=os.path.basename(self.tmp_file))
        # Override config path to use our temporary file
        self.manager._config_path = lambda: self.tmp_file
        self.manager._load()

    def tearDown(self):
        self.tmp_dir.cleanup()

    def test_default_presets_loaded(self):
        presets = self.manager.get_all()
        self.assertGreaterEqual(len(presets), 3)
        names = [p["name"] for p in presets]
        self.assertIn("General", names)
        self.assertTrue(any("Examen" in n for n in names))

    def test_set_and_get_active_preset(self):
        self.manager.set_active_id("default_examen")
        self.assertEqual(self.manager.get_active_id(), "default_examen")
        active = self.manager.get_active()
        self.assertEqual(active["id"], "default_examen")
        self.assertIn("académico", active["system_prompt"].lower())

    def test_create_and_delete_preset(self):
        new_preset = {
            "name": "Mi Clase de Redes",
            "system_prompt": "Responde solo con comandos Cisco y topologías.",
            "document_path": "C:/dummy/redes.md",
            "extra_notes": "IPv6 / OSPF"
        }
        preset_id = self.manager.save_preset(new_preset)
        self.assertIsNotNone(preset_id)

        saved = self.manager.get_by_id(preset_id)
        self.assertIsNotNone(saved)
        self.assertEqual(saved["name"], "Mi Clase de Redes")

        # Eliminar
        deleted = self.manager.delete_preset(preset_id)
        self.assertTrue(deleted)
        self.assertIsNone(self.manager.get_by_id(preset_id))

    def test_llm_client_system_prompt_integration(self):
        llm = get_llm_client()
        custom_prompt = "Eres un asistente ultra técnico de Python."
        llm.set_system_prompt(custom_prompt)
        llm.clear_context()

        # Prompt del sistema debe coincidir con el personalizado
        self.assertEqual(llm._get_system_prompt(), custom_prompt)

        # Con contexto añadido, debe incorporar la indicación de referencia
        llm.set_context("Regla 1: Usar siempre async/await")
        self.assertIn(custom_prompt, llm._get_system_prompt())
        self.assertIn("fuente prioritaria", llm._get_system_prompt())

        # Limpiar
        llm.set_system_prompt(None)
        llm.clear_context()


if __name__ == "__main__":
    unittest.main()
