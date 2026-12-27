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
        app.processEvents()
        compact_h = window.height()
        self.assertLess(compact_h, normal_h)
        self.assertEqual(window.container.width(), window.width())
        window.toggle_compact_mode()
        app.processEvents()
        self.assertEqual(window.height(), normal_h)
        self.assertEqual(window.container.width(), window.width())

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

    def test_transcription_editable_and_manual_send(self):
        from unittest.mock import patch
        window = OverlayWindow()
        self.assertFalse(window.text_display.transcription_text.isReadOnly())
        self.assertFalse(window.recording_panel.send_button.isEnabled())

        # Escribir pregunta manualmente habilita "Enviar a IA"
        window.text_display.transcription_text.setPlainText("  ¿Qué es LSDFS?  ")
        self.assertTrue(window.recording_panel.send_button.isEnabled())

        with patch.object(window.assistant, "send_buffer_to_llm") as mock_send:
            window._on_send_clicked()
            mock_send.assert_called_once_with("¿Qué es LSDFS?")

            # Ctrl+Enter desde el cuadro también envía el texto editado
            mock_send.reset_mock()
            window.text_display.transcription_text.setPlainText("Pregunta editada")
            ctrl_enter = QKeyEvent(QKeyEvent.KeyPress, Qt.Key_Return, Qt.ControlModifier)
            QApplication.sendEvent(window.text_display.transcription_text, ctrl_enter)
            mock_send.assert_called_once_with("Pregunta editada")

        # Limpiar texto deshabilita nuevamente el botón
        window.text_display.transcription_text.setPlainText("   ")
        self.assertFalse(window.recording_panel.send_button.isEnabled())

    def test_send_buffer_to_llm_accepts_manual_text_without_audio_buffer(self):
        from unittest.mock import MagicMock
        window = OverlayWindow()
        fake_llm = MagicMock()
        fake_llm.ask.return_value = "Respuesta manual"
        del fake_llm.ask_stream  # usar path síncrono ask()
        window.assistant.llm = fake_llm
        window.assistant.transcriber.clear_buffer()

        done = []
        window.assistant.on_llm_result(lambda r: done.append(r))
        window.assistant.send_buffer_to_llm("Pregunta escrita manualmente")
        for _ in range(50):
            if done:
                break
            import time
            time.sleep(0.02)
            app.processEvents()

        fake_llm.ask.assert_called_once_with("Pregunta escrita manualmente")
        self.assertEqual(done, ["Respuesta manual"])

    def test_compact_mode_expands_llm_response_height(self):
        window = OverlayWindow()
        window.show()
        if window.is_collapsed:
            window.toggle_collapsed()
            while window._anim.state() != 0:
                app.processEvents()
        if window.compact_mode:
            window.toggle_compact_mode()

        long_md = "\n".join(f"* **Punto {i}:** Detalle largo del punto {i}." for i in range(25))
        window._set_llm_safe(long_md)
        app.processEvents()

        expanded_llm_h = window.text_display.llm_text.height()
        self.assertEqual(expanded_llm_h, window.text_display.llm_max_height)

        # Al pasar a modo compacto debe aprovechar el espacio ahorrado para mostrar más respuesta
        window.toggle_compact_mode()
        app.processEvents()
        compact_llm_h = window.text_display.llm_text.height()
        self.assertGreater(compact_llm_h, expanded_llm_h)
        self.assertLessEqual(compact_llm_h, window._llm_max_height())

        # Al volver a modo expandido regresa al tope normal
        window.toggle_compact_mode()
        app.processEvents()
        self.assertEqual(window.text_display.llm_text.height(), expanded_llm_h)

    def test_clear_conversation_button_clears_history_and_response(self):
        window = OverlayWindow()
        window.assistant.history.add_exchange("pregunta", "respuesta")
        window.text_display.set_llm_markdown("**Respuesta**")
        window.text_display.clear_conversation_button.click()
        app.processEvents()
        self.assertTrue(window.assistant.history.is_empty())
        self.assertEqual(window.text_display.llm_text.toPlainText(), "")

    def test_context_panel_clear_history_helper(self):
        window = OverlayWindow()
        window.assistant.history.add_exchange("pregunta", "respuesta")
        window.context_panel._clear_conversation_history()
        self.assertTrue(window.assistant.history.is_empty())

    def test_applying_preset_clears_history(self):
        window = OverlayWindow()
        window.assistant.history.add_exchange("pregunta", "respuesta")
        window.context_panel._apply_current_preset(silent=True)
        self.assertTrue(window.assistant.history.is_empty())

if __name__ == '__main__':
    unittest.main()
