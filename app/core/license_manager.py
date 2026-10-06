import base64
import json
import os
from datetime import date, datetime
from pathlib import Path
from typing import Optional, Tuple, Dict, Any

from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric import ed25519
from cryptography.hazmat.primitives import serialization

from app.core.hardware_id import get_machine_id
from app.utils.path_utils import writable_config_path

# Clave pública oficial de HelPy para verificar firmas (32 bytes Ed25519 en Base64)
DEFAULT_PUBLIC_KEY_B64 = "mHyWSHR8kn/9AS4UoghI8UScXZT6uMhNPgN913ZbZsk="
LICENSE_PREFIX = "HELPY-"


def create_license_token(
    private_key: ed25519.Ed25519PrivateKey,
    user_name: str,
    hwid: str,
    expiry: str = "never",
    plan: str = "pro"
) -> str:
    """
    Crea un token de licencia firmado con la clave privada Ed25519.
    
    Args:
        private_key: Instancia de Ed25519PrivateKey.
        user_name: Nombre o identificador del usuario/cliente.
        hwid: Hardware ID permitido o '*' para cualquier máquina.
        expiry: Fecha ISO 'YYYY-MM-DD' o 'never'.
        plan: Tipo de plan (ej. 'pro', 'enterprise', 'standard').
    """
    payload = {
        "user": user_name.strip(),
        "hwid": hwid.strip().upper(),
        "expiry": expiry.strip().lower(),
        "plan": plan.strip().lower(),
        "created_at": date.today().isoformat()
    }

    # Serialización JSON canónica (determinista)
    payload_bytes = json.dumps(payload, sort_keys=True, separators=(',', ':')).encode('utf-8')
    
    # Firma de 64 bytes
    signature = private_key.sign(payload_bytes)
    
    # Empaquetado: firma (64 bytes) + payload
    combined = signature + payload_bytes
    encoded = base64.urlsafe_b64encode(combined).decode('ascii').rstrip('=')
    
    return f"{LICENSE_PREFIX}{encoded}"


class LicenseManager:
    """
    Gestor de validación y almacenamiento de licencias en la aplicación cliente.
    Utiliza únicamente la clave pública de HelPy para verificar matemáticamente la firma.
    """
    def __init__(self, public_key: Optional[ed25519.Ed25519PublicKey] = None):
        if public_key is not None:
            self._public_key = public_key
        else:
            raw_bytes = base64.b64decode(DEFAULT_PUBLIC_KEY_B64)
            self._public_key = ed25519.Ed25519PublicKey.from_public_bytes(raw_bytes)

    @staticmethod
    def get_license_file_path() -> Path:
        """Ruta al archivo persistente de licencia en el perfil de usuario."""
        return Path(writable_config_path("license.key"))

    def validate_license_string(
        self,
        token: str,
        current_hwid: Optional[str] = None
    ) -> Tuple[bool, str, Optional[Dict[str, Any]]]:
        """
        Valida una clave de licencia en texto.

        Returns:
            Tuple[bool, str, Optional[dict]]: (es_valida, mensaje, payload_info)
        """
        if not token:
            return False, "La clave de licencia está vacía.", None

        token_clean = token.strip()
        if token_clean.startswith(LICENSE_PREFIX):
            token_clean = token_clean[len(LICENSE_PREFIX):]

        # Restaurar padding de Base64 si es necesario
        padding = 4 - (len(token_clean) % 4)
        if padding and padding < 4:
            token_clean += "=" * padding

        try:
            combined = base64.urlsafe_b64decode(token_clean.encode('ascii'))
        except Exception:
            return False, "Formato de clave de licencia inválido (error de codificación).", None

        # La firma Ed25519 tiene exactamente 64 bytes
        if len(combined) <= 64:
            return False, "La clave de licencia es demasiado corta o está corrupta.", None

        signature = combined[:64]
        payload_bytes = combined[64:]

        # 1. Verificar firma criptográfica
        try:
            self._public_key.verify(signature, payload_bytes)
        except InvalidSignature:
            return False, "Firma de licencia inválida o clave adulterada.", None
        except Exception as e:
            return False, f"Error al verificar la firma de la licencia: {e}", None

        # 2. Parsear el payload JSON
        try:
            payload = json.loads(payload_bytes.decode('utf-8'))
        except Exception:
            return False, "Contenido de licencia no legible.", None

        # 3. Validar HWID
        hwid_licensed = payload.get("hwid", "").upper()
        if hwid_licensed != "*":
            hwid_actual = (current_hwid or get_machine_id()).upper()
            if hwid_licensed != hwid_actual:
                return (
                    False,
                    f"Esta clave pertenece a otro equipo.\n(Registrada para: {hwid_licensed}, este equipo: {hwid_actual})",
                    payload
                )

        # 4. Validar Fecha de Expiración
        expiry_str = payload.get("expiry", "never").lower()
        days_remaining = -1

        if expiry_str != "never":
            try:
                expiry_date = datetime.strptime(expiry_str, "%Y-%m-%d").date()
                today = date.today()
                delta = (expiry_date - today).days

                if delta < 0:
                    return (
                        False,
                        f"La licencia expiró el {expiry_str} (hace {-delta} días).",
                        payload
                    )
                days_remaining = delta
            except ValueError:
                return False, f"Formato de fecha de expiración desconocido ({expiry_str}).", None

        payload["days_remaining"] = days_remaining
        return True, "Licencia activa y válida.", payload

    def load_stored_license(self) -> Tuple[bool, str, Optional[Dict[str, Any]]]:
        """
        Carga y valida la licencia almacenada en el archivo local de la aplicación.
        """
        path = self.get_license_file_path()
        if not path.exists():
            return False, "No se encontró ningún archivo de licencia.", None

        try:
            token = path.read_text(encoding="utf-8").strip()
            return self.validate_license_string(token)
        except Exception as e:
            return False, f"Error al leer el archivo de licencia: {e}", None

    def save_license(self, token: str) -> Tuple[bool, str, Optional[Dict[str, Any]]]:
        """
        Valida y guarda una nueva clave en el archivo local si es válida.
        """
        is_valid, msg, payload = self.validate_license_string(token)
        if not is_valid:
            return False, msg, payload

        try:
            path = self.get_license_file_path()
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(token.strip(), encoding="utf-8")
            return True, "Licencia activada y guardada correctamente.", payload
        except Exception as e:
            return False, f"No se pudo guardar la licencia en disco: {e}", payload

    def remove_license(self) -> bool:
        """Elimina el archivo de licencia del sistema."""
        try:
            path = self.get_license_file_path()
            if path.exists():
                path.unlink()
            return True
        except Exception:
            return False


# Singleton por defecto para la aplicación
license_manager = LicenseManager()
