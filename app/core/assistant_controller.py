import threading
from typing import Optional, Callable

from app.utils.dual_channel_transcriber import DualChannelTranscriber
from app.core.conversation_memory import ConversationMemory
from app.core.llm_client import get_llm_client
from app.core.prompt_utils import extract_latest_utterance
from app.utils.logger import get_logger

logger = get_logger(__name__)


class AssistantController:
    def __init__(
        self,
        stt_language: str = "es-ES",
        stt_provider: str = "google",
        whisper_model: str = "tiny",
        stt_api_key: str = "",
        capture_mode: str = "both",
        mic_mode: str = "auto",
        mic_energy_threshold: int = 150,
        mic_dynamic: bool = True,
        mic_adjust_duration: float = 0.8,
        mic_device_index: Optional[int] = None,
        system_device_index: Optional[int] = None,
    ):
        self.transcriber = DualChannelTranscriber(
            language=stt_language,
            stt_provider=stt_provider,
            whisper_model=whisper_model,
            stt_api_key=stt_api_key,
            mic_device_index=mic_device_index,
            system_device_index=system_device_index,
            capture_mode=capture_mode,
            mic_mode=mic_mode,
            mic_energy_threshold=mic_energy_threshold,
            mic_dynamic=mic_dynamic,
            mic_adjust_duration=mic_adjust_duration,
            on_text=self._handle_text,
            on_audio_level=self._handle_audio_level,
        )
        self._on_result_callback: Optional[Callable[[str], None]] = None
        self._on_status_callback: Optional[Callable[[str], None]] = None
        self._on_llm_callback: Optional[Callable[[str], None]] = None
        self._on_llm_chunk_callback: Optional[Callable[[str], None]] = None
        self._on_llm_error_callback: Optional[Callable[[str], None]] = None
        self._on_audio_level_callback: Optional[Callable[[float], None]] = None
        self._on_llm_busy_callback: Optional[Callable[[bool], None]] = None
        self._llm_cancel_event = threading.Event()
        self._llm_busy = False
        self.history = ConversationMemory(max_exchanges=1)
        self._llm_signature = None
        try:
            self.llm = get_llm_client()
        except Exception:
            logger.exception("Error al iniciar la IA")
            self.llm = None
            self._emit_status("No se pudo iniciar la IA. Revisa la configuración del proveedor.")

    def on_result(self, callback: Callable[[str], None]):
        self._on_result_callback = callback

    def on_status(self, callback: Callable[[str], None]):
        self._on_status_callback = callback

    def on_llm_result(self, callback: Callable[[str], None]):
        self._on_llm_callback = callback

    def on_llm_chunk(self, callback: Callable[[str], None]):
        self._on_llm_chunk_callback = callback

    def on_llm_error(self, callback: Callable[[str], None]):
        self._on_llm_error_callback = callback

    def on_audio_level(self, callback: Callable[[float], None]):
        self._on_audio_level_callback = callback

    def on_llm_busy(self, callback: Callable[[bool], None]):
        self._on_llm_busy_callback = callback

    def is_llm_busy(self) -> bool:
        return self._llm_busy

    def cancel_llm(self):
        self._llm_cancel_event.set()
        self._emit_status("Envío cancelado")

    def _handle_audio_level(self, level: float):
        if self._on_audio_level_callback:
            self._on_audio_level_callback(level)

    def _emit_status(self, msg: str):
        if self._on_status_callback:
            self._on_status_callback(msg)
        logger.info("Estado: %s", msg)

    def start_recording(self):
        started, warnings = self.transcriber.start()
        if started:
            self._emit_status("Escuchando...")
        else:
            self._emit_status("No se pudo iniciar la grabación. Comprueba los dispositivos de audio.")
        for warning in warnings:
            self._emit_status(warning)
        return started, warnings

    def stop_recording_and_transcribe(self):
        self._emit_status("Procesando audio...")
        self.transcriber.stop()

        text = self.transcriber.get_buffer_text(clear=True)
        if text:
            self._emit_status("Transcripción completada")
            if self._on_result_callback:
                self._on_result_callback(text)
        else:
            self._emit_status("No se pudo transcribir el audio. Inténtalo de nuevo.")

    def send_buffer_to_llm(self, text: Optional[str] = None):
        if self._llm_busy:
            self._emit_status("Envío en curso. Espera a que termine.")
            return
        if not self.llm:
            self._emit_status("No se pudo usar la IA. Revisa la configuración.")
            return

        if text is None:
            text = self.transcriber.get_buffer_text(clear=False)
        else:
            text = text.strip()
        if not text:
            self._emit_status("No hay texto que enviar. Graba o escribe algo primero.")
            return
        # Enviar solo la última intervención del usuario a partir de la
        # transcripción acumulada, para no responder sobre toda la sesión.
        text = extract_latest_utterance(text)
        if not text:
            self._emit_status("No hay texto que enviar. Graba o escribe algo primero.")
            return

        self._emit_status("Enviando a la IA...")
        self._llm_busy = True
        self._llm_cancel_event.clear()
        if self._on_llm_busy_callback:
            self._on_llm_busy_callback(True)

        if self._on_llm_chunk_callback:
            self._on_llm_chunk_callback("")  # signal to clear text

        # Recuperar historial corto y limpiarlo si cambió proveedor/modelo/preset
        history_mem = getattr(self, "history", None)
        if history_mem is None:
            history_mem = ConversationMemory(max_exchanges=1)
            self.history = history_mem
        signature = (
            getattr(self.llm, "provider", None),
            getattr(self.llm, "model_id", None),
            getattr(self.llm, "_custom_system_prompt", None),
        )
        last_signature = getattr(self, "_llm_signature", None)
        if last_signature is not None and signature != last_signature:
            history_mem.clear()
        self._llm_signature = signature
        history_messages = history_mem.as_messages()

        def _process_llm():
            try:
                if hasattr(self.llm, 'ask_stream'):
                    full_response = []
                    if history_messages:
                        stream = self.llm.ask_stream(text, history=history_messages)
                    else:
                        stream = self.llm.ask_stream(text)
                    for chunk in stream:
                        if self._llm_cancel_event.is_set():
                            break
                        if chunk:
                            full_response.append(chunk)
                            if self._on_llm_chunk_callback:
                                self._on_llm_chunk_callback(chunk)
                    respuesta = ''.join(full_response)
                else:
                    if history_messages:
                        respuesta = self.llm.ask(text, history=history_messages)
                    else:
                        respuesta = self.llm.ask(text)
                    if respuesta and self._on_llm_chunk_callback:
                        self._on_llm_chunk_callback(respuesta)

                if self._llm_cancel_event.is_set():
                    if self._on_llm_callback:
                        self._on_llm_callback("")
                    return
                if respuesta and not self._is_error_response(respuesta):
                    history_mem.add_exchange(text, respuesta)
                if self._on_llm_callback:
                    self._on_llm_callback(respuesta)
                self._emit_status("Respuesta de la IA lista")
            except Exception:
                logger.exception("Error al consultar la IA")
                error_msg = (
                    "No se pudo obtener la respuesta de la IA. "
                    "Revisa la conexión y la configuración del proveedor."
                )
                self._emit_status("Sin respuesta de la IA")
                if self._on_llm_error_callback:
                    self._on_llm_error_callback(error_msg)
            finally:
                self._llm_busy = False
                if self._on_llm_busy_callback:
                    self._on_llm_busy_callback(False)

        threading.Thread(target=_process_llm, daemon=True).start()

    @staticmethod
    def _is_error_response(text: str) -> bool:
        stripped = (text or "").strip()
        error_prefixes = (
            "No se pudo conectar con el proveedor",
            "No se pudo consultar el modelo local",
            "La IA no está configurada",
            "Modo local no disponible",
            "Este proveedor",
            "El servidor local devolvió un error",
        )
        return stripped.startswith(error_prefixes)

    def clear_conversation_history(self):
        """Olvida el historial corto para que la próxima pregunta no use contexto previo."""
        history_mem = getattr(self, "history", None)
        if history_mem is not None:
            history_mem.clear()
        self._llm_signature = None

    def cleanup(self):
        self.transcriber.stop()
        if hasattr(self, "llm") and self.llm:
            try:
                self.llm._stop_inference_server()
            except Exception:
                pass

    def _handle_text(self, origin: str, text: str):
        if self._on_result_callback:
            buffer_text = self.transcriber.get_buffer_text(clear=False)
            self._on_result_callback(buffer_text or f"{origin}: {text}")

    def set_devices(self, mic_device_index: Optional[int], system_device_index: Optional[int]):
        self.transcriber.set_devices(mic_device_index, system_device_index)

    def set_stt_settings(self, provider: str, model_size: str, api_key: Optional[str] = None):
        new_key = self.transcriber.stt_api_key if api_key is None else (api_key or "").strip()
        key_changed = provider == "groq" and new_key != self.transcriber.stt_api_key
        if (self.transcriber.stt_provider == provider
                and self.transcriber.whisper_model_size == model_size
                and not key_changed):
            return True, self.transcriber._running
            
        was_running = self.transcriber._running
        if was_running:
            self.transcriber.stop()
            
        self.transcriber.stt_provider = provider
        if self.transcriber.whisper_model_size != model_size:
            self.transcriber._whisper_model = None
        self.transcriber.whisper_model_size = model_size
        if api_key is not None:
            self.transcriber.set_stt_api_key(new_key)
        
        if was_running:
            started, warnings = self.start_recording()
            return started, was_running
        return True, False

    def set_capture_mode(self, capture_mode: str):
        started, warnings, was_running = self.transcriber.set_capture_mode(capture_mode)
        if was_running:
            if started:
                self._emit_status("Modo de captura actualizado")
            else:
                self._emit_status("No se pudo iniciar la captura seleccionada. Revisa los dispositivos.")
        for warning in warnings:
            self._emit_status(warning)
        return started, was_running

    def set_mic_settings(
        self,
        mic_mode: str,
        mic_energy_threshold: int,
        mic_dynamic: bool,
        mic_adjust_duration: float,
    ):
        self.transcriber.set_mic_settings(
            mic_mode=mic_mode,
            mic_energy_threshold=mic_energy_threshold,
            mic_dynamic=mic_dynamic,
            mic_adjust_duration=mic_adjust_duration,
        )

    def supports_system_loopback(self) -> bool:
        return self.transcriber.supports_system_loopback()
