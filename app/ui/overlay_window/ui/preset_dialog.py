"""
Diálogo para crear y editar presets temáticos de contexto y comportamiento del asistente.
"""

from typing import Optional, Dict, Any
from PyQt5.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QLineEdit, QTextEdit, QFileDialog, QMessageBox, QFrame, QApplication
)
from PyQt5.QtCore import Qt, QSize

from app.core.preset_manager import get_preset_manager
from app.ui.shared import DragMixin, get_icon
from app.ui.shared.icons import get_color_logo_icon
from app.ui.themes import obtener_qss
from app.ui.shared.settings import ui_settings

TEMA_POR_DEFECTO = "Slate Minimalist (Clásico)"

SUGERENCIAS_PROMPTS = {
    "Directo y Académico": (
        "Eres un asistente de apoyo académico de alta precisión. Responde preguntas del profesor o evaluador "
        "de forma directa, técnica y rigurosa en español. Ve directo al grano en un máximo de 2 a 3 oraciones, "
        "sin introducciones de cortesía ni rodeos. Utiliza las definiciones exactas del contexto proporcionado."
    ),
    "Apoyo de Exposición": (
        "Eres un apuntador y asistente de oratoria. Ayuda al expositor recordando puntos clave, "
        "cifras, argumentos principales y transiciones basados en el guion y material de la presentación. "
        "Sé sintético y entrega viñetas fáciles de leer rápidamente."
    ),
    "Argumentación y Ventas": (
        "Eres un asesor de ventas y negociación. Responde objeciones con claridad, destacando beneficios, "
        "propuesta de valor y argumentos sólidos de forma breve y persuasiva."
    ),
    "Explicativo y Didáctico": (
        "Eres un tutor paciente y didáctico. Explica el concepto paso a paso con analogías sencillas "
        "manteniendo el rigor técnico."
    )
}


class PresetEditorDialog(DragMixin, QDialog):
    """Diálogo modal para crear o editar un Preset Temático."""

    def __init__(self, preset_id: Optional[str] = None, parent=None):
        super().__init__(parent)
        self.preset_manager = get_preset_manager()
        self.preset_id = preset_id
        
        self.setWindowTitle("Configurar Preset Temático" if preset_id else "Nuevo Preset Temático")
        self.setMinimumSize(480, 520)
        self.setWindowFlags(Qt.Window | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setWindowIcon(get_color_logo_icon(64))
        self.setObjectName("presetEditorDialog")

        self._tema_actual = ui_settings.get("tema", TEMA_POR_DEFECTO)

        self._init_ui()
        self._cargar_datos()
        self._aplicar_tema()
        self._center_on_screen()

    def _aplicar_tema(self):
        self.setStyleSheet(obtener_qss(self._tema_actual))

    def _center_on_screen(self):
        screen = QApplication.primaryScreen().availableGeometry()
        x = screen.x() + int((screen.width() - self.width()) / 2)
        y = screen.y() + int((screen.height() - self.height()) / 2)
        self.move(x, y)

    def _init_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(10, 10, 10, 10)

        self.container = QFrame(self)
        self.container.setObjectName("overlayContainer")
        layout = QVBoxLayout(self.container)
        layout.setContentsMargins(16, 16, 16, 16)
        layout.setSpacing(10)

        # Header con título y botón cerrar
        header = QHBoxLayout()
        header.setContentsMargins(0, 0, 0, 0)
        self.title_label = QLabel(
            "Editar Preset Temático" if self.preset_id else "Crear Nuevo Preset", self
        )
        self.title_label.setObjectName("sectionToggle")
        header.addWidget(self.title_label)
        header.addStretch(1)

        self.close_btn = QPushButton(self)
        self.close_btn.setObjectName("edgeButton")
        self.close_btn.setFixedSize(26, 26)
        self.close_btn.setIcon(get_icon("close"))
        self.close_btn.setIconSize(QSize(14, 14))
        self.close_btn.setToolTip("Cerrar ventana")
        self.close_btn.setAccessibleName("Cerrar ventana")
        self.close_btn.clicked.connect(self.reject)
        header.addWidget(self.close_btn)
        layout.addLayout(header)

        # Nombre del preset
        name_label = QLabel("Nombre del Tema / Preset:", self)
        name_label.setObjectName("metaLabel")
        layout.addWidget(name_label)

        self.name_input = QLineEdit(self)
        self.name_input.setObjectName("textInput")
        self.name_input.setPlaceholderText("Ej: Examen de Redes, Pitch Clientes, Tesis...")
        layout.addWidget(self.name_input)

        # Documento asociado
        doc_label = QLabel("Documento de referencia (.pdf, .md, .txt):", self)
        doc_label.setObjectName("metaLabel")
        layout.addWidget(doc_label)

        doc_row = QHBoxLayout()
        self.doc_input = QLineEdit(self)
        self.doc_input.setObjectName("textInput")
        self.doc_input.setPlaceholderText("Ruta del archivo (opcional)...")
        doc_row.addWidget(self.doc_input)

        browse_btn = QPushButton("Examinar...", self)
        browse_btn.clicked.connect(self._browse_file)
        doc_row.addWidget(browse_btn)

        clear_doc_btn = QPushButton("Quitar", self)
        clear_doc_btn.clicked.connect(lambda: self.doc_input.clear())
        doc_row.addWidget(clear_doc_btn)
        layout.addLayout(doc_row)

        # Instrucciones / Prompt del sistema
        prompt_label = QLabel("Rol e instrucciones para la IA (System Prompt):", self)
        prompt_label.setObjectName("metaLabel")
        layout.addWidget(prompt_label)

        # Botones rápidos de plantilla de prompt
        sug_row = QHBoxLayout()
        sug_label = QLabel("Plantillas rápidas:", self)
        sug_label.setObjectName("metaLabel")
        sug_row.addWidget(sug_label)
        for nombre, prompt in SUGERENCIAS_PROMPTS.items():
            btn = QPushButton(nombre, self)
            btn.setObjectName("settingsButton")
            btn.clicked.connect(lambda checked, p=prompt: self.prompt_input.setPlainText(p))
            sug_row.addWidget(btn)
        sug_row.addStretch(1)
        layout.addLayout(sug_row)

        self.prompt_input = QTextEdit(self)
        self.prompt_input.setObjectName("textArea")
        self.prompt_input.setPlaceholderText(
            "Indica cómo debe responder el asistente (tono, longitud máxima, nivel técnico)..."
        )
        self.prompt_input.setMinimumHeight(110)
        layout.addWidget(self.prompt_input)

        # Botones de acción inferiores
        btn_layout = QHBoxLayout()
        btn_layout.setContentsMargins(0, 8, 0, 0)

        if self.preset_id and not self.preset_id.startswith("default_general"):
            delete_btn = QPushButton("Eliminar", self)
            delete_btn.setObjectName("settingsButton")
            delete_btn.setStyleSheet("color: #EF4444;")
            delete_btn.clicked.connect(self._delete_preset)
            btn_layout.addWidget(delete_btn)

        btn_layout.addStretch(1)

        cancel_btn = QPushButton("Cancelar", self)
        cancel_btn.clicked.connect(self.reject)
        btn_layout.addWidget(cancel_btn)

        save_btn = QPushButton("Guardar Preset", self)
        save_btn.setObjectName("actionButton")
        save_btn.clicked.connect(self._save_preset)
        btn_layout.addWidget(save_btn)

        layout.addLayout(btn_layout)
        main_layout.addWidget(self.container)

    def _browse_file(self):
        path, _ = QFileDialog.getOpenFileName(
            self,
            "Seleccionar documento temático",
            self.doc_input.text() or "",
            "Documentos (*.md *.markdown *.pdf *.txt);;Todos (*.*)",
        )
        if path:
            self.doc_input.setText(path)

    def _cargar_datos(self):
        if not self.preset_id:
            return
        preset = self.preset_manager.get_by_id(self.preset_id)
        if not preset:
            return
        self.name_input.setText(preset.get("name", ""))
        self.doc_input.setText(preset.get("document_path", ""))
        self.prompt_input.setPlainText(preset.get("system_prompt", ""))

    def _save_preset(self):
        name = self.name_input.text().strip()
        if not name:
            QMessageBox.warning(self, "Campo requerido", "Por favor ingresa un nombre para el preset.")
            return

        payload: Dict[str, Any] = {
            "name": name,
            "document_path": self.doc_input.text().strip(),
            "system_prompt": self.prompt_input.toPlainText().strip(),
            "extra_notes": ""
        }
        if self.preset_id:
            payload["id"] = self.preset_id

        self.preset_manager.save_preset(payload)
        self.accept()

    def _delete_preset(self):
        reply = QMessageBox.question(
            self,
            "Eliminar Preset",
            f"¿Estás seguro de eliminar el preset '{self.name_input.text()}'?",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No
        )
        if reply == QMessageBox.Yes:
            if self.preset_id:
                self.preset_manager.delete_preset(self.preset_id)
            self.accept()
