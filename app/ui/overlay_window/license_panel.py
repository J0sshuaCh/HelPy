"""
Panel de información y gestión de licencia dentro del diálogo de Preferencias.
"""

from PyQt5.QtWidgets import (
    QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton,
    QFrame, QApplication, QMessageBox, QLineEdit
)
from PyQt5.QtCore import Qt, QTimer
from PyQt5.QtGui import QFont

from app.core.hardware_id import get_machine_id
from app.core.license_manager import license_manager
from app.ui.shared import get_icon


class LicenseInfoPanel(QWidget):
    """Panel embebible que muestra el estado de la licencia y permite renovarla."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("licenseInfoPanel")
        self._init_ui()
        self.refresh_license_info()

    def _init_ui(self):
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(12)

        # 1. Título de la sección
        title_row = QHBoxLayout()
        title_label = QLabel("Licencia de HelPy", self)
        title_label.setObjectName("sectionTitle")
        title_font = QFont()
        title_font.setPointSize(12)
        title_font.setBold(True)
        title_label.setFont(title_font)
        title_row.addWidget(title_label)
        title_row.addStretch(1)
        layout.addLayout(title_row)

        # 2. Tarjeta con detalles de la licencia
        self.card = QFrame(self)
        self.card.setObjectName("controlPanel")
        card_layout = QVBoxLayout(self.card)
        card_layout.setContentsMargins(16, 14, 16, 14)
        card_layout.setSpacing(10)

        # Fila: Estado de la licencia
        self.status_label = QLabel(self.card)
        self.status_label.setStyleSheet("font-size: 13px; font-weight: bold;")
        card_layout.addWidget(self.status_label)

        # Fila: Titular
        self.user_label = QLabel(self.card)
        self.user_label.setStyleSheet("font-size: 12px;")
        card_layout.addWidget(self.user_label)

        # Fila: Plan
        self.plan_label = QLabel(self.card)
        self.plan_label.setStyleSheet("font-size: 12px;")
        card_layout.addWidget(self.plan_label)

        # Fila: Vigencia
        self.expiry_label = QLabel(self.card)
        self.expiry_label.setStyleSheet("font-size: 12px;")
        card_layout.addWidget(self.expiry_label)

        # Fila: Hardware ID de la máquina actual
        hwid_container = QVBoxLayout()
        hwid_container.setSpacing(4)
        hwid_label = QLabel("Identificador de este equipo (Hardware ID):", self.card)
        hwid_label.setStyleSheet("font-size: 11px; font-weight: bold; opacity: 0.85;")
        hwid_container.addWidget(hwid_label)

        hwid_row = QHBoxLayout()
        hwid_row.setSpacing(8)

        self.hwid_display = QLineEdit(get_machine_id(), self.card)
        self.hwid_display.setReadOnly(True)
        self.hwid_display.setStyleSheet("font-family: Consolas, monospace; font-size: 12px;")
        hwid_row.addWidget(self.hwid_display, 1)

        self.copy_hwid_btn = QPushButton("Copiar ID", self.card)
        self.copy_hwid_btn.setIcon(get_icon("copy"))
        self.copy_hwid_btn.clicked.connect(self._copy_hwid)
        hwid_row.addWidget(self.copy_hwid_btn)

        hwid_container.addLayout(hwid_row)
        card_layout.addLayout(hwid_container)

        layout.addWidget(self.card)

        # 3. Botones de acción
        action_row = QHBoxLayout()
        action_row.setSpacing(10)

        self.renew_btn = QPushButton("Cambiar / Renovar clave", self)
        self.renew_btn.setIcon(get_icon("refresh"))
        self.renew_btn.clicked.connect(self._open_activation_dialog)
        action_row.addWidget(self.renew_btn)

        self.deactivate_btn = QPushButton("Desactivar", self)
        self.deactivate_btn.clicked.connect(self._confirm_deactivation)
        action_row.addWidget(self.deactivate_btn)

        action_row.addStretch(1)
        layout.addLayout(action_row)

    def _copy_hwid(self):
        clipboard = QApplication.clipboard()
        clipboard.setText(get_machine_id())
        self.copy_hwid_btn.setText("¡Copiado!")
        QTimer.singleShot(1800, lambda: self.copy_hwid_btn.setText("Copiar ID"))

    def refresh_license_info(self):
        """Lee el estado actual de la licencia y actualiza las etiquetas."""
        is_valid, msg, payload = license_manager.load_stored_license()

        if is_valid and payload:
            self.status_label.setText("● Estado: Licencia Activa y Verificada")
            self.status_label.setStyleSheet("color: #4ade80; font-size: 13px; font-weight: bold;")

            user = payload.get("user", "Usuario")
            self.user_label.setText(f"Titular: {user}")

            plan = payload.get("plan", "pro").upper()
            self.plan_label.setText(f"Nivel de Plan: {plan}")

            expiry = payload.get("expiry", "never")
            days = payload.get("days_remaining", -1)
            if expiry == "never":
                self.expiry_label.setText("Vencimiento: Permanente (Licencia Vitalicia)")
            else:
                self.expiry_label.setText(f"Vencimiento: {expiry} ({days} días restantes)")

            self.deactivate_btn.setEnabled(True)
        else:
            self.status_label.setText("● Estado: Sin licencia activa o expirada")
            self.status_label.setStyleSheet("color: #f87171; font-size: 13px; font-weight: bold;")
            self.user_label.setText("Titular: No registrado")
            self.plan_label.setText("Nivel de Plan: Ninguno")
            self.expiry_label.setText(f"Detalle: {msg}")
            self.deactivate_btn.setEnabled(False)

    def _open_activation_dialog(self):
        from app.ui.activation_dialog import ActivationDialog
        dialog = ActivationDialog(self.window())
        if dialog.exec_() == ActivationDialog.Accepted:
            self.refresh_license_info()

    def _confirm_deactivation(self):
        reply = QMessageBox.question(
            self,
            "Desactivar Licencia",
            "¿Estás seguro de que deseas desactivar la licencia de este equipo?\n"
            "La próxima vez que abras HelPy, se te solicitará una clave para ingresar.",
            QMessageBox.Yes | QMessageBox.No,
            QMessageBox.No
        )
        if reply == QMessageBox.Yes:
            license_manager.remove_license()
            self.refresh_license_info()
