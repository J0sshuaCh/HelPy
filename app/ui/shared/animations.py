from PyQt5.QtCore import QVariantAnimation, QEasingCurve
from app.ui.shared.icons import get_icon


class AnimatedCollapseMixin:
    """Smooth collapse/expand animation for container widgets."""

    def _setup_collapse_animation(self, container, edge_button, duration=300):
        self._anim_container = container
        self._anim_edge_button = edge_button
        self._anim = QVariantAnimation(self)
        self._anim.setDuration(duration)
        self._anim.setEasingCurve(QEasingCurve.OutCubic)
        self._anim.valueChanged.connect(self._on_collapse_anim_step)
        self._anim.finished.connect(self._on_collapse_anim_finished)
        self._animating_collapse = False
        self._anim_header_height = 0

        if getattr(self, "is_collapsed", False):
            self._anim_container.setVisible(False)
            self._anim_container.setMaximumHeight(0)
            target_h = self._header_height()
            self.setFixedHeight(target_h)
            self._anim_edge_button.setIcon(get_icon("expand"))

    def _header_height(self):
        """Calcula la altura exacta de la cabecera / chrome que debe permanecer visible."""
        header_widget = getattr(self, "header_area", None)
        if header_widget is None and self.layout() is not None:
            # Buscar el widget en el layout antes del contenedor
            for idx in range(self.layout().count()):
                item = self.layout().itemAt(idx)
                w = item.widget() if item is not None else None
                if w and w is not self._anim_container:
                    header_widget = w
                    break

        margins = self.layout().contentsMargins() if self.layout() is not None else None
        margin_h = (margins.top() + margins.bottom()) if margins else 0
        spacing = self.layout().spacing() if self.layout() is not None else 0

        if header_widget is not None and header_widget.isVisible():
            h = header_widget.sizeHint().height() or header_widget.height()
            return max(1, h + margin_h)

        if self._anim_container.isVisible():
            return max(1, self.height() - self._anim_container.height())
        return max(1, self.height())

    def _on_collapse_anim_step(self, value):
        val = int(value)
        self._anim_container.setFixedHeight(val)
        if self._animating_collapse and val <= 2:
            self._anim_container.setVisible(False)
        elif not self._anim_container.isVisible() and val > 0:
            self._anim_container.setVisible(True)

        target_total_h = int(self._anim_header_height + val)
        self.setFixedHeight(target_total_h)

    def _on_collapse_anim_finished(self):
        if self.is_collapsed:
            self._anim_container.setVisible(False)
            self._anim_container.setMaximumHeight(0)
            self._anim_container.setMinimumHeight(0)
            self.setFixedHeight(int(self._anim_header_height))
        else:
            self._anim_container.setVisible(True)
            self._anim_container.setMinimumHeight(0)
            self._anim_container.setMaximumHeight(16777215)
            # Liberar la restricción de altura fija de la ventana principal para permitir auto-ajuste
            self.setMinimumHeight(0)
            self.setMaximumHeight(16777215)
            self.adjustSize()
        self._animating_collapse = False

    def _animate_toggle_collapsed(self):
        self._anim.stop()
        self._anim_header_height = self._header_height()
        self.is_collapsed = not self.is_collapsed
        self._animating_collapse = self.is_collapsed

        if not self.is_collapsed:
            self._anim_container.setVisible(True)
            self._anim_container.setMinimumHeight(0)
            self._anim_container.setMaximumHeight(16777215)
            # Medir la altura requerida por el contenido
            target = self._anim_container.sizeHint().height()
            if target <= 0:
                target = 250
            self._anim_container.setFixedHeight(0)
            self.setFixedHeight(int(self._anim_header_height))
            self._anim.setStartValue(0)
            self._anim.setEndValue(target)
        else:
            start = self._anim_container.height()
            if start <= 0:
                start = self._anim_container.sizeHint().height()
            self._anim_container.setFixedHeight(start)
            self.setFixedHeight(int(self._anim_header_height + start))
            self._anim.setStartValue(start)
            self._anim.setEndValue(0)

        self._anim_edge_button.setIcon(
            get_icon("expand" if self.is_collapsed else "collapse")
        )
        self._anim.start()

