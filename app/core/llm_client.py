import json
import subprocess
import time
import socket
import os
import sys
import requests
from pathlib import Path
from typing import Optional
from collections import OrderedDict

from openai import OpenAI

from app.utils.path_utils import resource_path, writable_config_path
from app.core.providers import (
    PROVIDER_GOOGLE,
    PROVIDER_GROQ,
    PROVIDER_LM_STUDIO,
    PROVIDER_LOCAL,
    default_model_for,
    normalize_provider,
    resolve_api_key,
)

_instance = None

class LlmClient:
    def __init__(self):
        self.provider: Optional[str] = None
        self.client = None
        self.model_id: Optional[str] = None
        self._context_text: str = ""
        self._custom_system_prompt: Optional[str] = None
        self._inference_process = None
        self._inference_port = None
        self._local_error: Optional[str] = None
        self._cache: OrderedDict = OrderedDict()
        self._cache_maxsize = 200
        self.reload()

    def _get_config_path(self) -> Path:
        return Path(writable_config_path("config.json"))

    def _resolve_model_path(self, model_id: str) -> Path:
        model_path = Path(model_id)
        if not model_path.is_absolute():
            model_path = Path(resource_path(model_id))
        return model_path

    def _stop_inference_server(self):
        if self._inference_process:
            try:
                self._inference_process.terminate()
                self._inference_process.wait(timeout=5)
            except:
                try:
                    self._inference_process.kill()
                except:
                    pass
            self._inference_process = None
            self._inference_port = None

    def reload(self):
        self._stop_inference_server()
        
        path = self._get_config_path()
        if not path.exists():
            return

        try:
            with open(path, "r", encoding="utf-8") as handle:
                config = json.load(handle)
        except (OSError, json.JSONDecodeError):
            return

        self.provider = normalize_provider(config.get("provider"), default=PROVIDER_LM_STUDIO)
        api_key = resolve_api_key(config, self.provider)
        model_id = config.get("model_id", "").strip() or default_model_for(self.provider)
        self.model_id = model_id or None
        self.client = None

        if self.provider == PROVIDER_LM_STUDIO:
            base_url = config.get("base_url", "http://localhost:1234/v1")
            self.client = OpenAI(base_url=base_url, api_key=api_key or "lm-studio")
        elif self.provider == PROVIDER_GOOGLE:
            try:
                from google import genai
                if not api_key:
                    self.client = None
                else:
                    self.client = genai.Client(api_key=api_key)
            except (ImportError, ValueError):
                self.client = None
        elif self.provider == PROVIDER_GROQ:
            try:
                from groq import Groq
                kwargs = {"api_key": api_key}
                if getattr(sys, 'frozen', False):
                    try:
                        import httpx
                        import certifi
                        kwargs["http_client"] = httpx.Client(
                            verify=certifi.where()
                        )
                    except ImportError:
                        pass
                self.client = Groq(**kwargs)
            except ImportError:
                self.client = None
        elif self.provider == PROVIDER_LOCAL:
            self._start_local_server(model_id)
        else:
            self.client = None

    def _start_local_server(self, model_id: Optional[str]):
        if not model_id:
            return

        self._local_error = None

        model_path = self._resolve_model_path(model_id)
        if not model_path.exists():
            self._local_error = f"No se encuentra el modelo en: {model_path}"
            return

        self._inference_port = 5555
        
        # En PyInstaller, el mismo ejecutable arranca el servidor mediante el flag --inference-server
        if getattr(sys, 'frozen', False):
            cmd = [sys.executable, "--inference-server"]
        else:
            # En desarrollo, usamos el script python
            python_exe = sys.executable
            server_script = Path(__file__).resolve().parent / "inference_server.py"
            cmd = [python_exe, str(server_script)]

        cmd.extend(["--model_path", str(model_path), "--port", str(self._inference_port)])
        
        try:
            self._inference_process = subprocess.Popen(
                cmd,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=subprocess.CREATE_NO_WINDOW if os.name == 'nt' else 0
            )
            
            # Wait for server
            for i in range(45):
                try:
                    resp = requests.get(f"http://127.0.0.1:{self._inference_port}/health", timeout=1)
                    if resp.status_code == 200 and resp.json().get("loaded"):
                        return
                except: pass
                time.sleep(1)
            
            self._local_error = "El servidor local tardó demasiado en responder"
        except Exception as e:
            self._local_error = f"No se pudo iniciar el servidor local: {e}"

    def set_context(self, text: str):
        self._context_text = text

    def clear_context(self):
        self._context_text = ""
        from app.core.micro_rag import get_micro_rag
        get_micro_rag().clear()

    def has_context(self) -> bool:
        from app.core.micro_rag import get_micro_rag
        return bool(self._context_text) or get_micro_rag().has_index

    def set_system_prompt(self, prompt: Optional[str]):
        self._custom_system_prompt = prompt.strip() if prompt else None

    def get_context(self) -> str:
        return self._context_text

    def _get_system_prompt(self) -> str:
        has_ctx = self.has_context()
        if self._custom_system_prompt:
            base = self._custom_system_prompt
            if has_ctx:
                return (
                    f"{base}\n\nUsa el contexto de referencia proporcionado como fuente prioritaria "
                    "para responder con precisión técnica."
                )
            return base

        return (
            "Eres un asistente virtual útil, amigable y que responde en español de forma concisa."
            if not has_ctx
            else "Eres un asistente virtual que responde preguntas en español de forma concisa. Usa el contexto proporcionado como guía para mantener las respuestas relacionadas al tema, pero puedes usar tu propio conocimiento para responder."
        )

    def _build_cache_key(self, system_prompt: str, actual_prompt: str) -> tuple:
        return (self.provider, self.model_id, system_prompt, actual_prompt)

    def _cache_get(self, key: tuple) -> Optional[str]:
        if key in self._cache:
            self._cache.move_to_end(key)
            return self._cache[key]
        return None

    def _cache_set(self, key: tuple, value: str):
        self._cache[key] = value
        self._cache.move_to_end(key)
        while len(self._cache) > self._cache_maxsize:
            self._cache.popitem(last=False)

    def clear_cache(self):
        self._cache.clear()

    @staticmethod
    def _format_history_block(history) -> str:
        """Convierte el historial (lista de mensajes chat o texto) en bloque de prompt."""
        if not history:
            return ""
        if isinstance(history, str):
            return history.strip()
        lines = []
        for message in history:
            if not isinstance(message, dict):
                continue
            content = str(message.get("content", "") or "").strip()
            if not content:
                continue
            label = "Usuario" if message.get("role") == "user" else "Asistente"
            lines.append(f"{label}: {content}")
        if not lines:
            return ""
        return "Historial reciente:\n" + "\n".join(lines)

    def _build_prompt(self, prompt: str, history=None) -> str:
        from app.core.micro_rag import get_micro_rag
        rag = get_micro_rag()

        # Para seguimientos cortos ("¿y por qué?") usar también la última
        # pregunta del usuario al consultar el índice RAG.
        query = prompt
        if isinstance(history, (list, tuple)):
            last_user = ""
            for message in reversed(history):
                if (isinstance(message, dict)
                        and message.get("role") == "user"
                        and str(message.get("content", "")).strip()):
                    last_user = str(message.get("content", "")).strip()
                    break
            if last_user:
                query = f"{last_user} {prompt}".strip()

        contexto_a_usar = ""
        if rag.has_index:
            # Recuperar los fragmentos más afines a la pregunta usando BM25
            contexto_a_usar = rag.get_relevant_context(query, max_chars=2500, top_k=4)

        if not contexto_a_usar and self._context_text:
            # Fallback al texto plano si el índice RAG no produjo resultados o no está activo
            contexto_a_usar = self._context_text

        history_block = self._format_history_block(history)
        if history_block or contexto_a_usar:
            parts = []
            if history_block:
                parts.append(history_block)
            if contexto_a_usar:
                parts.append(f"Contexto de referencia:\n{contexto_a_usar}")
            parts.append(f"Pregunta:\n{prompt}")
            return "\n\n".join(parts)
        return prompt

    def ask(self, prompt: str, history=None) -> str:
        system_prompt = self._get_system_prompt()
        actual_prompt = self._build_prompt(prompt, history)
        cache_key = self._build_cache_key(system_prompt, actual_prompt)

        cached = self._cache_get(cache_key)
        if cached is not None:
            return cached

        if self.provider == PROVIDER_LOCAL:
            if not self._inference_port:
                return f"Modo local no disponible: {self._local_error or 'sin inicializar'}"
            try:
                resp = requests.post(
                    f"http://127.0.0.1:{self._inference_port}/ask",
                    json={"prompt": actual_prompt, "system_prompt": system_prompt},
                    timeout=120
                )
                if resp.status_code == 200:
                    result = resp.json().get("response", "")
                    self._cache_set(cache_key, result)
                    return result
                return "El servidor local devolvió un error"
            except Exception as e:
                return f"No se pudo consultar el modelo local: {e}"

        if not self.client or not self.model_id:
            return "La IA no está configurada. Ve a Configurar IA e indica el proveedor y el modelo."

        try:
            if self.provider in (PROVIDER_LM_STUDIO, PROVIDER_GROQ):
                respuesta = self.client.chat.completions.create(
                    model=self.model_id,
                    messages=[
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": actual_prompt},
                    ],
                    temperature=0.7,
                )
                result = respuesta.choices[0].message.content
                self._cache_set(cache_key, result)
                return result
            elif self.provider == PROVIDER_GOOGLE:
                response = self.client.models.generate_content(
                    model=self.model_id,
                    contents=f"{system_prompt}\n\nUsuario: {actual_prompt}",
                )
                result = getattr(response, "text", "")
                self._cache_set(cache_key, result)
                return result
            return "Este proveedor de IA no está soportado."
        except Exception as e:
            return f"No se pudo conectar con el proveedor de IA: {e}"

    def ask_stream(self, prompt: str, history=None):
        system_prompt = self._get_system_prompt()
        actual_prompt = self._build_prompt(prompt, history)
        cache_key = self._build_cache_key(system_prompt, actual_prompt)

        cached = self._cache_get(cache_key)
        if cached is not None:
            yield cached
            return

        if self.provider == PROVIDER_LOCAL:
            if not self._inference_port:
                yield f"Modo local no disponible: {self._local_error or 'sin inicializar'}"
                return
            try:
                resp = requests.post(
                    f"http://127.0.0.1:{self._inference_port}/ask_stream",
                    json={"prompt": actual_prompt, "system_prompt": system_prompt},
                    stream=True,
                    timeout=120
                )
                full_response = []
                for line in resp.iter_lines():
                    if line:
                        line = line.decode('utf-8')
                        if line.startswith('data: '):
                            data = json.loads(line[6:])
                            if 'error' in data:
                                yield data['error']
                                return
                            token = data.get('token', '')
                            if token:
                                full_response.append(token)
                                yield token
                if full_response:
                    self._cache_set(cache_key, ''.join(full_response))
            except Exception as e:
                yield f"No se pudo consultar el modelo local: {e}"
            return

        if not self.client or not self.model_id:
            yield "La IA no está configurada. Ve a Configurar IA e indica el proveedor y el modelo."
            return

        try:
            if self.provider in (PROVIDER_LM_STUDIO, PROVIDER_GROQ):
                stream = self.client.chat.completions.create(
                    model=self.model_id,
                    messages=[
                        {"role": "system", "content": system_prompt},
                        {"role": "user", "content": actual_prompt},
                    ],
                    temperature=0.7,
                    stream=True,
                )
                full_response = []
                for chunk in stream:
                    content = chunk.choices[0].delta.content or ""
                    if content:
                        full_response.append(content)
                        yield content
                if full_response:
                    self._cache_set(cache_key, ''.join(full_response))
            elif self.provider == PROVIDER_GOOGLE:
                stream = self.client.models.generate_content_stream(
                    model=self.model_id,
                    contents=f"{system_prompt}\n\nUsuario: {actual_prompt}",
                )
                full_response = []
                for chunk in stream:
                    text = getattr(chunk, "text", "")
                    if text:
                        full_response.append(text)
                        yield text
                if full_response:
                    self._cache_set(cache_key, ''.join(full_response))
            else:
                yield "Este proveedor no admite respuestas en vivo."
        except Exception as e:
            yield f"No se pudo conectar con el proveedor de IA: {e}"

    def __del__(self):
        self._stop_inference_server()

def get_llm_client():
    global _instance
    if _instance is None:
        try:
            _instance = LlmClient()
        except Exception:
            _instance = LlmClient.__new__(LlmClient)
            _instance.provider = None
            _instance.client = None
            _instance.model_id = None
            _instance._context_text = ""
            _instance._inference_process = None
            _instance._inference_port = None
            _instance._local_error = "No se pudo inicializar la IA"
            _instance._cache = OrderedDict()
            _instance._cache_maxsize = 200
    return _instance
