import sys
import unittest
from unittest.mock import MagicMock, patch
from PyQt5.QtWidgets import QApplication

from app.ui.overlay_window.device_manager import DeviceManager

app = QApplication.instance() or QApplication(sys.argv)

class DummyTranscriber:
    def __init__(self):
        self.mic_device_index = None
        self.system_device_index = None

    def set_devices(self, mic_idx, sys_idx):
        self.mic_device_index = mic_idx
        self.system_device_index = sys_idx

class DummyAssistant:
    def __init__(self):
        self.transcriber = DummyTranscriber()

    def set_devices(self, mic_idx, sys_idx):
        self.transcriber.set_devices(mic_idx, sys_idx)

class DummyCombo:
    def __init__(self):
        self._items = []
        self._index = -1
        self._tooltip = ""
        self.signals_blocked = False
        self.currentIndexChanged = MagicMock()

    def clear(self):
        self._items.clear()
        self._index = -1

    def addItem(self, text):
        self._items.append(text)
        if self._index == -1:
            self._index = 0

    def blockSignals(self, b):
        self.signals_blocked = b

    def setCurrentIndex(self, idx):
        self._index = idx

    def currentIndex(self):
        return self._index

    def currentText(self):
        if 0 <= self._index < len(self._items):
            return self._items[self._index]
        return ""

    def count(self):
        return len(self._items)

    def setToolTip(self, text):
        self._tooltip = text

class DummyCapturePanel:
    def __init__(self):
        self.mic_combo = DummyCombo()
        self.sys_combo = DummyCombo()

class DummySettings:
    def __init__(self, data=None):
        self.data = data or {}

    def get(self, key, default=None):
        return self.data.get(key, default)

    def set(self, key, value):
        self.data[key] = value

class DummyWindow:
    def __init__(self):
        self.status = ""

    def _set_status_safe(self, status):
        self.status = status

    def _update_capture_mode_warning(self):
        pass

class TestDeviceManager(unittest.TestCase):
    def setUp(self):
        self.assistant = DummyAssistant()
        self.capture_panel = DummyCapturePanel()
        self.settings = DummySettings()
        self.window = DummyWindow()
        self.dm = DeviceManager(self.assistant, self.capture_panel, self.settings, None)
        self.dm.window = self.window

    def test_clean_microphones_enumeration(self):
        mock_sc_mics = [
            MagicMock(name="Microphone", spec=["name", "isloopback"]),
            MagicMock(name="Microphone", spec=["name", "isloopback"]),
        ]
        mock_sc_mics[0].name = "Micrófono USB (PnP)"
        mock_sc_mics[0].isloopback = False
        mock_sc_mics[1].name = "Micrófono (TE-9072)"
        mock_sc_mics[1].isloopback = False

        mock_sd_devices = [
            {"name": "Asignador de sonido Microsoft - Input", "max_input_channels": 2, "hostapi": 0},
            {"name": "Micrófono (TE-9072)", "max_input_channels": 2, "hostapi": 0},
            {"name": "Micrófono USB (PnP)", "max_input_channels": 1, "hostapi": 0},
            {"name": "Controlador primario de captura de sonido", "max_input_channels": 2, "hostapi": 1},
            {"name": "Micrófono (TE-9072)", "max_input_channels": 2, "hostapi": 1},
            {"name": "Micrófono USB (PnP)", "max_input_channels": 1, "hostapi": 1},
            {"name": "Mezcla estéreo (Realtek)", "max_input_channels": 2, "hostapi": 3},
            {"name": "Auriculares (@System32\\drivers)", "max_input_channels": 1, "hostapi": 3},
        ]
        mock_hostapis = [
            {"name": "MME"},
            {"name": "Windows DirectSound"},
            {"name": "Windows WASAPI"},
            {"name": "Windows WDM-KS"},
        ]

        with patch("soundcard.all_microphones", return_value=mock_sc_mics), \
             patch("sounddevice.query_devices", return_value=mock_sd_devices), \
             patch("sounddevice.query_hostapis", return_value=mock_hostapis):
            mics = self.dm._get_available_microphones()
            self.assertEqual(len(mics), 2)
            # Verifica que no contenga el asignador ni controladores primarios
            names = [m[0] for m in mics]
            self.assertIn("Micrófono USB (PnP)", names)
            self.assertIn("Micrófono (TE-9072)", names)
            # Verifica que seleccione DirectSound (índice 5 y 4) preferido sobre MME (índice 2 y 1)
            indices = [m[1] for m in mics]
            self.assertEqual(indices, [5, 4])

    def test_refresh_populates_combos_symmetrically(self):
        mock_sc_mics = [
            MagicMock(name="Microphone", spec=["name", "isloopback"]),
        ]
        mock_sc_mics[0].name = "Micrófono Principal"
        mock_sc_mics[0].isloopback = False

        mock_sc_speakers = [
            MagicMock(name="Speaker", spec=["name"]),
            MagicMock(name="Speaker", spec=["name"]),
        ]
        mock_sc_speakers[0].name = "Altavoces Realtek"
        mock_sc_speakers[1].name = "Auriculares USB"

        mock_sd_devices = [
            {"name": "Micrófono Principal", "max_input_channels": 1, "hostapi": 0},
        ]
        mock_hostapis = [{"name": "MME"}]

        with patch("soundcard.all_microphones", return_value=mock_sc_mics), \
             patch("soundcard.all_speakers", return_value=mock_sc_speakers), \
             patch("sounddevice.query_devices", return_value=mock_sd_devices), \
             patch("sounddevice.query_hostapis", return_value=mock_hostapis):
            self.dm.refresh()

            # Solo debe haber 1 micrófono y 2 salidas, sin spam de APIs
            self.assertEqual(self.capture_panel.mic_combo.count(), 1)
            self.assertEqual(self.capture_panel.sys_combo.count(), 2)

            self.assertEqual(self.capture_panel.mic_combo._items[0], "Micrófono: Micrófono Principal")
            self.assertEqual(self.capture_panel.sys_combo._items[0], "Salida: Altavoces Realtek")
            self.assertEqual(self.capture_panel.sys_combo._items[1], "Salida: Auriculares USB")

    def test_fallback_when_soundcard_empty(self):
        mock_sd_devices = [
            {"name": "Asignador de sonido Microsoft - Input", "max_input_channels": 2, "hostapi": 0},
            {"name": "Micrófono Real", "max_input_channels": 1, "hostapi": 0},
            {"name": "Micrófono Real", "max_input_channels": 1, "hostapi": 1},
        ]
        mock_hostapis = [
            {"name": "MME"},
            {"name": "Windows DirectSound"},
        ]

        with patch("soundcard.all_microphones", return_value=[]), \
             patch("sounddevice.query_devices", return_value=mock_sd_devices), \
             patch("sounddevice.query_hostapis", return_value=mock_hostapis):
            mics = self.dm._get_available_microphones()
            self.assertEqual(len(mics), 1)
            self.assertEqual(mics[0][0], "Micrófono Real")
            self.assertEqual(mics[0][1], 2) # DirectSound preferido

if __name__ == '__main__':
    unittest.main()
