"""
Diálogo de activación de licencia para HelPy (Gatekeeper).
Permite visualizar el Hardware ID del equipo y activar la aplicación
mediante una clave autorizada firmada criptográficamente.
"""

from PyQt5.QtWidgets import (
    QDialog, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QLineEdit, QTextEdit, QFrame, QApplication
)
from PyQt5.QtCore import Qt, QTimer
from PyQt5.QtGui import QFont

from app.core.hardware_id import get_machine_id
from app.core.license_manager import license_manager
from app.ui.shared import get_icon, ui_settings, DragMixin
from app.ui.shared.icons import get_color_logo_icon, get_logo_pixmap, set_icon_color
from app.ui.themes import PALETAS, obtener_qss, normalizar_tema

TEMA_POR_DEFECTO = "Slate Minimalist (Clásico)"


class ActivationDialog(DragMixin, QDialog):
    """Diálogo modal que solicita y valida la clave de activación."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Activación de HelPy")
        self.setMinimumSize(540, 460)
        self.setWindowFlags(Qt.Window | Qt.FramelessWindowHint | Qt.WindowStaysOnTopHint)
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setWindowIcon(get_color_logo_icon(64))
        self.setObjectName("activationDialog")

        self._tema_actual = normalizar_tema(ui_settings.get("tema", TEMA_POR_DEFECTO))
        self._hwid = get_machine_id()
        self.activated_payload = None

        self._init_ui()
        self._aplicar_tema()
        self._center_on_screen()

    def _aplicar_tema(self):
        theme_data = PALETAS.get(self._tema_actual, PALETAS["Slate Minimalist (Clásico)"])
        set_icon_color(theme_data["texto"])
        self.setStyleSheet(obtener_qss(self._tema_actual))
        if hasattr(self, "logo_label"):
            self.logo_label.setPixmap(get_logo_pixmap(64, 40))
        self.reload_icons()

    def reload_icons(self):
        if hasattr(self, "close_btn"):
            self.close_btn.setIcon(get_icon("close"))
        if hasattr(self, "copy_hwid_btn"):
            self.copy_hwid_btn.setIcon(get_icon("copy"))

    def cambiar_tema_interfaz(self, nombre_tema: str):
        self._tema_actual = normalizar_tema(nombre_tema)
        self._aplicar_tema()

    def _center_on_screen(self):
        screen = QApplication.primaryScreen().availableGeometry()
        x = screen.x() + int((screen.width() - self.width()) / 2)
        y = screen.y() + int((screen.height() - self.height()) / 2)
        self.move(x, y)

    def _init_ui(self):
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(10, 10, 10, 10)

        # Contenedor con borde y sombra del tema
        self.container = QFrame(self)
        self.container.setObjectName("overlayContainer")
        container_layout = QVBoxLayout(self.container)
        container_layout.setContentsMargins(24, 20, 24, 24)
        container_layout.setSpacing(14)

        # 1. Header con Logo y botón de cerrar
        header_layout = QHBoxLayout()
        header_layout.setSpacing(12)

        self.logo_label = QLabel(self)
        self.logo_label.setPixmap(get_logo_pixmap(64, 40))
        header_layout.addWidget(self.logo_label)

        title_col = QVBoxLayout()
        title_col.setSpacing(2)
        self.title_label = QLabel("Activación de HelPy", self)
        self.title_label.setObjectName("headerTitle")
        title_font = QFont()
        title_font.setPointSize(14)
        title_font.setBold(True)
        self.title_label.setFont(title_font)

        self.subtitle_label = QLabel("Ingresa tu clave de producto autorizada para usar la aplicación", self)
        self.subtitle_label.setObjectName("statusLabel")
        title_col.addWidget(self.title_label)
        title_col.addWidget(self.subtitle_label)
        header_layout.addLayout(title_col, 1)

        self.close_btn = QPushButton(self)
        self.close_btn.setObjectName("edgeButton")
        self.close_btn.setIcon(get_icon("close"))
        self.close_btn.setToolTip("Salir de la aplicación")
        self.close_btn.clicked.connect(self.reject)
        header_layout.addWidget(self.close_btn)

        container_layout.addLayout(header_layout)

        # 2. Bloque de Hardware ID (HWID)
        hwid_box = QFrame(self)
        hwid_box.setObjectName("controlPanel")
        hwid_box_layout = QVBoxLayout(hwid_box)
        hwid_box_layout.setContentsMargins(12, 10, 12, 10)
        hwid_box_layout.setSpacing(6)

        hwid_title_row = QHBoxLayout()
        hwid_title = QLabel("Identificador de este equipo (Hardware ID):", self)
        hwid_title.setStyleSheet("font-size: 11px; font-weight: bold; opacity: 0.85;")
        hwid_title_row.addWidget(hwid_title)
        hwid_box_layout.addLayout(hwid_title_row)

        hwid_input_row = QHBoxLayout()
        hwid_input_row.setSpacing(8)

        self.hwid_display = QLineEdit(self._hwid, self)
        self.hwid_display.setReadOnly(True)
        self.hwid_display.setStyleSheet("font-family: Consolas, monospace; font-size: 13px; font-weight: bold; letter-spacing: 1px;")
        hwid_input_row.addWidget(self.hwid_display, 1)

        self.copy_hwid_btn = QPushButton("Copiar ID", self)
        self.copy_hwid_btn.setIcon(get_icon("copy"))
        self.copy_hwid_btn.setToolTip("Copiar tu Hardware ID al portapapeles")
        self.copy_hwid_btn.clicked.connect(self._copy_hwid_to_clipboard)
        hwid_input_row.addWidget(self.copy_hwid_btn)

        hwid_box_layout.addLayout(hwid_input_row)

        hwid_hint = QLabel("Proporciona este código al administrador si tu clave requiere vinculación a este equipo.", self)
        hwid_hint.setObjectName("metaLabel")
        hwid_hint.setStyleSheet("font-size: 10px;")
        hwid_box_layout.addWidget(hwid_hint)

        container_layout.addWidget(hwid_box)

        # 3. Bloque para ingresar la clave
        key_label = QLabel("Pega tu Clave de Licencia:", self)
        key_label.setStyleSheet("font-size: 12px; font-weight: bold;")
        container_layout.addWidget(key_label)

        self.key_input = QTextEdit(self)
        self.key_input.setPlaceholderText("HELPY-...")
        self.key_input.setFixedHeight(90)
        self.key_input.setStyleSheet("font-family: Consolas, monospace; font-size: 11px;")
        container_layout.addWidget(self.key_input)

        # 4. Mensaje de estado / error
        self.status_msg = QLabel("", self)
        self.status_msg.setWordWrap(True)
        self.status_msg.setStyleSheet("font-size: 11px; padding: 2px;")
        self.status_msg.setVisible(False)
        container_layout.addWidget(self.status_msg)

        # 5. Botones inferiores
        button_row = QHBoxLayout()
        button_row.setSpacing(10)

        self.cancel_btn = QPushButton("Salir", self)
        self.cancel_btn.clicked.connect(self.reject)
        button_row.addWidget(self.cancel_btn)

        button_row.addStretch(1)

        self.activate_btn = QPushButton("Activar HelPy", self)
        self.activate_btn.setObjectName("recordButton")  # toma estilo destacado del tema
        self.activate_btn.clicked.connect(self._on_activate_clicked)
        button_row.addWidget(self.activate_btn)

        container_layout.addLayout(button_row)
        main_layout.addWidget(self.container)

    def _copy_hwid_to_clipboard(self):
        clipboard = QApplication.clipboard()
        clipboard.setText(self._hwid)
        self.copy_hwid_btn.setText("¡Copiado!")
        QTimer.singleShot(1800, lambda: self.copy_hwid_btn.setText("Copiar ID"))

    def _on_activate_clicked(self):
        token = self.key_input.toPlainText().strip()
        if not token:
            self._show_error("Por favor ingresa o pega tu clave de activación.")
            return

        self.activate_btn.setEnabled(False)
        is_valid, msg, payload = license_manager.save_license(token)

        if is_valid:
            self.activated_payload = payload
            user_name = payload.get("user", "Usuario")
            expiry = payload.get("expiry", "never")
            exp_text = "vitalicia" if expiry == "never" else f"válida hasta el {expiry}"

            es_claro = "(Claro)" in self._tema_actual
            color_ok = "#166534" if es_claro else "#4ade80"

            self.status_msg.setStyleSheet(f"color: {color_ok}; font-weight: bold; font-size: 11px;")
            self.status_msg.setText(f"✓ ¡Activación exitosa para {user_name}! ({exp_text})")
            self.status_msg.setVisible(True)

            # Cerrar con éxito tras mostrar confirmación
            QTimer.singleShot(900, self.accept)
        else:
            self.activate_btn.setEnabled(True)
            self._show_error(msg)

    def _show_error(self, message: str):
        es_claro = "(Claro)" in self._tema_actual
        color_err = "#991B1B" if es_claro else "#f87171"
        self.status_msg.setStyleSheet(f"color: {color_err}; font-weight: bold; font-size: 11px;")
        self.status_msg.setText(f"✕ {message}")
        self.status_msg.setVisible(True)
