"""Definiciones canónicas de proveedores, modelos gratuitos y catálogo local.

Centraliza nombres de proveedores y modelos por defecto para evitar
desalineaciones entre onboarding, configuración de IA y cliente LLM.
Todas las opciones listadas aquí son gratuitas para el usuario.
"""
import os
from typing import Dict, List, Optional

PROVIDER_GOOGLE = "Google"
PROVIDER_GROQ = "Groq"
PROVIDER_LM_STUDIO = "LM Studio"
PROVIDER_LOCAL = "Local"

DEFAULT_LLM_PROVIDER = PROVIDER_LM_STUDIO
DEFAULT_LOCAL_PROVIDER = PROVIDER_LOCAL

# Modelos por defecto: todos disponibles en el free tier de su proveedor.
DEFAULT_MODELS: Dict[str, str] = {
    PROVIDER_GOOGLE: "gemini-3.5-flash-lite",
    PROVIDER_GROQ: "openai/gpt-oss-120b",
}

# Sugerencias mostradas en la UI (gratuitas / free tier).
SUGGESTED_MODELS: Dict[str, tuple] = {
    PROVIDER_GOOGLE: (
        "gemini-3.5-flash-lite",
        "gemini-4-hydrogen",
        "gemini-3.1-flash-lite",
    ),
    PROVIDER_GROQ: (
        "openai/gpt-oss-120b",
        "openai/gpt-oss-20b",
    ),
    PROVIDER_LM_STUDIO: (),
    PROVIDER_LOCAL: (),
}

ENV_API_KEYS = {
    PROVIDER_GOOGLE: "GOOGLE_API_KEY",
    PROVIDER_GROQ: "GROQ_API_KEY",
}

_ALIASES = {
    "google": PROVIDER_GOOGLE,
    "gemini": PROVIDER_GOOGLE,
    "google gemini": PROVIDER_GOOGLE,
    "groq": PROVIDER_GROQ,
    "lm studio": PROVIDER_LM_STUDIO,
    "lm_studio": PROVIDER_LM_STUDIO,
    "lmstudio": PROVIDER_LM_STUDIO,
    "local": PROVIDER_LOCAL,
    "llama.cpp": PROVIDER_LOCAL,
    "local (llama.cpp)": PROVIDER_LOCAL,
}


def normalize_provider(value: Optional[str], default: str = DEFAULT_LLM_PROVIDER) -> str:
    """Devuelve el nombre canónico del proveedor a partir de alias históricos."""
    if value is None:
        return default
    text = str(value).strip()
    if not text:
        return default
    return _ALIASES.get(text.lower(), text)


def default_model_for(provider: Optional[str]) -> str:
    """Modelo gratuito por defecto para el proveedor indicado (o cadena vacía)."""
    return DEFAULT_MODELS.get(normalize_provider(provider), "")


def resolve_api_key(config: Optional[dict], provider: Optional[str]) -> str:
    """Obtiene la API key del config o, como fallback, de variables de entorno."""
    cfg = config or {}
    key = str(cfg.get("api_key", "") or "").strip()
    if key:
        return key
    env_name = ENV_API_KEYS.get(normalize_provider(provider))
    if not env_name:
        return ""
    return (os.environ.get(env_name, "") or "").strip()


def resolve_groq_stt_key(config: Optional[dict]) -> str:
    """Clave para Groq Whisper STT.

    Orden: campo dedicado `groq_api_key` -> config de LLM si es Groq
    (misma cuenta) -> variable de entorno GROQ_API_KEY.
    """
    cfg = config or {}
    key = str(cfg.get("groq_api_key", "") or "").strip()
    if key:
        return key
    if normalize_provider(cfg.get("provider", "")) == PROVIDER_GROQ:
        key = str(cfg.get("api_key", "") or "").strip()
        if key:
            return key
    return (os.environ.get("GROQ_API_KEY", "") or "").strip()


# Catálogo de modelos GGUF locales. El primero es el default ligero (769 MB).
# Los demás son opciones explícitas del usuario: ninguno se descarga solo.
LOCAL_MODEL_CATALOG: List[Dict[str, str]] = [
    {
        "id": "gemma-3-1b-it",
        "name": "Gemma 3 1B · 769 MB (recomendado, ligero)",
        "size": "769 MB",
        "repo_id": "google/gemma-3-1b-it-GGUF",
        "filename": "gemma-3-1b-it-Q4_K_M.gguf",
    },
    {
        "id": "gemma-3-270m-it",
        "name": "Gemma 3 270M · 292 MB (mínimo, ultra ligero)",
        "size": "292 MB",
        "repo_id": "ggml-org/gemma-3-270m-it-GGUF",
        "filename": "gemma-3-270m-it-Q8_0.gguf",
    },
    {
        "id": "gemma-4-e2b-it",
        "name": "Gemma 4 E2B · 2.8 GB (mayor calidad, requiere más RAM)",
        "size": "2.8 GB",
        "repo_id": "ggml-org/gemma-4-E2B-it-GGUF",
        "filename": "gemma-4-E2B-it-Q4_0.gguf",
    },
]

DEFAULT_LOCAL_MODEL = LOCAL_MODEL_CATALOG[0]


def get_local_model(model_id: str) -> Dict[str, str]:
    """Busca una entrada del catálogo por id; devuelve el default si no existe."""
    for model in LOCAL_MODEL_CATALOG:
        if model["id"] == model_id:
            return model
    return DEFAULT_LOCAL_MODEL
