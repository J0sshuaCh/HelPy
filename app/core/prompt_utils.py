"""Utilidades para construir el prompt enviado al LLM."""
import re

_TRANSCRIPT_LINE_RE = re.compile(r"^\s*(YO|SISTEMA)\s*:\s*(.*)$", re.IGNORECASE)


def extract_latest_utterance(text: str) -> str:
    """Extrae la última intervención del usuario de la transcripción acumulada.

    - Si hay líneas con prefijo ``YO:`` devuelve el contenido de la última de ellas.
    - Si solo hay líneas ``SISTEMA:`` devuelve la última de ellas.
    - Si el texto no tiene formato de transcripción (pregunta escrita a mano),
      se devuelve completo y sin recortes.
    """
    raw = (text or "").strip()
    if not raw:
        return ""

    yo_lines = []
    system_lines = []
    for line in raw.splitlines():
        match = _TRANSCRIPT_LINE_RE.match(line)
        if not match:
            continue
        origin = match.group(1).upper()
        content = match.group(2).strip()
        if not content:
            continue
        if origin == "YO":
            yo_lines.append(content)
        else:
            system_lines.append(content)

    if yo_lines:
        return yo_lines[-1]
    if system_lines:
        return system_lines[-1]
    return raw
