import threading
import time
import unittest
from types import SimpleNamespace

from app.core.assistant_controller import AssistantController
from app.core.prompt_utils import extract_latest_utterance


class TestExtractLatestUtterance(unittest.TestCase):
    def test_returns_last_user_line(self):
        text = "YO: hola\nSISTEMA: ruido de fondo\nYO: ¿qué es un árbol binario?"
        self.assertEqual(
            extract_latest_utterance(text), "¿qué es un árbol binario?"
        )

    def test_prefers_last_user_line_over_later_system_line(self):
        text = "YO: primera pregunta\nYO: segunda pregunta\nSISTEMA: música"
        self.assertEqual(extract_latest_utterance(text), "segunda pregunta")

    def test_falls_back_to_last_system_line_when_no_user_lines(self):
        text = "SISTEMA: primera frase\nSISTEMA: segunda frase"
        self.assertEqual(extract_latest_utterance(text), "segunda frase")

    def test_keeps_manual_text_without_prefixes(self):
        text = "¿Qué es la entropía?\nExplica con un ejemplo."
        self.assertEqual(extract_latest_utterance(text), text)

    def test_strips_single_prefixed_line(self):
        self.assertEqual(extract_latest_utterance("YO:  hola  "), "hola")

    def test_empty_text(self):
        self.assertEqual(extract_latest_utterance("   "), "")


class TestAssistantSendsLatestUtterance(unittest.TestCase):
    def test_send_buffer_to_llm_uses_last_user_utterance(self):
        calls = []
        done = []

        class FakeLLM:
            def ask(self, prompt):
                calls.append(prompt)
                return "respuesta"

        assistant = AssistantController.__new__(AssistantController)
        assistant._llm_busy = False
        assistant.llm = FakeLLM()
        assistant._on_status_callback = lambda msg: None
        assistant._on_llm_busy_callback = None
        assistant._on_llm_chunk_callback = None
        assistant._on_llm_callback = lambda resp: done.append(resp)
        assistant._llm_cancel_event = threading.Event()

        assistant.send_buffer_to_llm("YO: pregunta vieja\nYO: pregunta nueva")
        for _ in range(100):
            if done:
                break
            time.sleep(0.01)

        self.assertEqual(calls, ["pregunta nueva"])
        self.assertEqual(done, ["respuesta"])


if __name__ == "__main__":
    unittest.main()
