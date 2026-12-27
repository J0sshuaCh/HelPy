import threading
import time
import unittest
from unittest.mock import MagicMock, patch

from app.core.assistant_controller import AssistantController
from app.core.conversation_memory import ConversationMemory
from app.core.llm_client import LlmClient


class TestConversationMemory(unittest.TestCase):
    def test_keeps_only_last_exchange(self):
        mem = ConversationMemory(max_exchanges=1)
        mem.add_exchange("pregunta 1", "respuesta 1")
        mem.add_exchange("pregunta 2", "respuesta 2")
        messages = mem.as_messages()
        self.assertEqual(len(messages), 2)
        self.assertEqual(messages[0], {"role": "user", "content": "pregunta 2"})
        self.assertEqual(messages[1], {"role": "assistant", "content": "respuesta 2"})

    def test_truncates_long_content(self):
        mem = ConversationMemory(max_user_chars=10, max_assistant_chars=13)
        mem.add_exchange("una pregunta muy muy larga", "una respuesta bastante larga")
        messages = mem.as_messages()
        self.assertEqual(messages[0]["content"], "una pregun")
        self.assertEqual(messages[1]["content"], "una respuesta")

    def test_ignores_empty_exchanges(self):
        mem = ConversationMemory()
        mem.add_exchange("", "respuesta")
        mem.add_exchange("pregunta", "   ")
        self.assertTrue(mem.is_empty())

    def test_format_for_prompt(self):
        mem = ConversationMemory()
        mem.add_exchange("¿Qué es X?", "X es una cosa.")
        text = mem.format_for_prompt()
        self.assertIn("Historial reciente:", text)
        self.assertIn("Usuario: ¿Qué es X?", text)
        self.assertIn("Asistente: X es una cosa.", text)

    def test_clear(self):
        mem = ConversationMemory()
        mem.add_exchange("p", "r")
        mem.clear()
        self.assertTrue(mem.is_empty())
        self.assertEqual(mem.as_messages(), [])
        self.assertEqual(mem.format_for_prompt(), "")


class TestAssistantConversationHistory(unittest.TestCase):
    @staticmethod
    def _assistant_with_llm(fake_llm):
        assistant = AssistantController.__new__(AssistantController)
        assistant._llm_busy = False
        assistant.llm = fake_llm
        assistant._on_status_callback = lambda msg: None
        assistant._on_llm_busy_callback = None
        assistant._on_llm_chunk_callback = None
        assistant._llm_cancel_event = threading.Event()
        assistant.history = ConversationMemory(max_exchanges=1)
        assistant._llm_signature = None
        return assistant

    def _run_send(self, assistant, prompt, done):
        done.clear()
        assistant._on_llm_callback = lambda resp: done.append(resp)
        assistant.send_buffer_to_llm(prompt)
        for _ in range(100):
            if done and not assistant._llm_busy:
                break
            time.sleep(0.01)

    def test_followup_receives_previous_exchange(self):
        calls = []
        done = []

        class FakeLLM:
            def ask(self, prompt, history=None):
                calls.append((prompt, history))
                return f"respuesta a {prompt}"

        assistant = self._assistant_with_llm(FakeLLM())
        self._run_send(assistant, "¿Qué es un árbol binario?", done)
        self._run_send(assistant, "¿Y por qué se usa?", done)

        self.assertEqual(calls[0], ("¿Qué es un árbol binario?", None))
        prompt2, history2 = calls[1]
        self.assertEqual(prompt2, "¿Y por qué se usa?")
        self.assertEqual(history2, [
            {"role": "user", "content": "¿Qué es un árbol binario?"},
            {"role": "assistant", "content": "respuesta a ¿Qué es un árbol binario?"},
        ])

    def test_error_response_not_stored_and_cancel_not_stored(self):
        done = []

        class ErrorLLM:
            def ask(self, prompt, history=None):
                return "No se pudo conectar con el proveedor de IA: timeout"

        assistant = self._assistant_with_llm(ErrorLLM())
        self._run_send(assistant, "pregunta", done)
        self.assertTrue(assistant.history.is_empty())

        holder = {}

        class CancelLLM:
            def ask(self, prompt, history=None):
                holder["assistant"]._llm_cancel_event.set()
                return "respuesta"

        assistant = self._assistant_with_llm(CancelLLM())
        holder["assistant"] = assistant
        self._run_send(assistant, "pregunta", done)
        self.assertTrue(assistant.history.is_empty())

    def test_clear_conversation_history(self):
        class FakeLLM:
            def ask(self, prompt, history=None):
                return "respuesta"

        assistant = self._assistant_with_llm(FakeLLM())
        done = []
        self._run_send(assistant, "pregunta", done)
        self.assertFalse(assistant.history.is_empty())
        assistant.clear_conversation_history()
        self.assertTrue(assistant.history.is_empty())


class TestLlmClientHistoryPrompt(unittest.TestCase):
    def _client(self):
        client = LlmClient.__new__(LlmClient)
        client._context_text = ""
        client._custom_system_prompt = None
        client._inference_process = None
        client._inference_port = None
        return client

    def test_build_prompt_includes_history_block(self):
        history = [
            {"role": "user", "content": "¿Qué es X?"},
            {"role": "assistant", "content": "X es una cosa."},
        ]
        with patch("app.core.micro_rag.get_micro_rag") as mock_get_rag:
            mock_get_rag.return_value.has_index = False
            prompt = self._client()._build_prompt("¿Y por qué?", history)
        self.assertIn("Historial reciente:", prompt)
        self.assertIn("Usuario: ¿Qué es X?", prompt)
        self.assertIn("Asistente: X es una cosa.", prompt)
        self.assertTrue(prompt.endswith("Pregunta:\n¿Y por qué?"))

    def test_rag_query_uses_previous_user_question_for_followup(self):
        history = [
            {"role": "user", "content": "¿Qué es TCP?"},
            {"role": "assistant", "content": "Protocolo de transporte."},
        ]
        fake_rag = MagicMock()
        fake_rag.has_index = True
        fake_rag.get_relevant_context.return_value = "fragmento"
        with patch("app.core.micro_rag.get_micro_rag", return_value=fake_rag):
            prompt = self._client()._build_prompt("¿Y por qué?", history)
        query = fake_rag.get_relevant_context.call_args[0][0]
        self.assertIn("¿Qué es TCP?", query)
        self.assertIn("¿Y por qué?", query)
        self.assertIn("Contexto de referencia:\nfragmento", prompt)


if __name__ == "__main__":
    unittest.main()
