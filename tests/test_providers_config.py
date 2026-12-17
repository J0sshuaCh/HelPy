import json
import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from app.core.providers import (
    DEFAULT_LOCAL_MODEL,
    DEFAULT_MODELS,
    LOCAL_MODEL_CATALOG,
    PROVIDER_GOOGLE,
    PROVIDER_GROQ,
    PROVIDER_LM_STUDIO,
    PROVIDER_LOCAL,
    default_model_for,
    get_local_model,
    normalize_provider,
    resolve_api_key,
    resolve_groq_stt_key,
)
from app.core.llm_client import LlmClient
from app.utils.dual_channel_transcriber import DualChannelTranscriber


class TestProviderCanonicalization(unittest.TestCase):
    def test_normalize_aliases(self):
        self.assertEqual(normalize_provider("google"), PROVIDER_GOOGLE)
        self.assertEqual(normalize_provider("Google"), PROVIDER_GOOGLE)
        self.assertEqual(normalize_provider("groq"), PROVIDER_GROQ)
        self.assertEqual(normalize_provider("lm_studio"), PROVIDER_LM_STUDIO)
        self.assertEqual(normalize_provider("LM Studio"), PROVIDER_LM_STUDIO)
        self.assertEqual(normalize_provider("local"), PROVIDER_LOCAL)
        self.assertEqual(normalize_provider("Local (llama.cpp)"), PROVIDER_LOCAL)

    def test_defaults_are_updated_free_models(self):
        self.assertEqual(default_model_for("google"), "gemini-3.5-flash-lite")
        self.assertEqual(default_model_for("groq"), "openai/gpt-oss-120b")
        # Los defaults gratuitos no deben ser modelos de pago
        for model in DEFAULT_MODELS.values():
            self.assertNotIn("carbon", model)
            self.assertNotIn("neon", model)


class TestApiKeyResolution(unittest.TestCase):
    def test_config_key_preferred(self):
        env = {"GOOGLE_API_KEY": "from-env"}
        with patch.dict(os.environ, env, clear=False):
            self.assertEqual(resolve_api_key({"api_key": "from-config"}, "Google"), "from-config")
            self.assertEqual(resolve_api_key({"api_key": ""}, "Google"), "from-env")

    def test_groq_stt_key_fallbacks(self):
        with patch.dict(os.environ, {"GROQ_API_KEY": "env-key"}, clear=False):
            self.assertEqual(
                resolve_groq_stt_key({"groq_api_key": "stt-key"}), "stt-key"
            )
            self.assertEqual(
                resolve_groq_stt_key({"provider": "Groq", "api_key": "llm-key"}), "llm-key"
            )
            self.assertEqual(
                resolve_groq_stt_key({"provider": "Google", "api_key": "google-key"}), "env-key"
            )


class TestLlmClientReload(unittest.TestCase):
    def test_lowercase_provider_config_is_normalized(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg_path = Path(tmp) / "config.json"
            cfg_path.write_text(json.dumps({
                "provider": "local",
                "api_key": "",
                "model_id": "modelo-inexistente.gguf",
            }), encoding="utf-8")
            with patch.object(LlmClient, "_get_config_path", return_value=cfg_path):
                client = LlmClient()
            self.assertEqual(client.provider, PROVIDER_LOCAL)
            self.assertIsNone(client.client)
            self.assertIn("No se encuentra el modelo", client._local_error or "")

    def test_cloud_provider_empty_model_uses_default(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg_path = Path(tmp) / "config.json"
            cfg_path.write_text(json.dumps({
                "provider": "google",
                "api_key": "fake-key-for-init",
                "model_id": "",
            }), encoding="utf-8")
            with patch.object(LlmClient, "_get_config_path", return_value=cfg_path):
                with patch("google.genai.Client") as mock_client:
                    mock_client.return_value = object()
                    client = LlmClient()
            self.assertEqual(client.provider, PROVIDER_GOOGLE)
            self.assertEqual(client.model_id, "gemini-3.5-flash-lite")


class TestLocalCatalog(unittest.TestCase):
    def test_default_is_lightweight_gemma_3_1b(self):
        self.assertEqual(DEFAULT_LOCAL_MODEL["id"], "gemma-3-1b-it")
        self.assertIn("769", DEFAULT_LOCAL_MODEL["size"])

    def test_optional_models_are_explicit_and_light_or_flagged(self):
        ids = [m["id"] for m in LOCAL_MODEL_CATALOG]
        self.assertIn("gemma-3-270m-it", ids)
        self.assertIn("gemma-4-e2b-it", ids)
        # El default sigue siendo el primero del catálogo
        self.assertEqual(get_local_model("desconocido")["id"], "gemma-3-1b-it")


class TestTranscriberGroqAndLanguage(unittest.TestCase):
    def test_whisper_language_strips_region(self):
        t = DualChannelTranscriber(language="es-ES")
        self.assertEqual(t._whisper_language(), "es")
        t2 = DualChannelTranscriber(language="en-US")
        self.assertEqual(t2._whisper_language(), "en")

    def test_transcribe_groq_builds_wav_and_uses_turbo(self):
        captured = {}

        class FakeTranscriptions:
            def create(self, **kwargs):
                captured.update(kwargs)
                return SimpleNamespace(text=" hola mundo ")

        fake_client = SimpleNamespace(
            audio=SimpleNamespace(transcriptions=FakeTranscriptions())
        )
        t = DualChannelTranscriber(
            language="es-ES", stt_provider="groq", stt_api_key="gsk_test"
        )
        with patch.object(t, "_get_groq_client", return_value=fake_client):
            pcm = b"\x00\x00" * 1600  # 0.1s a 16kHz int16
            text = t._transcribe_groq(pcm, 16000)
        self.assertEqual(text, "hola mundo")
        self.assertEqual(captured["model"], "whisper-large-v3-turbo")
        self.assertEqual(captured["language"], "es")
        filename, wav_bytes = captured["file"]
        self.assertEqual(filename, "audio.wav")
        self.assertTrue(wav_bytes.startswith(b"RIFF"))

    def test_groq_requires_api_key(self):
        t = DualChannelTranscriber(language="es-ES", stt_provider="groq")
        t.set_stt_api_key("")
        with patch.dict(os.environ, {"GROQ_API_KEY": ""}, clear=False):
            with self.assertRaises(RuntimeError):
                t._get_groq_client()

    def test_stop_waits_for_pending_phrase_flush(self):
        t = DualChannelTranscriber(language="es-ES")
        calls = []
        t._running = True
        t._stop_mic = lambda wait_for_stop=False: calls.append(("mic", wait_for_stop))
        t._stop_sys = lambda wait_for_stop=False: calls.append(("sys", wait_for_stop))
        t.stop()
        self.assertEqual(calls, [("mic", True), ("sys", True)])

    def test_system_audio_chunks_are_short_for_responsiveness(self):
        t = DualChannelTranscriber(language="es-ES")
        self.assertEqual(t.system_chunk_seconds, 3)


if __name__ == "__main__":
    unittest.main()
