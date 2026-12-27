"""
Diálogo de onboarding para el primer lanzamiento de HelPy.
5 pasos: Introducción → Configurar IA → Configurar voz → Atajos → ¡Listo!
Incluye formularios funcionales que guardan config.json directamente.
"""
import os
import json
import webbrowser
from PyQt5.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QWidget, QStackedWidget, QComboBox, QLineEdit, QFormLayout,
    QDesktopWidget, QFrame
)
from PyQt5.QtCore import Qt
from PyQt5.QtGui import QFont
from app.ui.shared import get_icon, ui_settings, DragMixin
from app.ui.shared.icons import set_icon_color
from app.ui.themes import PALETAS, obtener_qss, normalizar_tema, apply_combo_popup_style
from app.utils.path_utils import writable_config_path
from app.core.providers import (
    DEFAULT_MODELS,
    PROVIDER_GOOGLE,
    PROVIDER_GROQ,
    PROVIDER_LM_STUDIO,
    PROVIDER_LOCAL,
    normalize_provider,
    resolve_groq_stt_key,
)
from app.ui.overlay_window.hotkeys import HOTKEY_DESCRIPTIONS
from app.ui.shared.hotkeys_display import get_hotkey_display
from app.utils.logger import get_logger

logger = get_logger(__name__)


TOTAL_STEPS = 5
TEMA_POR_DEFECTO = "Slate Minimalist (Clásico)"

LLM_PROVIDERS = {
    "google": "Google Gemini  (gratis, en la nube)",
    "groq": "Groq  (gratis, en la nube)",
    "lm_studio": "LM Studio  (local, sin internet)",
    "local": "llama.cpp  (local, GPU/CPU)",
}
CLOUD_PROVIDERS = {"google", "groq"}

ONBOARDING_KEY_TO_PROVIDER = {
    "google": PROVIDER_GOOGLE,
    "groq": PROVIDER_GROQ,
    "lm_studio": PROVIDER_LM_STUDIO,
    "local": PROVIDER_LOCAL,
}
PROVIDER_TO_ONBOARDING_KEY = {v: k for k, v in ONBOARDING_KEY_TO_PROVIDER.items()}

GOOGLE_AI_STUDIO_URL = "https://aistudio.google.com/apikey"
GROQ_CONSOLE_URL = "https://console.groq.com/keys"
LM_STUDIO_URL = "https://lmstudio.ai/"
HUGGINGFACE_GGUF_URL = "https://huggingface.co/models?search=gguf"

LINK_URLS = {
    "google": GOOGLE_AI_STUDIO_URL,
    "groq": GROQ_CONSOLE_URL,
    "lm_studio": LM_STUDIO_URL,
    "local": HUGGINGFACE_GGUF_URL,
}

SEPARATOR = (
    '<hr style="border: none; border-top: 1px solid %s; margin: 8px 0;">'
)


class OnboardingDialog(DragMixin, QDialog):
    """Diálogo de bienvenida con 5 pasos interactivos."""

    def __init__(self, parent=None):
        super().__init__(None)
        self._overlay_window = parent  # guardado aparte, no como parent Qt
        self.setWindowTitle("Bienvenido a HelPy")
        self.setMinimumSize(520, 400)
        self.setWindowFlags(Qt.Window | Qt.FramelessWindowHint)
        from app.ui.shared.icons import get_color_logo_icon
        self.setWindowIcon(get_color_logo_icon(64))
        self.setObjectName("onboardingDialog")
        self._current_step = 0
        self._tema_actual = normalizar_tema(ui_settings.get("tema", TEMA_POR_DEFECTO))
        self._step_icons = []

        self._load_existing_config()
        self._init_ui()
        self._aplicar_tema()
        self._center_on_screen()

    def _load_existing_config(self):
        config_path = writable_config_path("config.json")
        self._existing_config = {}
        if os.path.exists(config_path):
            try:
                with open(config_path, "r", encoding="utf-8") as f:
                    self._existing_config = json.load(f)
            except (json.JSONDecodeError, OSError):
                pass

    # ------------------------------------------------------------------
    # Tema y posición
    # ------------------------------------------------------------------

    def _aplicar_tema(self):
        theme_data = PALETAS.get(self._tema_actual, PALETAS["Slate Minimalist (Clásico)"])
        set_icon_color(theme_data["texto"])
        self.setStyleSheet(obtener_qss(self._tema_actual))
        if hasattr(self, 'title_label'):
            from app.ui.shared.icons import get_logo_pixmap
            self.title_label.setPixmap(get_logo_pixmap(200, 110))
        for label, icon_name in self._step_icons:
            label.setPixmap(get_icon(icon_name).pixmap(28, 28))
        for combo in self.findChildren(QComboBox):
            apply_combo_popup_style(combo, self._tema_actual)

    def cambiar_tema_interfaz(self, nombre_tema: str):
        self._tema_actual = normalizar_tema(nombre_tema)
        self._aplicar_tema()

    def _center_on_screen(self):
        geom = self.frameGeometry()
        center = QDesktopWidget().availableGeometry().center()
        geom.moveCenter(center)
        self.move(geom.topLeft())

    # ------------------------------------------------------------------
    # UI Principal
    # ------------------------------------------------------------------

    def _init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(22, 14, 22, 12)
        layout.setSpacing(6)

        self.title_label = QLabel(self)
        from app.ui.shared.icons import get_logo_pixmap
        self.title_label.setPixmap(get_logo_pixmap(200, 110))
        self.title_label.setAlignment(Qt.AlignCenter)
        layout.addWidget(self.title_label)

        self.step_indicator = QLabel("", self)
        self.step_indicator.setAlignment(Qt.AlignCenter)
        self.step_indicator.setObjectName("metaLabel")
        layout.addWidget(self.step_indicator)

        self.steps_stack = QStackedWidget(self)
        self.steps_stack.addWidget(self._create_intro())         # 0
        self.steps_stack.addWidget(self._create_llm_config())    # 1
        self.steps_stack.addWidget(self._create_stt_config())    # 2
        self.steps_stack.addWidget(self._create_hotkeys())       # 3
        self.steps_stack.addWidget(self._create_ready())         # 4
        layout.addWidget(self.steps_stack)
        
        # Espacio mínimo entre contenido y botones
        layout.addSpacing(4)

        # Navegación
        nav_layout = QHBoxLayout()
        nav_layout.setSpacing(8)
        nav_layout.addStretch(1)

        self.prev_btn = QPushButton("Atrás", self)
        self.prev_btn.setAccessibleName("Paso anterior")
        self.prev_btn.clicked.connect(self._prev_step)
        self.prev_btn.setVisible(False)
        nav_layout.addWidget(self.prev_btn)

        self.next_btn = QPushButton("Siguiente", self)
        self.next_btn.setAccessibleName("Paso siguiente")
        self.next_btn.clicked.connect(self._next_step)
        nav_layout.addWidget(self.next_btn)

        self.finish_btn = QPushButton("Comenzar", self)
        self.finish_btn.setObjectName("saveButton")
        self.finish_btn.setAccessibleName("Comenzar a usar HelPy")
        self.finish_btn.clicked.connect(self._finish)
        self.finish_btn.setVisible(False)
        nav_layout.addWidget(self.finish_btn)

        layout.addLayout(nav_layout)

        skip_layout = QHBoxLayout()
        skip_layout.addStretch(1)
        self.skip_btn = QPushButton("Saltar guía", self)
        self.skip_btn.setObjectName("linkButton")
        self.skip_btn.setAccessibleName("Saltar guía de bienvenida")
        self.skip_btn.setFlat(True)
        self.skip_btn.clicked.connect(self.accept)
        skip_layout.addWidget(self.skip_btn)
        layout.addLayout(skip_layout)

        self._update_ui()

    # ------------------------------------------------------------------
    # Paso 1: Introducción
    # ------------------------------------------------------------------

    def _create_intro(self):
        w = self._make_step_widget("info", "¿Qué es HelPy?")

        desc = QLabel(
            "Un asistente de escritorio que escucha tu voz, la convierte\n"
            "en texto y la envía a inteligencia artificial para obtener\n"
            "respuestas al instante.",
            w
        )
        desc.setWordWrap(True)
        w.layout().addWidget(desc)

        sub = QLabel("¿Cómo funciona?", w)
        sub.setObjectName("sectionLabel")
        sub.setWordWrap(True)
        w.layout().addWidget(sub)

        steps = QLabel(
            "  Hablas o capturas audio del sistema\n"
            "  Tu voz se transcribe en tiempo real\n"
            "  La IA procesa el texto y genera una respuesta\n"
            "  El resultado aparece en pantalla",
            w
        )
        steps.setWordWrap(True)
        w.layout().addWidget(steps)

        final = QLabel("Vamos a configurarlo en menos de un minuto.", w)
        final.setWordWrap(True)
        w.layout().addWidget(final)

        return w

    # ------------------------------------------------------------------
    # Paso 2: Configurar IA
    # ------------------------------------------------------------------

    def _create_llm_config(self):
        w = self._make_step_widget("brain", "Elige tu proveedor de IA")

        form = QFormLayout()
        form.setSpacing(8)

        self.llm_provider_combo = QComboBox(w)
        for key, label in LLM_PROVIDERS.items():
            self.llm_provider_combo.addItem(label, key)

        canonical_provider = normalize_provider(
            self._existing_config.get("provider") or "Google"
        )
        existing_provider = PROVIDER_TO_ONBOARDING_KEY.get(canonical_provider, "google")
        idx = self.llm_provider_combo.findData(existing_provider)
        if idx >= 0:
            self.llm_provider_combo.setCurrentIndex(idx)

        self.llm_provider_combo.currentIndexChanged.connect(
            self._on_llm_provider_changed
        )
        form.addRow("Proveedor:", self.llm_provider_combo)

        self.api_key_input = QLineEdit(w)
        self.api_key_input.setEchoMode(QLineEdit.Password)
        self.api_key_input.setPlaceholderText("Pega tu clave de API aquí...")
        self.api_key_input.setText(self._existing_config.get("api_key", ""))
        form.addRow("Clave de API:", self.api_key_input)

        self.api_link_btn = QPushButton("", w)
        self.api_link_btn.setObjectName("linkButton")
        self.api_link_btn.setCursor(Qt.PointingHandCursor)
        self.api_link_btn.clicked.connect(self._abrir_link)
        form.addRow("", self.api_link_btn)

        self.llm_instructions = QLabel("", w)
        self.llm_instructions.setWordWrap(True)
        self.llm_instructions.setAlignment(Qt.AlignLeft)
        form.addRow("", self.llm_instructions)

        w.layout().addLayout(form)
        self._apply_llm_provider_visibility()
        return w

    def _on_llm_provider_changed(self):
        self._apply_llm_provider_visibility()

    def _apply_llm_provider_visibility(self):
        key = self.llm_provider_combo.currentData()
        is_cloud = key in CLOUD_PROVIDERS

        self.api_key_input.setVisible(is_cloud)
        self.api_link_btn.setVisible(True)
        self.llm_instructions.setVisible(True)

        if key == "google":
            self.api_link_btn.setText("Ir a Google AI Studio →")
            self.llm_instructions.setText(
                "<b>¿No tienes clave de API?</b>\n\n"
                "  1.  Arriba abre Google AI Studio\n"
                "  2.  Inicia sesión con tu cuenta Google\n"
                "  3.  Pulsa <b>Create API Key</b>\n"
                "  4.  Copia y pega la clave arriba\n\n"
                f"Gratis, sin tarjeta de crédito.\n"
                f"Modelo gratuito por defecto: {DEFAULT_MODELS[PROVIDER_GOOGLE]}."
            )
            self.api_key_input.setPlaceholderText("AIz... tu clave de Google")

        elif key == "groq":
            self.api_link_btn.setText("Ir a Groq Console →")
            self.llm_instructions.setText(
                "<b>¿No tienes clave de API?</b>\n\n"
                "  1.  Arriba abre Groq Console\n"
                "  2.  Crea una cuenta gratuita\n"
                "  3.  Ve a <b>API Keys</b> y genera una\n"
                "  4.  Copia y pega la clave arriba\n\n"
                f"Acceso gratuito a modelos rápidos.\n"
                f"Modelo gratuito por defecto: {DEFAULT_MODELS[PROVIDER_GROQ]}."
            )
            self.api_key_input.setPlaceholderText("gsk_... tu clave de Groq")

        elif key == "lm_studio":
            self.api_link_btn.setText("Descargar LM Studio →")
            self.llm_instructions.setText(
                "<b>LM Studio corre en tu PC, sin internet.</b>\n"
                "No necesitas clave de API.\n\n"
                "  1.  Descarga LM Studio del enlace\n"
                "  2.  Instálalo y busca un modelo\n"
                "  3.  Ve a la pestaña <b>Developer</b>\n"
                "  4.  Activa <b>Start Server</b>\n\n"
                "HelPy se conecta automáticamente.\n"
                "Luego escribe el ID del modelo cargado en\n"
                "Configurar la IA → Modelo."
            )

        elif key == "local":
            self.api_link_btn.setText("Buscar modelos GGUF →")
            self.llm_instructions.setText(
                "<b>llama.cpp carga modelos locales.</b>\n"
                "No necesitas clave de API ni internet.\n\n"
                "  1.  En Configurar la IA pulsa <b>Descargar modelo</b>\n"
                "  2.  Recomendado: Gemma 3 1B (769 MB, ligero)\n"
                "      Opciones: 270M (292 MB) o Gemma 4 E2B (2.8 GB)\n"
                "  3.  También puedes examinar un .gguf propio\n\n"
                "Luego selecciona o descarga el modelo en\n"
                "Configurar la IA."
            )
        if hasattr(self, "stt_key_container"):
            self._apply_stt_visibility()

    def _abrir_link(self):
        key = self.llm_provider_combo.currentData()
        url = LINK_URLS.get(key)
        if url:
            webbrowser.open(url)

    # ------------------------------------------------------------------
    # Paso 3: Configurar STT
    # ------------------------------------------------------------------

    def _create_stt_config(self):
        w = self._make_step_widget("audio-lines", "Reconocimiento de voz")

        form = QFormLayout()
        form.setSpacing(8)

        self.stt_provider_combo = QComboBox(w)
        self.stt_provider_combo.addItem("Google Web  (gratis, con internet, sin clave)", "google")
        self.stt_provider_combo.addItem("Groq Whisper  (gratis con límites, con internet)", "groq")
        self.stt_provider_combo.addItem("faster-whisper  (local, sin internet)", "whisper")
        self.stt_provider_combo.currentIndexChanged.connect(self._on_stt_provider_changed)

        existing_stt = self._existing_config.get("stt_provider", "google")
        if existing_stt == "groq":
            existing_stt_ui = "groq"
        elif existing_stt == "whisper":
            existing_stt_ui = "whisper"
        else:
            existing_stt_ui = "google"
        idx = self.stt_provider_combo.findData(existing_stt_ui)
        if idx >= 0:
            self.stt_provider_combo.setCurrentIndex(idx)

        form.addRow("Motor:", self.stt_provider_combo)

        self.stt_key_container = QWidget(w)
        stt_key_layout = QHBoxLayout(self.stt_key_container)
        stt_key_layout.setContentsMargins(0, 0, 0, 0)
        stt_key_label = QLabel("Clave de Groq (voz):", self.stt_key_container)
        stt_key_label.setObjectName("metaLabel")
        self.stt_api_key_input = QLineEdit(self.stt_key_container)
        self.stt_api_key_input.setEchoMode(QLineEdit.Password)
        self.stt_api_key_input.setPlaceholderText("gsk_... (opcional si tu IA ya usa Groq)")
        self.stt_api_key_input.setText(self._existing_config.get("groq_api_key", ""))
        stt_key_layout.addWidget(stt_key_label)
        stt_key_layout.addWidget(self.stt_api_key_input, 1)
        form.addRow("", self.stt_key_container)

        w.layout().addLayout(form)

        desc = QLabel(
            "<br><b>Google Web</b> — gratis, sin clave ni cuenta; usa el\n"
            "     reconocimiento web de Google (sin garantía de servicio).\n\n"
            "<b>Groq Whisper</b> — gratis con límites diarios; rápido y preciso\n"
            "     en español. Usa tu clave de Groq (si tu IA ya usa Groq,\n"
            "     deja el campo vacío).\n\n"
            "<b>faster-whisper</b> — privado, sin internet. Descarga\n"
            "     automáticamente el modelo tiny la primera vez (~75 MB).\n"
            "     Puedes cambiar a base/small en Configurar la IA.",
            w
        )
        desc.setWordWrap(True)
        w.layout().addWidget(desc)
        self._apply_stt_visibility()
        return w

    def _on_stt_provider_changed(self, index=0):
        self._apply_stt_visibility()

    def _apply_stt_visibility(self):
        if not hasattr(self, "stt_key_container"):
            return
        provider = self.stt_provider_combo.currentData()
        self.stt_key_container.setVisible(provider == "groq")
        if provider == "groq":
            llm_key = self.llm_provider_combo.currentData()
            if llm_key == "groq":
                self.stt_api_key_input.setPlaceholderText(
                    "Opcional: usa la misma clave de Groq de tu IA"
                )
            else:
                self.stt_api_key_input.setPlaceholderText("gsk_... tu clave gratuita de Groq")

    # ------------------------------------------------------------------
    # Paso 4: Atajos de Teclado
    # ------------------------------------------------------------------

    def _create_hotkeys(self):
        w = self._make_step_widget("keyboard", "Atajos globales")

        desc = QLabel(
            "Funcionan en <b>cualquier aplicación</b>, sin enfocar HelPy:",
            w
        )
        desc.setWordWrap(True)
        w.layout().addWidget(desc)

        # Hotkey table
        table = QFrame(w)
        table_layout = QVBoxLayout(table)
        table_layout.setSpacing(8)
        table_layout.setContentsMargins(0, 8, 0, 8)

        for action, description in HOTKEY_DESCRIPTIONS.items():
            hotkey = get_hotkey_display(action)
            row = QHBoxLayout()
            key_label = QLabel(hotkey)
            key_label.setObjectName("sectionLabel")
            key_label.setMinimumWidth(90)
            row.addWidget(key_label)
            desc_label = QLabel(description)
            desc_label.setObjectName("metaLabel")
            row.addWidget(desc_label, 1)
            table_layout.addLayout(row)

        w.layout().addWidget(table)

        tip = QLabel(
            "Puedes cambiarlos después en las preferencias (bandeja o icono de ajustes) → Atajos de teclado.",
            w
        )
        tip.setWordWrap(True)
        w.layout().addWidget(tip)
        return w

    # ------------------------------------------------------------------
    # Paso 5: ¡Listo!
    # ------------------------------------------------------------------

    def _create_ready(self):
        w = self._make_step_widget("dna", "¡Todo listo!")

        self.ready_summary = QLabel("", w)
        self.ready_summary.setWordWrap(True)
        self.ready_summary.setAlignment(Qt.AlignLeft)
        w.layout().addWidget(self.ready_summary)

        final = QLabel(
            f"\nPresiona <b>{get_hotkey_display('toggle_record') or 'AltGr + G'}</b> "
            "para empezar a grabar.\n"
            "Cambia cualquier ajuste desde el panel de configuración.\n\n"
            "¡A disfrutar!",
            w
        )
        final.setWordWrap(True)
        w.layout().addWidget(final)
        return w

    # ------------------------------------------------------------------
    # Helpers de UI
    # ------------------------------------------------------------------

    def _make_step_widget(self, icon_name: str, title: str) -> QWidget:
        widget = QWidget()
        layout = QVBoxLayout(widget)
        layout.setSpacing(4)
        layout.setContentsMargins(8, 0, 8, 0)

        icon_label = QLabel()
        icon_label.setPixmap(get_icon(icon_name).pixmap(28, 28))
        icon_label.setAlignment(Qt.AlignCenter)
        layout.addWidget(icon_label)
        self._step_icons.append((icon_label, icon_name))

        title_label = QLabel(title, widget)
        title_label.setAlignment(Qt.AlignCenter)
        title_label.setObjectName("sectionLabel")
        font = QFont()
        font.setPointSize(13)
        font.setBold(True)
        title_label.setFont(font)
        layout.addWidget(title_label)

        return widget

    # ------------------------------------------------------------------
    # Navegación
    # ------------------------------------------------------------------

    def _next_step(self):
        if self._current_step < TOTAL_STEPS - 1:
            self._current_step += 1
            self.steps_stack.setCurrentIndex(self._current_step)
            self._update_ui()
            if self._current_step == TOTAL_STEPS - 1:
                self._update_ready_summary()

    def _prev_step(self):
        if self._current_step > 0:
            self._current_step -= 1
            self.steps_stack.setCurrentIndex(self._current_step)
            self._update_ui()

    def _update_ui(self):
        self.step_indicator.setText(f"Paso {self._current_step + 1} de {TOTAL_STEPS}")
        self.prev_btn.setVisible(self._current_step > 0)
        self.next_btn.setVisible(self._current_step < TOTAL_STEPS - 1)
        self.finish_btn.setVisible(self._current_step == TOTAL_STEPS - 1)

    def _update_ready_summary(self):
        llm_label = self.llm_provider_combo.currentText()
        stt_label = self.stt_provider_combo.currentText()
        llm_key = self.llm_provider_combo.currentData()
        llm_provider = ONBOARDING_KEY_TO_PROVIDER.get(
            llm_key, normalize_provider(llm_key)
        )
        stt_provider = self.stt_provider_combo.currentData()
        has_key = bool(self.api_key_input.text().strip())
        has_groq_stt_key = bool(self.stt_api_key_input.text().strip()) or (
            stt_provider == "groq" and llm_provider == PROVIDER_GROQ and has_key
        )

        lines = ["<b>Tu configuración:</b><br>", f"  IA: {llm_label}"]
        if llm_provider in DEFAULT_MODELS:
            lines.append(f"  Modelo: {DEFAULT_MODELS[llm_provider]}")
        if llm_provider in (PROVIDER_GOOGLE, PROVIDER_GROQ):
            if has_key:
                lines.append("  Clave de API: configurada")
            else:
                lines.append("  Clave de API: (sin configurar)")
        else:
            lines.append("  Clave de API: no necesaria")
        lines.append(f"  Voz: {stt_label}")
        if stt_provider == "groq":
            if has_groq_stt_key:
                lines.append("  Clave de Groq (voz): configurada")
            else:
                lines.append("  Clave de Groq (voz): (sin configurar)")
        if llm_provider == PROVIDER_LM_STUDIO:
            lines.append(
                "  Recuerda: en Configurar la IA escribe el ID del modelo cargado en LM Studio."
            )
        elif llm_provider == PROVIDER_LOCAL:
            lines.append(
                "  Recuerda: en Configurar la IA descarga o selecciona tu archivo .gguf."
            )
        atajos = [d for k in ("toggle_record", "send_llm", "toggle_collapse")
                  if (d := get_hotkey_display(k))]
        lines.append("  Atajos: " + ", ".join(atajos))

        self.ready_summary.setText("<br>".join(lines))

    # ------------------------------------------------------------------
    # Guardar configuración
    # ------------------------------------------------------------------

    def _finish(self):
        self._save_config()
        self.accept()

    def _save_config(self):
        from app.core.llm_client import get_llm_client

        config_path = writable_config_path("config.json")
        folder = os.path.dirname(config_path)
        os.makedirs(folder, exist_ok=True)

        stt_provider = self.stt_provider_combo.currentData()
        llm_provider_key = self.llm_provider_combo.currentData()
        llm_provider = ONBOARDING_KEY_TO_PROVIDER.get(
            llm_provider_key, normalize_provider(llm_provider_key)
        )
        api_key = self.api_key_input.text().strip()
        groq_stt_key = self.stt_api_key_input.text().strip() if hasattr(self, "stt_api_key_input") else ""
        whisper_model = self._existing_config.get("whisper_model", "tiny")

        existing_provider = normalize_provider(self._existing_config.get("provider", ""), default="")
        existing_model = self._existing_config.get("model_id", "")
        if llm_provider in DEFAULT_MODELS:
            model_id = existing_model if existing_provider == llm_provider and existing_model else DEFAULT_MODELS[llm_provider]
        else:
            model_id = existing_model if existing_provider == llm_provider else ""

        config = dict(self._existing_config)
        config.update({
            "stt_provider": stt_provider,
            "whisper_model": whisper_model,
            "groq_api_key": groq_stt_key,
            "provider": llm_provider,
            "api_key": api_key,
            "model_id": model_id,
        })

        try:
            with open(config_path, "w", encoding="utf-8") as f:
                json.dump(config, f, indent=2)
        except OSError:
            logger.exception("Onboarding: error al guardar configuración")
            return

        try:
            get_llm_client().reload()
        except Exception:
            logger.exception("Onboarding: error al recargar LLM client")

        if self._overlay_window and hasattr(self._overlay_window, "assistant"):
            try:
                llm_changed = (
                    existing_provider != llm_provider
                    or existing_model != model_id
                    or self._existing_config.get("api_key", "") != api_key
                )
                if llm_changed and hasattr(self._overlay_window.assistant, "clear_conversation_history"):
                    self._overlay_window.assistant.clear_conversation_history()
                started, was_running = self._overlay_window.assistant.set_stt_settings(
                    stt_provider,
                    whisper_model,
                    resolve_groq_stt_key(config),
                )
                if was_running and not started and hasattr(self._overlay_window, "_reset_recording_state"):
                    self._overlay_window._reset_recording_state()
            except Exception:
                logger.exception("Onboarding: error al actualizar STT")

    # ------------------------------------------------------------------
    # Eventos
    # ------------------------------------------------------------------

    def keyPressEvent(self, event):
        if event.key() == Qt.Key_Escape:
            self.accept()
        elif event.key() in (Qt.Key_Return, Qt.Key_Enter):
            if self._current_step < TOTAL_STEPS - 1:
                self._next_step()
            else:
                self._finish()
        else:
            super().keyPressEvent(event)
