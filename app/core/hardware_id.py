import hashlib
import os
import platform
import sys
import uuid
from functools import lru_cache

HWID_SALT = "HelPy-HWID-Salt-v1"


def _get_raw_system_identifiers() -> str:
    """
    Obtiene identificadores estables del sistema en Windows.
    Utiliza el MachineGuid de Windows como ancla principal inmutable,
    combinado con la identidad del procesador.
    No depende de adaptadores de red (MAC) para evitar variaciones por WiFi/VPN/Ethernet.
    """
    parts = []
    guid = None

    # 1. Windows MachineGuid vía registro (único, persistente por instalación)
    if sys.platform == "win32":
        try:
            import winreg
            key = winreg.OpenKey(
                winreg.HKEY_LOCAL_MACHINE,
                r"SOFTWARE\Microsoft\Cryptography",
                0,
                winreg.KEY_READ | winreg.KEY_WOW64_64KEY
            )
            guid_val, _ = winreg.QueryValueEx(key, "MachineGuid")
            winreg.CloseKey(key)
            if guid_val:
                guid = str(guid_val).strip().lower()
                parts.append(guid)
        except Exception:
            pass

    # 2. Identificador del Procesador y Arquitectura
    proc_id = os.environ.get("PROCESSOR_IDENTIFIER", "")
    if proc_id:
        parts.append(proc_id.strip())
    else:
        parts.append(platform.processor() or platform.machine())

    # 3. Fallback adicional solo si MachineGuid no estuvo disponible
    if not guid:
        computer_name = os.environ.get("COMPUTERNAME", platform.node())
        if computer_name:
            parts.append(computer_name.strip())

    return "|".join(parts)


def format_hwid(seed: str) -> str:
    """
    Toma un seed de identificación y genera un HWID legible en formato HP-XXXX-XXXX-XXXX-XXXX.
    """
    hasher = hashlib.sha256()
    hasher.update(HWID_SALT.encode("utf-8"))
    hasher.update(seed.encode("utf-8"))
    digest = hasher.hexdigest().upper()

    # Extraer los primeros 16 caracteres en bloques de 4
    blocks = [digest[i:i+4] for i in range(0, 16, 4)]
    return f"HP-{'-'.join(blocks)}"


@lru_cache(maxsize=1)
def get_machine_id() -> str:
    """
    Retorna la huella digital única (Hardware ID) de la computadora actual.
    El resultado se almacena en caché en memoria para accesos ultra-rápidos.
    """
    raw_identifiers = _get_raw_system_identifiers()
    return format_hwid(raw_identifiers)
