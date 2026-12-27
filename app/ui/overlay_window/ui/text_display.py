from PyQt5.QtWidgets import QFrame, QVBoxLayout, QHBoxLayout, QLabel, QTextEdit, QPushButton, QFileDialog
from PyQt5.QtCore import Qt, QSize, QTimer, QEvent, pyqtSignal
from PyQt5.QtWidgets import QApplication
from app.ui.shared import get_icon
from app.utils.logger import get_logger
from datetime import datetime

logger = get_logger(__name__)


class TextDisplayPanel(QFrame):
    send_requested = pyqtSignal()
    clear_conversation_requested = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._user_scrolled_up = False
        self._llm_raw_markdown = ""
        
        self.layout = QVBoxLayout(self)
        self.layout.setContentsMargins(0, 0, 0, 0)
        self.layout.setSpacing(8)
        
        transcription_header_row = QHBoxLayout()
        transcription_header_row.setContentsMargins(0, 0, 0, 0)
        transcription_header_row.setSpacing(6)
        self.transcription_label = QLabel("Transcripción", self)
        self.transcription_label.setObjectName("sectionLabel")
        transcription_header_row.addWidget(self.transcription_label)
        transcription_header_row.addStretch(1)

        self.copy_transcription_button = QPushButton("", self)
        self.copy_transcription_button.setObjectName("edgeButton")
        self.copy_transcription_button.setIcon(get_icon("copy"))
        self.copy_transcription_button.setIconSize(QSize(14, 14))
        self.copy_transcription_button.setToolTip("Copiar transcripción al portapapeles\nAtajo: Ctrl + Shift + T")
        self.copy_transcription_button.setAccessibleName("Copiar transcripción al portapapeles")
        self.copy_transcription_button.clicked.connect(self._copy_transcription_text)
        transcription_header_row.addWidget(self.copy_transcription_button)

        self.transcription_text = QTextEdit(self)
        self.transcription_text.setObjectName("textArea")
        self.transcription_text.setAccessibleName("Transcripción de voz o pregunta escrita")
        self.transcription_text.setPlaceholderText("Graba audio o escribe tu pregunta aquí... (Ctrl+Enter para enviar)")
        self.transcription_text.setMaximumHeight(85)  # Aprox 4 lineas
        self.transcription_text.installEventFilter(self)
        
        llm_header_row = QHBoxLayout()
        llm_header_row.setContentsMargins(0, 0, 0, 0)
        llm_header_row.setSpacing(6)
        self.llm_label = QLabel("Respuesta de IA", self)
        self.llm_label.setObjectName("sectionLabel")
        llm_header_row.addWidget(self.llm_label)
        llm_header_row.addStretch(1)

        self.clear_conversation_button = QPushButton("Limpiar", self)
        self.clear_conversation_button.setObjectName("edgeButton")
        self.clear_conversation_button.setToolTip(
            "Limpiar conversación e historial\nLa siguiente pregunta no usará contexto previo"
        )
        self.clear_conversation_button.setAccessibleName("Limpiar conversación e historial")
        self.clear_conversation_button.clicked.connect(self.clear_conversation_requested.emit)
        llm_header_row.addWidget(self.clear_conversation_button)
        
        self.copy_llm_button = QPushButton("", self)
        self.copy_llm_button.setObjectName("edgeButton")
        self.copy_llm_button.setIcon(get_icon("copy"))
        self.copy_llm_button.setIconSize(QSize(14, 14))
        self.copy_llm_button.setToolTip("Copiar respuesta al portapapeles\nAtajo: Ctrl + Shift + L")
        self.copy_llm_button.setAccessibleName("Copiar respuesta de la IA al portapapeles")
        self.copy_llm_button.clicked.connect(self._copy_llm_text)
        llm_header_row.addWidget(self.copy_llm_button)
        
        self.export_button = QPushButton("", self)
        self.export_button.setObjectName("edgeButton")
        self.export_button.setIcon(get_icon("download"))
        self.export_button.setIconSize(QSize(14, 14))
        self.export_button.setToolTip("Exportar conversación a archivo (.md/.txt)\nAtajo: Ctrl + Shift + E")
        self.export_button.setAccessibleName("Exportar conversación a archivo")
        self.export_button.clicked.connect(self._export_conversation)
        llm_header_row.addWidget(self.export_button)
        
        self.llm_text = QTextEdit(self)
        self.llm_text.setReadOnly(True)
        self.llm_text.setObjectName("textArea")
        self.llm_text.setAccessibleName("Texto de respuesta de la IA")
        self.llm_min_height = 60
        self.llm_max_height = 260
        self.llm_compact_max_height = 580
        self.llm_text.setMinimumHeight(self.llm_min_height)
        self.llm_text.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        
        # Auto-scroll inteligente: detectar cuando el usuario scrollea arriba
        self.llm_text.verticalScrollBar().valueChanged.connect(self._on_scroll_changed)
        
        self.layout.addLayout(transcription_header_row)
        self.layout.addWidget(self.transcription_text)
        self.layout.addLayout(llm_header_row)
        self.layout.addWidget(self.llm_text)
    
    def eventFilter(self, obj, event):
        if (
            obj is self.transcription_text
            and event.type() == QEvent.KeyPress
            and event.key() in (Qt.Key_Return, Qt.Key_Enter)
            and event.modifiers() & Qt.ControlModifier
        ):
            self.send_requested.emit()
            return True
        return super().eventFilter(obj, event)

    def clear_llm(self):
        """Limpia el contenido y el buffer Markdown de la respuesta de la IA."""
        self._llm_raw_markdown = ""
        self._user_scrolled_up = False
        self.llm_text.clear()

    def append_llm_chunk(self, chunk: str):
        """Inserta un fragmento de forma incremental (sin reparsear Markdown).

        El Markdown completo se aplica una sola vez en set_llm_markdown al
        finalizar el streaming, evitando bloquear la UI en cada token.
        """
        if not chunk:
            self.clear_llm()
            return
        self._llm_raw_markdown += chunk
        cursor = self.llm_text.textCursor()
        cursor.movePosition(cursor.End)
        cursor.insertText(chunk)
        self._smart_scroll_to_bottom()

    def set_llm_markdown(self, text: str):
        """Renderiza el texto completo de la respuesta como Markdown."""
        self._llm_raw_markdown = text or ""
        self._render_llm_markdown()

    def _render_llm_markdown(self):
        """Aplica el Markdown acumulado preservando la posición de scroll del usuario."""
        scrollbar = self.llm_text.verticalScrollBar()
        was_scrolled_up = self._user_scrolled_up
        prev_scroll = scrollbar.value()
        scrollbar.blockSignals(True)
        try:
            if self._llm_raw_markdown:
                self.llm_text.setMarkdown(self._llm_raw_markdown)
            else:
                self.llm_text.clear()
        finally:
            scrollbar.blockSignals(False)
        if was_scrolled_up:
            scrollbar.setValue(min(prev_scroll, scrollbar.maximum()))
        else:
            scrollbar.setValue(scrollbar.maximum())

    def _on_scroll_changed(self, value):
        scrollbar = self.llm_text.verticalScrollBar()
        # Si el usuario está cerca del final (margen de 5px), consideramos que está abajo
        self._user_scrolled_up = value < scrollbar.maximum() - 5
    
    def _smart_scroll_to_bottom(self):
        """Solo hace scroll si el usuario no ha scrolleado arriba manualmente."""
        if not self._user_scrolled_up:
            scrollbar = self.llm_text.verticalScrollBar()
            scrollbar.setValue(scrollbar.maximum())
    
    def _copy_llm_text(self):
        text = self.llm_text.toPlainText()
        if text:
            QApplication.clipboard().setText(text)
            self.copy_llm_button.setToolTip("Copiado")
            QTimer.singleShot(1500, lambda: self.copy_llm_button.setToolTip("Copiar respuesta al portapapeles"))

    def _copy_transcription_text(self):
        text = self.transcription_text.toPlainText()
        if text.strip():
            QApplication.clipboard().setText(text)
            self.copy_transcription_button.setToolTip("¡Copiado!")
            QTimer.singleShot(1500, lambda: self.copy_transcription_button.setToolTip("Copiar transcripción al portapapeles"))
    
    def _export_conversation(self):
        transcription = self.transcription_text.toPlainText().strip()
        llm_plain = self.llm_text.toPlainText().strip()
        llm_md = self._llm_raw_markdown.strip() or llm_plain
        
        if not transcription and not llm_plain:
            return
        
        # Guardar archivo
        default_name = f"helpy_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
        path, selected_filter = QFileDialog.getSaveFileName(
            self,
            "Exportar conversación",
            default_name,
            "Markdown (*.md);;Texto plano (*.txt)"
        )
        
        if path:
            # Agregar extensión si no tiene
            if selected_filter.startswith("Markdown") and not path.endswith(".md"):
                path += ".md"
            elif selected_filter.startswith("Texto") and not path.endswith(".txt"):
                path += ".txt"

            is_markdown = path.lower().endswith(".md")
            llm_response = llm_md if is_markdown else llm_plain
            timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
            content = f"# Conversación HelPy - {timestamp}\n\n"
            if transcription:
                content += f"## Transcripción\n\n{transcription}\n\n"
            if llm_response:
                content += f"## Respuesta de la IA\n\n{llm_response}\n"
            
            try:
                with open(path, "w", encoding="utf-8") as f:
                    f.write(content)
                self.export_button.setToolTip("Exportado")
                QTimer.singleShot(1500, lambda: self.export_button.setToolTip("Exportar conversación a archivo (.md/.txt)"))
            except Exception:
                logger.exception("Error al exportar la conversación")

    def reload_icons(self):
        self.copy_transcription_button.setIcon(get_icon("copy"))
        self.copy_llm_button.setIcon(get_icon("copy"))
        self.export_button.setIcon(get_icon("download"))
