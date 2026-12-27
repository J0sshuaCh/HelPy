import os
import threading
from PyQt5.QtWidgets import (
    QFrame, QVBoxLayout, QHBoxLayout, QPushButton, QLabel,
    QFileDialog, QTextEdit, QMessageBox, QComboBox
)
from PyQt5.QtCore import pyqtSignal, QSize, Qt

from app.utils.text_extractor import extraer_texto
from app.core.llm_client import get_llm_client
from app.core.preset_manager import get_preset_manager
from app.core.micro_rag import get_micro_rag
from app.ui.overlay_window.ui.preset_dialog import PresetEditorDialog
from app.ui.shared import get_icon
from app.ui.shared.spinner import LoadingSpinner
from app.utils.logger import get_logger

logger = get_logger(__name__)


class ContextPanel(QFrame):
    context_loaded = pyqtSignal(str, str)  # (ruta, texto)
    context_failed = pyqtSignal(bool)      # True = restauración silenciosa

    def __init__(self, settings, parent=None):
        super().__init__(parent)
        self.settings = settings
        self.preset_manager = get_preset_manager()
        self._context_path = settings.get("context_path", "")
        self.setObjectName("contextGroup")

        self._collapsed = bool(settings.get("context_collapsed", True))
        self._busy = False
        self.context_loaded.connect(self._on_context_loaded)
        self.context_failed.connect(self._on_context_failed)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        # Botón de colapsar / expandir
        self.toggle_button = QPushButton("Contexto / Temas", self)
        self.toggle_button.setObjectName("sectionToggle")
        self.toggle_button.setFixedWidth(140)
        self.toggle_button.setToolTip("Mostrar/ocultar panel de presets y documentos de contexto")
        self.toggle_button.setAccessibleName("Panel de presets y contexto")
        self.toggle_button.clicked.connect(self._toggle)
        layout.addWidget(self.toggle_button)

        self.body = QFrame(self)
        self.body.setObjectName("contextBody")
        body_layout = QVBoxLayout(self.body)
        body_layout.setContentsMargins(0, 4, 0, 0)
        body_layout.setSpacing(4)

        # Fila de Presets Temáticos
        preset_row = QHBoxLayout()
        preset_row.setContentsMargins(0, 0, 0, 0)
        preset_row.setSpacing(4)

        preset_label = QLabel("Tema:", self)
        preset_label.setObjectName("metaLabel")
        preset_row.addWidget(preset_label)

        self.preset_combo = QComboBox(self)
        self.preset_combo.setObjectName("deviceSelector")
        self.preset_combo.setToolTip("Selecciona el perfil o tema para el asistente")
        self.preset_combo.currentIndexChanged.connect(self._on_preset_changed)
        preset_row.addWidget(self.preset_combo, 1)

        preset_row.setAlignment(Qt.AlignVCenter)

        self.add_preset_btn = QPushButton("", self)
        self.add_preset_btn.setObjectName("edgeButton")
        self.add_preset_btn.setFixedSize(28, 28)
        self.add_preset_btn.setIcon(get_icon("plus"))
        self.add_preset_btn.setIconSize(QSize(16, 16))
        self.add_preset_btn.setToolTip("Crear nuevo preset temático")
        self.add_preset_btn.setAccessibleName("Crear nuevo preset temático")
        self.add_preset_btn.clicked.connect(self._create_preset)
        preset_row.addWidget(self.add_preset_btn)

        self.edit_preset_btn = QPushButton("", self)
        self.edit_preset_btn.setObjectName("edgeButton")
        self.edit_preset_btn.setFixedSize(28, 28)
        self.edit_preset_btn.setIcon(get_icon("settings"))
        self.edit_preset_btn.setIconSize(QSize(16, 16))
        self.edit_preset_btn.setToolTip("Editar preset temático actual")
        self.edit_preset_btn.setAccessibleName("Editar preset temático actual")
        self.edit_preset_btn.clicked.connect(self._edit_current_preset)
        preset_row.addWidget(self.edit_preset_btn)

        body_layout.addLayout(preset_row)

        # Fila de Carga y Limpieza de Documento
        btn_row = QHBoxLayout()
        btn_row.setContentsMargins(0, 0, 0, 0)
        self.load_btn = QPushButton("Cargar Documento", self)
        self.load_btn.setToolTip("Cargar documento (.md, .pdf, .txt) como contexto para la IA")
        self.load_btn.setAccessibleName("Cargar documento de contexto")
        self.load_btn.clicked.connect(self._load_context)
        
        self.context_spinner = LoadingSpinner(self, size=14, line_width=2, speed=40)
        self.context_spinner.hide()

        self.clear_btn = QPushButton("Limpiar", self)
        self.clear_btn.setToolTip("Eliminar el documento de contexto cargado")
        self.clear_btn.setAccessibleName("Limpiar contexto cargado")
        self.clear_btn.clicked.connect(self._clear_context)

        btn_row.addWidget(self.load_btn)
        btn_row.addWidget(self.context_spinner)
        btn_row.addWidget(self.clear_btn)
        btn_row.addStretch(1)
        body_layout.addLayout(btn_row)

        # Etiquetas de estado
        self.path_label = QLabel(self)
        self.path_label.setObjectName("metaLabel")
        self.path_label.setWordWrap(True)
        body_layout.addWidget(self.path_label)

        self.status_label = QLabel(self)
        self.status_label.setObjectName("metaLabel")
        body_layout.addWidget(self.status_label)

        self.preview = QTextEdit(self)
        self.preview.setReadOnly(True)
        self.preview.setObjectName("textArea")
        self.preview.setAccessibleName("Vista previa del contexto cargado")
        self.preview.setMaximumHeight(55)
        body_layout.addWidget(self.preview)

        layout.addWidget(self.body)

        self._update_toggle_icon()
        self._apply_visibility()
        self._populate_presets()
        self._apply_current_preset(silent=True)

    def _toggle(self):
        self._collapsed = not self._collapsed
        self.settings.set("context_collapsed", self._collapsed)
        self._apply_visibility()

    def _update_toggle_icon(self):
        self.toggle_button.setIcon(get_icon("expand" if self._collapsed else "collapse"))

    def _apply_visibility(self):
        self.body.setVisible(not self._collapsed)
        self._update_toggle_icon()
        parent = self.parentWidget()
        if parent and hasattr(parent, "adjustSize"):
            parent.adjustSize()
        win = self.window()
        if win and hasattr(win, "container") and hasattr(win.container, "adjustSize"):
            win.container.adjustSize()
        if win and hasattr(win, "adjustSize"):
            win.adjustSize()
        if win and hasattr(win, "update_position"):
            win.update_position()

    def _populate_presets(self):
        self.preset_combo.blockSignals(True)
        self.preset_combo.clear()
        presets = self.preset_manager.get_all()
        active_id = self.preset_manager.get_active_id()
        selected_index = 0

        for idx, p in enumerate(presets):
            self.preset_combo.addItem(p.get("name", "Sin nombre"), p.get("id"))
            if p.get("id") == active_id:
                selected_index = idx

        self.preset_combo.setCurrentIndex(selected_index)
        self.preset_combo.blockSignals(False)

    def _clear_conversation_history(self):
        """Olvida el historial corto cuando cambia el preset o el contexto."""
        win = self.window()
        assistant = getattr(win, "assistant", None)
        if assistant is not None and hasattr(assistant, "clear_conversation_history"):
            assistant.clear_conversation_history()

    def _on_preset_changed(self, index: int):
        preset_id = self.preset_combo.itemData(index)
        if not preset_id:
            return
        self.preset_manager.set_active_id(preset_id)
        self._apply_current_preset()

    def _apply_current_preset(self, silent: bool = False):
        preset = self.preset_manager.get_active()
        if not preset:
            return

        # Cambiar de preset inicia una conversación limpia
        self._clear_conversation_history()

        # Aplicar System Prompt al LLM
        prompt = preset.get("system_prompt", "")
        get_llm_client().set_system_prompt(prompt)

        doc_path = preset.get("document_path", "")
        if not doc_path and self._context_path:
            # Mantener contexto previo si el preset no especifica un archivo propio
            doc_path = self._context_path

        if doc_path and os.path.exists(doc_path):
            self._set_busy(True)
            self.status_label.setText("Cargando contexto del tema...")
            self._extract_async(doc_path, silent_failure=silent)
        else:
            if not doc_path:
                get_llm_client().clear_context()
                self._context_path = ""
                self.settings.set("context_path", "")
                self._update_ui("", "")
                self.status_label.setText(f"Tema: {preset.get('name')} (sin documento)")

    def _create_preset(self):
        dialog = PresetEditorDialog(parent=self.window())
        if dialog.exec_():
            self._populate_presets()
            self._apply_current_preset()

    def _edit_current_preset(self):
        active_id = self.preset_manager.get_active_id()
        dialog = PresetEditorDialog(preset_id=active_id, parent=self.window())
        if dialog.exec_():
            self._populate_presets()
            self._apply_current_preset()

    def _extract_async(self, path: str, silent_failure: bool = False):
        """Extrae el texto e indexa los fragmentos en Micro-RAG en segundo plano."""

        def _worker():
            try:
                texto = extraer_texto(path)
                rag = get_micro_rag()
                try:
                    rag.index_document(path)
                except Exception:
                    logger.warning("Fallo al crear índice Micro-RAG, operando en modo texto directo")
            except Exception:
                logger.exception("Error al extraer el contexto")
                self.context_failed.emit(silent_failure)
            else:
                self.context_loaded.emit(path, texto)

        threading.Thread(target=_worker, daemon=True).start()

    def _on_context_loaded(self, path: str, texto: str):
        self._context_path = path
        self.settings.set("context_path", path)
        get_llm_client().set_context(texto)
        self._clear_conversation_history()

        # Actualizar ruta en el preset activo
        preset = self.preset_manager.get_active()
        if preset and preset.get("document_path") != path:
            preset["document_path"] = path
            self.preset_manager.save_preset(preset)

        self._update_ui(path, texto)
        self._set_busy(False)

    def _on_context_failed(self, silent: bool):
        if silent:
            self._context_path = ""
            self.settings.set("context_path", "")
            self._update_ui("", "")
        else:
            self.status_label.setText(
                "No se pudo cargar el documento. Verifica que el archivo no esté dañado "
                "y que el formato sea compatible (.md, .pdf, .txt)."
            )
        self._set_busy(False)

    def _set_busy(self, busy: bool):
        self._busy = busy
        self.load_btn.setEnabled(not busy)
        self.clear_btn.setEnabled(not busy)
        self.preset_combo.setEnabled(not busy)
        if busy:
            self.context_spinner.start()
        else:
            self.context_spinner.stop()

    def _load_context(self):
        if self._busy:
            return

        start_dir = ""
        if self._context_path and os.path.exists(self._context_path):
            start_dir = os.path.dirname(self._context_path)
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Seleccionar documento de contexto",
            start_dir,
            "Documentos (*.md *.markdown *.pdf *.txt);;Todos (*.*)",
        )
        if not path:
            return

        self._set_busy(True)
        self.status_label.setText("Cargando contexto...")
        self._extract_async(path)

    def _clear_context(self):
        if self._busy:
            return
        if not self._context_path and not get_llm_client().has_context():
            return

        reply = QMessageBox.question(
            self,
            "Limpiar contexto",
            "Se eliminará el documento de contexto actual y dejará de usarse en las respuestas.\n\n¿Continuar?",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No,
        )
        if reply != QMessageBox.Yes:
            return

        get_llm_client().clear_context()
        self._clear_conversation_history()
        self._context_path = ""
        self.settings.set("context_path", "")

        preset = self.preset_manager.get_active()
        if preset and preset.get("document_path"):
            preset["document_path"] = ""
            self.preset_manager.save_preset(preset)

        self._update_ui("", "")

    def _update_ui(self, path: str, texto: str):
        active_name = self.preset_combo.currentText() or "General"
        if not path:
            self.path_label.setText("")
            self.status_label.setText(f"Tema: {active_name} (sin documento)")
            self.preview.clear()
            return

        self.path_label.setText(path)
        chars = len(texto)
        rag = get_micro_rag()
        if rag.has_index:
            chunks_str = f"{rag.total_chunks} fragmentos indexados"
            self.status_label.setText(f"Tema: {active_name} ({chunks_str}, {chars} car.)")
        else:
            self.status_label.setText(f"Tema: {active_name} ({chars} caracteres)")

        preview_text = texto[:200].strip()
        if len(texto) > 200:
            preview_text += "..."
        self.preview.setPlainText(preview_text)

    def reload_icons(self):
        self._update_toggle_icon()
        self.add_preset_btn.setIcon(get_icon("plus"))
        self.edit_preset_btn.setIcon(get_icon("settings"))

