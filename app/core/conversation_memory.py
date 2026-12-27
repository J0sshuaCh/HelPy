"""Memoria corta de conversación (último par pregunta/respuesta)."""
import threading
from typing import Dict, List


class ConversationMemory:
    """Guarda en RAM los últimos intercambios para dar contexto a seguimientos.

    Por defecto conserva 1 par pregunta/respuesta con recortes de caracteres
    para mantener el prompt ligero y compatible con modelos locales.
    """

    def __init__(
        self,
        max_exchanges: int = 1,
        max_user_chars: int = 350,
        max_assistant_chars: int = 550,
    ):
        self.max_exchanges = max(1, int(max_exchanges))
        self.max_user_chars = max(1, int(max_user_chars))
        self.max_assistant_chars = max(1, int(max_assistant_chars))
        self._exchanges: List[Dict[str, str]] = []
        self._lock = threading.Lock()

    @staticmethod
    def _truncate(text: str, limit: int) -> str:
        text = (text or "").strip()
        if len(text) <= limit:
            return text
        return text[:limit].rstrip()

    def add_exchange(self, user: str, assistant: str):
        user_clean = self._truncate(user, self.max_user_chars)
        assistant_clean = self._truncate(assistant, self.max_assistant_chars)
        if not user_clean or not assistant_clean:
            return
        with self._lock:
            self._exchanges.append({"user": user_clean, "assistant": assistant_clean})
            self._exchanges = self._exchanges[-self.max_exchanges:]

    def clear(self):
        with self._lock:
            self._exchanges.clear()

    def is_empty(self) -> bool:
        with self._lock:
            return not self._exchanges

    def as_messages(self) -> List[Dict[str, str]]:
        """Devuelve el historial como mensajes chat (user/assistant)."""
        with self._lock:
            messages: List[Dict[str, str]] = []
            for exchange in self._exchanges:
                messages.append({"role": "user", "content": exchange["user"]})
                messages.append({"role": "assistant", "content": exchange["assistant"]})
            return messages

    def format_for_prompt(self) -> str:
        """Formatea el historial como bloque de texto para el prompt."""
        messages = self.as_messages()
        if not messages:
            return ""
        lines = []
        for message in messages:
            label = "Usuario" if message["role"] == "user" else "Asistente"
            lines.append(f"{label}: {message['content']}")
        return "Historial reciente:\n" + "\n".join(lines)
