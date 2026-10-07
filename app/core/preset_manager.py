import json
import os
import uuid
from typing import List, Dict, Any, Optional

from app.utils.path_utils import writable_config_path
from app.utils.logger import get_logger

logger = get_logger(__name__)

DEFAULT_PRESETS: List[Dict[str, Any]] = [
    {
        "id": "default_general",
        "name": "General",
        "description": "Asistente estándar conciso y amigable.",
        "system_prompt": "Eres un asistente virtual útil, amigable y que responde en español de forma concisa.",
        "document_path": "",
        "extra_notes": ""
    },
    {
        "id": "default_examen",
        "name": "🎓 Examen / Clase",
        "description": "Respuestas directas y técnicas ante preguntas de profesores o exámenes.",
        "system_prompt": (
            "Eres un asistente de apoyo académico de alta precisión. Responde preguntas del profesor o evaluador "
            "de forma directa, técnica y rigurosa en español. Ve directo al grano en un máximo de 2 a 3 oraciones, "
            "sin introducciones de cortesía ni rodeos. Utiliza las definiciones exactas del contexto proporcionado."
        ),
        "document_path": "",
        "extra_notes": ""
    },
    {
        "id": "default_exposicion",
        "name": "🎙️ Exposición / Teleprompter",
        "description": "Apoyo de oratoria y recordatorio de puntos clave de tu presentación.",
        "system_prompt": (
            "Eres un apuntador y asistente de oratoria. Ayuda al expositor recordando puntos clave, "
            "cifras, argumentos principales y transiciones basados en el guion y material de la presentación. "
            "Sé sintético y entrega viñetas fáciles de leer rápidamente."
        ),
        "document_path": "",
        "extra_notes": ""
    },
    {
        "id": "default_ventas",
        "name": "💼 Pitch / Negocios",
        "description": "Manejo de objeciones y propuesta de valor concisa.",
        "system_prompt": (
            "Eres un asesor de ventas y negociación. Responde objeciones con claridad, destacando beneficios, "
            "propuesta de valor y argumentos sólidos de forma breve y persuasiva."
        ),
        "document_path": "",
        "extra_notes": ""
    }
]


class PresetManager:
    """Gestiona los perfiles y presets temáticos de contexto para el asistente."""

    def __init__(self, filename: str = "presets.json"):
        self.filename = filename
        self._presets: List[Dict[str, Any]] = []
        self._active_preset_id: str = "default_general"
        self._load()

    def _config_path(self) -> str:
        return writable_config_path(self.filename)

    def _load(self):
        path = self._config_path()
        if not os.path.exists(path):
            self._presets = [dict(p) for p in DEFAULT_PRESETS]
            self._active_preset_id = "default_general"
            self._save()
            return

        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
                if isinstance(data, dict):
                    self._presets = data.get("presets", [])
                    self._active_preset_id = data.get("active_id", "default_general")
                elif isinstance(data, list):
                    self._presets = data
                    self._active_preset_id = "default_general"
        except (OSError, json.JSONDecodeError):
            logger.exception("Error al leer presets.json, cargando valores por defecto")
            self._presets = [dict(p) for p in DEFAULT_PRESETS]
            self._active_preset_id = "default_general"

        if not self._presets:
            self._presets = [dict(p) for p in DEFAULT_PRESETS]

        # Asegurar que active_id exista
        if not any(p.get("id") == self._active_preset_id for p in self._presets):
            self._active_preset_id = self._presets[0].get("id", "default_general")

    def _save(self):
        path = self._config_path()
        folder = os.path.dirname(path)
        os.makedirs(folder, exist_ok=True)
        try:
            payload = {
                "active_id": self._active_preset_id,
                "presets": self._presets
            }
            with open(path, "w", encoding="utf-8") as f:
                json.dump(payload, f, indent=2, ensure_ascii=False)
        except OSError:
            logger.exception("Error al guardar presets.json")

    def get_all(self) -> List[Dict[str, Any]]:
        return list(self._presets)

    def get_active_id(self) -> str:
        return self._active_preset_id

    def set_active_id(self, preset_id: str):
        if any(p.get("id") == preset_id for p in self._presets):
            self._active_preset_id = preset_id
            self._save()

    def get_active(self) -> Dict[str, Any]:
        for p in self._presets:
            if p.get("id") == self._active_preset_id:
                return p
        return self._presets[0]

    def get_by_id(self, preset_id: str) -> Optional[Dict[str, Any]]:
        for p in self._presets:
            if p.get("id") == preset_id:
                return p
        return None

    def save_preset(self, preset_data: Dict[str, Any]) -> str:
        """Crea o actualiza un preset."""
        preset_id = preset_data.get("id")
        if not preset_id:
            preset_id = f"preset_{uuid.uuid4().hex[:8]}"
            preset_data["id"] = preset_id
            self._presets.append(preset_data)
        else:
            found = False
            for i, p in enumerate(self._presets):
                if p.get("id") == preset_id:
                    self._presets[i] = preset_data
                    found = True
                    break
            if not found:
                self._presets.append(preset_data)

        self._save()
        return preset_id

    def delete_preset(self, preset_id: str) -> bool:
        """Elimina un preset personalizado. No permite eliminar si es el único."""
        if len(self._presets) <= 1:
            return False

        self._presets = [p for p in self._presets if p.get("id") != preset_id]
        if self._active_preset_id == preset_id:
            self._active_preset_id = self._presets[0].get("id", "default_general")

        self._save()
        return True


_preset_manager_instance: Optional[PresetManager] = None

def get_preset_manager() -> PresetManager:
    global _preset_manager_instance
    if _preset_manager_instance is None:
        _preset_manager_instance = PresetManager()
    return _preset_manager_instance
