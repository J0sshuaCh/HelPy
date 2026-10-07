import sounddevice as sd
import soundcard as sc
from PyQt5.QtWidgets import QAction
from PyQt5.QtCore import QObject
from app.utils.logger import get_logger

logger = get_logger(__name__)

class DeviceManager(QObject):
    def __init__(self, assistant, capture_panel, settings, window):
        super().__init__(window)
        self.assistant = assistant
        self.capture_panel = capture_panel
        self.settings = settings
        self.window = window
        
        self.mic_menu = None
        self.sys_menu = None
        self.mic_devices = []
        self.sys_devices = []
        self.mic_labels = []
        self.sys_labels = []
        self.mic_names = []
        self.sys_names = []
        
        # Connect combos
        self.capture_panel.mic_combo.currentIndexChanged.connect(self._on_mic_combo_changed)
        self.capture_panel.sys_combo.currentIndexChanged.connect(self._on_sys_combo_changed)

    def set_menus(self, mic_menu, sys_menu):
        self.mic_menu = mic_menu
        self.sys_menu = sys_menu

    def _get_available_microphones(self):
        """
        Obtiene los micrófonos físicos reales del equipo (sin duplicados ni APIs redundantes),
        de la misma manera limpia que se listan los altavoces/salida del sistema.
        Retorna lista de tuplas: (display_name, sounddevice_index)
        """
        sd_devices = sd.query_devices()
        hostapis = sd.query_hostapis()
        preferred_apis = ['Windows DirectSound', 'MME', 'Windows WASAPI', 'ALSA', 'Core Audio']

        def find_sd_index_for_name(target_name):
            target_clean = target_name.strip().lower()
            candidates = []
            for i, dev in enumerate(sd_devices):
                if dev.get("max_input_channels", 0) <= 0:
                    continue
                dev_name = dev.get("name", "").strip()
                dev_lower = dev_name.lower()
                # Excluir dispositivos virtuales, mappers y endpoints de driver ruidosos
                if any(k in dev_lower for k in [
                    "asignador", "controlador primario", "mapper",
                    "@system32", "mezcla est", "stereo mix"
                ]):
                    continue
                api_name = hostapis[dev.get("hostapi", 0)].get("name", "")
                if api_name == "Windows WDM-KS":
                    continue

                score = 0
                if dev_lower == target_clean:
                    score = 100
                elif target_clean.startswith(dev_lower) or dev_lower.startswith(target_clean):
                    score = 80
                elif dev_lower[:25] in target_clean or target_clean[:25] in dev_lower:
                    score = 60
                elif any(word in dev_lower for word in target_clean.split() if len(word) > 3):
                    score = 40

                if score > 0:
                    priority = preferred_apis.index(api_name) if api_name in preferred_apis else 50
                    candidates.append((score, -priority, i, dev_name, api_name))

            if candidates:
                candidates.sort(reverse=True)
                return candidates[0][2]
            return None

        results = []
        # Enfoque principal: soundcard (mismo proveedor que all_speakers)
        try:
            sc_mics = sc.all_microphones(include_loopback=False)
            for m in sc_mics:
                sd_idx = find_sd_index_for_name(m.name)
                if sd_idx is None and len(sd_devices) > 0:
                    # Intento más permisivo para asociar índice válido de entrada
                    for i, dev in enumerate(sd_devices):
                        if dev.get("max_input_channels", 0) > 0:
                            api_name = hostapis[dev.get("hostapi", 0)].get("name", "")
                            if api_name != "Windows WDM-KS":
                                sd_idx = i
                                break
                if sd_idx is not None:
                    results.append((m.name, sd_idx))
        except Exception:
            logger.debug("No se pudo obtener micrófonos vía soundcard, usando fallback")

        # Fallback si soundcard falló o no devolvió dispositivos
        if not results:
            seen = {}
            for i, dev in enumerate(sd_devices):
                if dev.get("max_input_channels", 0) <= 0:
                    continue
                raw_name = dev.get("name", "").strip()
                dev_lower = raw_name.lower()
                if any(k in dev_lower for k in [
                    "asignador", "controlador primario", "mapper",
                    "@system32", "mezcla est", "stereo mix"
                ]):
                    continue
                api_name = hostapis[dev.get("hostapi", 0)].get("name", "")
                if api_name == "Windows WDM-KS":
                    continue
                priority = preferred_apis.index(api_name) if api_name in preferred_apis else 50
                if raw_name not in seen or priority < seen[raw_name][1]:
                    seen[raw_name] = (i, priority)
            for name, (idx, _) in seen.items():
                results.append((name, idx))

        return results

    def refresh(self):
        if self.mic_menu:
            self.mic_menu.clear()
        if self.sys_menu:
            self.sys_menu.clear()
            
        self.capture_panel.mic_combo.blockSignals(True)
        self.capture_panel.sys_combo.blockSignals(True)
        
        self.capture_panel.mic_combo.clear()
        self.capture_panel.sys_combo.clear()
        self.mic_devices = []
        self.sys_devices = []
        self.mic_labels = []
        self.sys_labels = []
        self.mic_names = []
        self.sys_names = []

        try:
            # 1. Micrófonos físicos limpios
            for name, dev_idx in self._get_available_microphones():
                combo_label = f"Micrófono: {name}"
                if self.mic_menu:
                    action = QAction(combo_label, self.window)
                    action.triggered.connect(lambda checked, idx=dev_idx: self.set_mic_device(idx))
                    self.mic_menu.addAction(action)
                self.capture_panel.mic_combo.addItem(combo_label)
                self.mic_devices.append(dev_idx)
                self.mic_labels.append(combo_label)
                self.mic_names.append(name)

            # 2. Salidas de audio físicas limpias
            speakers = sc.all_speakers()
            for i, s in enumerate(speakers):
                label = f"Salida: {s.name}"
                if self.sys_menu:
                    action = QAction(label, self.window)
                    action.triggered.connect(lambda checked, idx=i: self.set_sys_device(idx))
                    self.sys_menu.addAction(action)
                self.capture_panel.sys_combo.addItem(label)
                self.sys_devices.append(i)
                self.sys_labels.append(label)
                self.sys_names.append(s.name)
        except Exception:
            logger.exception("Error al enumerar dispositivos de audio")

        self.capture_panel.mic_combo.blockSignals(False)
        self.capture_panel.sys_combo.blockSignals(False)
        self._update_device_tooltips()
        self.sync_device_selection()
        self.window._update_capture_mode_warning()

    def set_mic_device(self, device_index: int):
        self.assistant.set_devices(device_index, self.assistant.transcriber.system_device_index)
        self.window._set_status_safe(self._label_for(self.mic_devices, self.mic_labels, device_index, "Micrófono"))
        self.settings.set("mic_device_index", device_index)
        if device_index in self.mic_devices:
            idx = self.mic_devices.index(device_index)
            if idx < len(self.mic_names):
                self.settings.set("mic_device_name", self.mic_names[idx])
        self.sync_device_selection()
        self.window._update_capture_mode_warning()

    def set_sys_device(self, device_index: int):
        self.assistant.set_devices(self.assistant.transcriber.mic_device_index, device_index)
        self.window._set_status_safe(self._label_for(self.sys_devices, self.sys_labels, device_index, "Salida"))
        self.settings.set("system_device_index", device_index)
        if device_index in self.sys_devices:
            idx = self.sys_devices.index(device_index)
            if idx < len(self.sys_names):
                self.settings.set("system_device_name", self.sys_names[idx])
        self.sync_device_selection()
        self.window._update_capture_mode_warning()

    def _label_for(self, indices, labels, device_index, fallback):
        for idx, label in zip(indices, labels):
            if idx == device_index:
                return label
        return f"{fallback}: {device_index}"

    def sync_device_selection(self):
        mic_index = self.assistant.transcriber.mic_device_index
        sys_index = self.assistant.transcriber.system_device_index
        saved_mic_name = self.settings.get("mic_device_name")
        saved_sys_name = self.settings.get("system_device_name")

        if mic_index in self.mic_devices:
            self.capture_panel.mic_combo.blockSignals(True)
            self.capture_panel.mic_combo.setCurrentIndex(self.mic_devices.index(mic_index))
            self.capture_panel.mic_combo.blockSignals(False)
        elif saved_mic_name and saved_mic_name in self.mic_names:
            idx = self.mic_names.index(saved_mic_name)
            self.capture_panel.mic_combo.blockSignals(True)
            self.capture_panel.mic_combo.setCurrentIndex(idx)
            self.capture_panel.mic_combo.blockSignals(False)
            self.set_mic_device(self.mic_devices[idx])
        elif self.mic_devices:
            self.capture_panel.mic_combo.blockSignals(True)
            self.capture_panel.mic_combo.setCurrentIndex(0)
            self.capture_panel.mic_combo.blockSignals(False)
            self.set_mic_device(self.mic_devices[0])

        if sys_index in self.sys_devices:
            self.capture_panel.sys_combo.blockSignals(True)
            self.capture_panel.sys_combo.setCurrentIndex(self.sys_devices.index(sys_index))
            self.capture_panel.sys_combo.blockSignals(False)
        elif saved_sys_name and saved_sys_name in self.sys_names:
            idx = self.sys_names.index(saved_sys_name)
            self.capture_panel.sys_combo.blockSignals(True)
            self.capture_panel.sys_combo.setCurrentIndex(idx)
            self.capture_panel.sys_combo.blockSignals(False)
            self.set_sys_device(self.sys_devices[idx])
        elif self.sys_devices:
            self.capture_panel.sys_combo.blockSignals(True)
            self.capture_panel.sys_combo.setCurrentIndex(0)
            self.capture_panel.sys_combo.blockSignals(False)
            self.set_sys_device(self.sys_devices[0])

    def _update_device_tooltips(self):
        self.capture_panel.mic_combo.setToolTip(self.capture_panel.mic_combo.currentText())
        self.capture_panel.sys_combo.setToolTip(self.capture_panel.sys_combo.currentText())

    def _on_mic_combo_changed(self, index):
        if index < 0 or index >= len(self.mic_devices):
            return
        self._update_device_tooltips()
        self.set_mic_device(self.mic_devices[index])

    def _on_sys_combo_changed(self, index):
        if index < 0 or index >= len(self.sys_devices):
            return
        self._update_device_tooltips()
        self.set_sys_device(self.sys_devices[index])

    def system_audio_available(self) -> bool:
        try:
            return len(sc.all_speakers()) > 0
        except Exception:
            return False

    def mic_available(self) -> bool:
        if self.mic_devices:
            return True
        try:
            return len(sc.all_microphones(include_loopback=False)) > 0
        except Exception:
            return False
