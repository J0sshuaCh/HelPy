import sys
import unittest
from PyQt5.QtWidgets import QApplication
from PyQt5.QtCore import Qt
from PyQt5.QtGui import QKeyEvent
from app.ui.overlay_window import OverlayWindow

app = QApplication.instance() or QApplication(sys.argv)

class TestOverlayWindow(unittest.TestCase):
    def test_overlay_window_instantiation(self):
        window = OverlayWindow()
        self.assertIsNotNone(window)
        self.assertEqual(window.position_mode, "right")
        
    def test_window_positioning_modes(self):
        window = OverlayWindow()
        screen = QApplication.primaryScreen().availableGeometry()
        window.set_position_mode("right")
        self.assertEqual(window.position_mode, "right")
        self.assertEqual(window.x(), screen.x() + screen.width() - window.width() - 20)
        self.assertEqual(window.y(), screen.y() + 20)

        window.set_position_mode("left")
        self.assertEqual(window.position_mode, "left")
        self.assertEqual(window.x(), screen.x() + 20)
        self.assertEqual(window.y(), screen.y() + 20)
        
    def test_collapse_expand(self):
        window = OverlayWindow()
        window.show()
        # Asegurar estado expandido inicial para la prueba
        if window.is_collapsed:
            window.toggle_collapsed()
            while window._anim.state() != 0:
                app.processEvents()
        
        self.assertFalse(window.is_collapsed)
        self.assertTrue(window.container.isVisible())
        
        # Colapsar
        window.toggle_collapsed()
        while window._anim.state() != 0:
            app.processEvents()
        self.assertTrue(window.is_collapsed)
        self.assertFalse(window.container.isVisible())
        self.assertEqual(window.height(), window._header_height())
        
        # Expandir nuevamente
        window.toggle_collapsed()
        while window._anim.state() != 0:
            app.processEvents()
        self.assertFalse(window.is_collapsed)
        self.assertTrue(window.container.isVisible())
        self.assertGreater(window.height(), window._header_height())

    def test_compact_mode_immediate_resize(self):
        window = OverlayWindow()
        window.show()
        if window.is_collapsed:
            window.toggle_collapsed()
            while window._anim.state() != 0:
                app.processEvents()
        if window.compact_mode:
            window.toggle_compact_mode()
        normal_h = window.height()
        window.toggle_compact_mode()
        compact_h = window.height()
        self.assertLess(compact_h, normal_h)
        window.toggle_compact_mode()
        self.assertEqual(window.height(), normal_h)

    def test_accessibility_names_set(self):
        window = OverlayWindow()
        self.assertTrue(len(window.header_area.compact_button.accessibleName()) > 0)
        self.assertTrue(len(window.header_area.settings_button.accessibleName()) > 0)
        self.assertTrue(len(window.header_area.edge_button.accessibleName()) > 0)
        self.assertTrue(len(window.recording_panel.record_button.accessibleName()) > 0)
        self.assertTrue(len(window.text_display.copy_transcription_button.accessibleName()) > 0)
        self.assertTrue(len(window.text_display.copy_llm_button.accessibleName()) > 0)

    def test_preferences_dialog_escape_closes(self):
        window = OverlayWindow()
        window.open_preferences()
        self.assertTrue(window.preferences_dialog.isVisible())
        # Simulate pressing Escape on the preferences dialog
        event = QKeyEvent(QKeyEvent.KeyPress, Qt.Key_Escape, Qt.NoModifier)
        window.preferences_dialog.keyPressEvent(event)
        self.assertFalse(window.preferences_dialog.isVisible())

    def test_audio_level_safe_signal(self):
        window = OverlayWindow()
        # Verify signal connection updates VU meter on Qt main thread safely
        window.audio_level_received.emit(0.75)
        self.assertAlmostEqual(window.recording_panel.vu_meter._level, 0.75)

    def test_llm_response_renders_markdown(self):
        window = OverlayWindow()
        md = "### **Puntos clave**\n\n*   **Cálculo:** `activos() * ANCHO`\n*   *Nota*"
        window._set_llm_safe(md)
        plain = window.text_display.llm_text.toPlainText()
        self.assertIn("Puntos clave", plain)
        self.assertIn("Cálculo: activos() * ANCHO", plain)
        self.assertNotIn("###", plain)
        self.assertNotIn("**", plain)
        self.assertEqual(window.text_display._llm_raw_markdown, md)

    def test_llm_streaming_chunks_accumulate_and_render_markdown(self):
        window = OverlayWindow()
        window._set_llm_chunk_safe("")
        window._set_llm_chunk_safe("### Título\n\n")
        window._set_llm_chunk_safe("* **Item:** valor")
        window.text_display._render_llm_markdown()
        plain = window.text_display.llm_text.toPlainText()
        self.assertIn("Título", plain)
        self.assertIn("Item: valor", plain)
        self.assertNotIn("###", plain)
        self.assertNotIn("**", plain)

        window._set_llm_chunk_safe("")
        self.assertEqual(window.text_display.llm_text.toPlainText(), "")
        self.assertEqual(window.text_display._llm_raw_markdown, "")

    def test_llm_streaming_inserts_incrementally_and_final_markdown_once(self):
        window = OverlayWindow()
        window._set_llm_chunk_safe("")
        window._set_llm_chunk_safe("**Hola** ")
        window._set_llm_chunk_safe("mundo")
        # Durante el streaming se inserta texto plano incremental (sin setMarkdown)
        self.assertIn("**Hola** mundo", window.text_display.llm_text.toPlainText())
        # Al finalizar se aplica el Markdown renderizado una sola vez
        window._set_llm_safe("**Hola** mundo")
        plain = window.text_display.llm_text.toPlainText()
        self.assertIn("Hola mundo", plain)
        self.assertNotIn("**", plain)

if __name__ == '__main__':
    unittest.main()
