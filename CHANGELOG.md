# Changelog

## [Unreleased]

### Changed
- **Historial corto de conversación**: se conserva el último par pregunta/respuesta (recortado) y se inyecta como `Historial reciente:` en el prompt para responder seguimientos como “¿y por qué?”; también mejora la consulta al Micro-RAG. Se limpia al cambiar preset/contexto/proveedor/modelo y mediante el botón **Limpiar** de la respuesta (`app.core.conversation_memory`, `app.core.llm_client`, `app.core.assistant_controller`, `app.ui.overlay_window`).
- **Transcripción editable y envío de última intervención**: el cuadro de transcripción permite escribir o editar la pregunta y enviarla con `Ctrl+Enter` o el botón Enviar a IA; al enviar se usa solo la última frase del usuario (`YO:`) de la transcripción acumulada —o la última del sistema si no hay micrófono— en lugar de toda la sesión, permitiendo seguir preguntando sin dejar de grabar (`app.core.prompt_utils`, `app.core.assistant_controller`, `app.ui.overlay_window`).
- **Modo compacto**: la respuesta Markdown amplía dinámicamente su altura para aprovechar el espacio disponible y se recalcula al recibir respuestas nuevas (`app.ui.overlay_window`).
- **Icono de aplicación**: se integra `HelpyLogo.ico` como icono del ejecutable PyInstaller (`helpy.spec`).
- **Onboarding**: tutoriales actualizados con modelos gratuitos por defecto (Gemini/Groq), catálogo local vigente, nota de clave para Groq Whisper, campo de API key oculto y resumen final con modelo, estado de claves y aviso para completar LM Studio/llama.cpp (`app.ui.onboarding_dialog`).

### Fixed
- **Presets de fábrica**: eliminada la ruta personal del preset de examen y activado `General` por defecto (`app/config/presets.json`).
- **Streaming de respuestas de IA**: insertar el texto de forma incremental durante la respuesta y aplicar el renderizado Markdown una sola vez al finalizar, corrigiendo el bloqueo de la UI y la aparición de respuestas en bloques grandes (`app.ui.overlay_window.ui.text_display`).
- **Captura de voz**: hacer *flush* de la frase pendiente al detener la grabación (micrófono y audio del sistema), aceptar frases cortas desde 0.25 s, no descartar la voz durante la calibración automática del umbral, reducir la agresividad del VAD y acortar los fragmentos de audio del sistema a 3 s para transcribir antes (`app.utils.dual_channel_transcriber`).

## [0.9.5] - 2026-12-17

### Added
- **STT Groq Whisper gratuito (con límites)**: transcripción en la nube con `whisper-large-v3-turbo`, reutilizando la clave de Groq o un campo dedicado `groq_api_key` con fallback a `GROQ_API_KEY` (`app.utils.dual_channel_transcriber`).
- **Catálogo de modelos GGUF locales**: Gemma 3 1B (769 MB, default ligero), Gemma 3 270M (292 MB, mínimo) y Gemma 4 E2B (2.8 GB, opcional) seleccionables desde Configurar la IA; ninguno se descarga automáticamente.
- **Carga automática de `.env`** al iniciar la aplicación y fallback de API keys desde `GOOGLE_API_KEY` / `GROQ_API_KEY`.
- **Respuestas de IA en Markdown**: renderizado progresivo durante streaming y exportación conservando el Markdown original en archivos `.md`.

### Changed
- **Proveedores y modelos gratuitos actualizados**: Google Gemini usa por defecto `gemini-3.5-flash-lite` (sugerencias `gemini-4-hydrogen` y `gemini-3.1-flash-lite`); Groq mantiene `openai/gpt-oss-120b` y sugiere `openai/gpt-oss-20b`.
- **STT Google Web**: copy corregido para aclarar que es gratuito, no oficial y sin clave (ya no se presenta como Google Cloud).
- **faster-whisper**: idioma derivado de la configuración (`es-ES` → `es`) en lugar de `"es"` fijo; modelos `medium` y `large-v3-turbo` añadidos como opciones avanzadas.
- **UI**: ajuste de alturas de encabezados y botones compactos con tamaño mínimo de 24 px.
- **Descarga local**: eliminado el parámetro obsoleto `local_dir_use_symlinks` en `scripts/download_model.py`.

### Fixed
- **Normalización de proveedores**: onboarding guarda claves canónicas y `LlmClient`/`startup_validator` aceptan alias históricos (`google`, `lm_studio`, `local`), corrigiendo el error “La IA no está configurada”.
- **Persistencia de configuración**: Configurar la IA conserva claves existentes no editadas (p. ej. `base_url`).
- **Presets de fábrica**: eliminadas rutas personales en `app/config/presets.json`.

## [0.9.0] - 2026-10-07

### Added
- **Motor Micro-RAG (Búsqueda semántica y recuperación contextual local)**:
  - **Índice SQLite FTS5 en memoria**: indexación ultraligera y de alta velocidad con ranking BM25 para documentos extensos (.pdf, .md, .txt), presentaciones y guías de clase, sin requerir GPU ni dependencias externas pesadas de embeddings (`app.core.micro_rag`).
  - **Chunking consciente de documentos**: fragmentación semántica que respeta saltos de página y cambios de diapositiva con solapamiento configurable (`chunk_overlap`) para preservar coherencia contextual.
  - **Normalización y sanitización FTS5**: limpieza de acentos, caracteres especiales y filtrado de palabras vacías (*stop words*) en español e inglés para búsquedas multitérmino robustas.
  - **Inyección dinámica de fragmentos en LLM**: enriquecimiento automático del prompt en `app.core.llm_client._build_prompt` con los fragmentos más afines y citas de origen (`[Pág./Diapositiva X]`), con fallback automático a texto completo si no hay coincidencias.
  - **Indexación asíncrona no bloqueante**: procesamiento de documentos en segundo plano al cargar temas y visualización interactiva del total de fragmentos indexados en `app.ui.overlay_window.ui.context_panel`.
  - **Suite de pruebas unitarias**: cobertura completa para sanitizado de consultas FTS5, indexación/búsqueda y flujo integrado de prompts (`tests/test_micro_rag.py`).
- **Sistema de Presets y System Prompts Dinámicos**:
  - **Gestor de perfiles temáticos (`PresetManager`)**: persistencia en `%APPDATA%\helpy\presets.json` con perfiles predefinidos de fábrica (*General*, *🎓 Examen / Clase*, *🎙️ Exposición / Teleprompter*, *💼 Pitch / Negocios*) en `app.core.preset_manager`.
  - **Editor visual de presets (`PresetEditorDialog`)**: diálogo interactivo en la interfaz para crear, editar, duplicar y eliminar perfiles con system prompts y notas personalizadas.
  - **Sincronización en caliente**: actualización inmediata del comportamiento del LLM al cambiar de preset sin reiniciar la aplicación.
  - **Pruebas unitarias de presets**: validación de persistencia, fallback de configuración por defecto y ciclo CRUD (`tests/test_preset_manager.py`).
- **Gestión Avanzada de Dispositivos de Audio**:
  - **Detección y sanitización de dispositivos**: enumeración limpia y descarte de dispositivos duplicados o virtuales (CABLE Output, Stereo Mix) en `app.ui.overlay_window.device_manager`.
  - **Pruebas unitarias de audio**: cobertura de casos de prueba para enumeración, selección y tolerancia a desconexión (`tests/test_device_manager.py`).

### Changed
- **Empaquetado de artefactos (`helpy.spec`)**: incorporación explícita de `sqlite3`, `app.core.micro_rag` y `presets.json` en los datos y módulos ocultos del empaquetado standalone con PyInstaller.
- **Estilos y contraste de interfaz (UI/UX)**:
  - Incremento de contraste y legibilidad en botones primarios y popups de combo box en todos los temas (`app.ui.themes`).
  - Adaptación de colores y estilo en el diálogo de activación y panel de licencia para mantener consistencia con el tema activo.

### Fixed
- **Inmutabilidad absoluta del HWID**: generación de identificador de hardware independiente de adaptadores de red volátiles o virtuales, utilizando exclusivamente UUID del sistema/placa base y procesador en `app.core.hardware_id`.

## [0.8.0] - 2026-10-06

### Added
- **Sistema de activación y licenciamiento criptográfico**:
  - **Generador de huella digital de hardware (HWID)**: identificación determinista y consistente de la máquina mediante características de hardware (CPU, placa base y UUID del sistema) en `app.core.hardware_id`.
  - **Validador Ed25519 y gestor de licencias**: verificación asimétrica mediante firma digital de clave pública en `app.core.license_manager`, con tokens prefijados `HELPY-`, soporte para vencimientos (`never` o fecha `YYYY-MM-DD`), planes (`pro`, `enterprise`, etc.) y comodines de máquina. Persistencia de licencias locales en `%APPDATA%\helpy\license.json`.
  - **Gatekeeper y diálogo de activación visual**: pantalla de activación inicial (`app.ui.activation_dialog`) que valida la licencia al arrancar y bloquea el acceso si la máquina no cuenta con una licencia válida instalada, facilitando el copiado del HWID al portapapeles y la activación directa.
  - **Pestaña de licencia en diálogo de Preferencias**: panel interactivo (`app.ui.overlay_window.license_panel`) con detalles de titular, plan, vencimiento, estado en tiempo real y flujo de renovación o actualización de clave.
  - **Generador administrativo de licencias (`scripts/generate_key.py`)**: utilidad CLI para emitir, firmar, validar licencias e inspeccionar pares de claves Ed25519.
- **Unificación de binarios bajo ejecutable único**:
  - Integración del subproceso de inferencia local dentro de la misma aplicación principal mediante el selector CLI `--inference-server` (`app.main`, `app.core.inference_server`, `app.core.llm_client`).
- **Herramienta de benchmark de rendimiento**: script `scripts/benchmark_runtime.py` para medir latencias de inicialización, consumo de memoria y tiempos de respuesta.
- **Pruebas unitarias de licenciamiento y CLI**: cobertura completa con nuevos tests para HWID (`test_hardware_id`), validación de licencias (`test_license_manager`), diálogo de activación (`test_activation_dialog`), panel de preferencias (`test_preferences_license`) y despacho de CLI (`test_cli_dispatch`).

### Changed
- **Empaquetado standalone single-file**: reconfiguración de `helpy.spec` y del script de compilación `scripts/build.ps1` para generar un ejecutable único standalone `HelPy.exe` en lugar de una distribución dispersa en carpetas.
- **Flujo de empaquetado en CI (`release.yml`)**: compatibilidad con binarios standalone y directorios en la compresión de artefactos zip de GitHub Actions.

### Fixed
- **Posicionamiento inicial en arranque**: colocación automática del guion a la izquierda y del overlay a la derecha al iniciar la aplicación, corrigiendo coordenadas multi-monitor con márgenes respecto al monitor principal.
- **Apagado limpio del servidor de inferencia**: inclusión de `freeze_support` y parada garantizada de subprocesos en segundo plano al cerrar la aplicación.

## [0.7.8] - 2026-10-05

### Fixed
- **Colapso y reajuste de altura en ventanas**: cálculo preciso de altura visible en `AnimatedCollapseMixin` (`_header_height`), ocultamiento y colapso completo del contenedor (`setFixedHeight`) al colapsar, y liberación dinámica de dimensiones (`adjustSize()`) al expandir o alternar modo compacto.
- **Empaquetado y compatibilidad DLL**: exclusión explícita de `onnxruntime` en `helpy.spec` para evitar conflictos y fallos de violación de acceso DLL en tiempo de ejecución con PyQt5.

### Added
- **Pruebas de animación y modo compacto**: ampliación de la suite de pruebas unitarias para validar transiciones de colapso/expansión, visibilidad de contenedores y ajuste dinámico de tamaño vertical en `OverlayWindow`.

### Fixed
- **Pipeline de Release en CI (Windows Server 2025)**: fijación del runner a `windows-2022` en el workflow de GitHub Actions para evitar fallos por violación de acceso (`0xC0000005`) causados por `onnxruntime` en la imagen Windows Server 2025.
- **Empaquetado de dependencias de transcripción**: adición explícita de `faster_whisper` y `ctranslate2` en los `hiddenimports` de `helpy.spec` para garantizar la correcta recolección del motor STT en PyInstaller.

## [0.7.5] - 2026-10-02

### Added
- **Accesibilidad universal (A11y)**: soporte para lectores de pantalla con `setAccessibleName` en todos los controles interactivos clave (overlay, teleprompter, preferencias y onboarding).
- **Indicador de foco accesible**: realce visual de foco (`2px solid`) en botones, campos de texto y soporte de teclado para deslizadores (`QSlider::handle:focus`).
- **Atajos rápidos de portapapeles**: `Ctrl + Shift + T` para copiar transcripción, `Ctrl + Shift + L` para copiar respuesta del modelo y `Ctrl + Shift + E` para exportar a archivo.
- **Pruebas de regresión automatizadas**: cobertura ampliada con 12 tests unitarios pasando exitosamente para accesibilidad, búsqueda y seguridad de hilos.

### Changed
- **Búsqueda no destructiva en guiones**: implementación de `QTextEdit.ExtraSelection` en la barra de búsqueda para preservar el formato Markdown y HTML (encabezados, negritas, cursivas, colores).
- **Reducción de latencia en loopback**: fragmentación de lectura en sub-bloques de 500 ms en `DualChannelTranscriber`, reduciendo el tiempo de detención de hasta 6s a <500 ms.

### Fixed
- **Seguridad de hilos en vúmetro**: comunicación mediante señal `audio_level_received` (`pyqtSignal`) para canalizar actualizaciones del vúmetro estrictamente por el hilo principal de Qt.
- **Normalización de nivel de audio**: corrección de la fórmula RMS para muestras `int16` en Whisper, evitando la saturación permanente al 100%.
- **Despacho seguro de atajos**: invocación en el bucle de eventos de Qt (`QTimer.singleShot`) para atajos globales de `pynput`.
- **Cierre de preferencias con Escape**: soporte para cerrar el diálogo de preferencias al presionar `Escape`.
- **Sincronización de iconos**: corrección del icono de captura en `refresh_icons()` para reflejar el estado real `capture_visible`.
- **Ajuste de geometría en panel de contexto**: auto-ajuste de altura vertical (`adjustSize()`) al alternar la visibilidad de contexto.
- **Apagado limpio e idempotente**: bandera de control en `_do_shutdown` y parada garantizada de autoscroll al cerrar la ventana de guion.

## [0.7.0] - 2026-08-04

### Added
- **Sistema de logging** centralizado con `app.utils.logger` y migración del `DualChannelTranscriber` al nuevo logger estructurado.
- **Indicador de grabación** visual en overlay con animación de pulso durante captura de audio.
- **Diálogo de preferencias** para configuración rápida de LLM, STT, y apariencia desde el overlay.
- **Atajos de teclado** configurables con visualización unificada (`HotkeysDisplay`, `HotkeyButton`).
- **Autoscroll** en ScriptWindow con controles de toggle y sincronización del botón.
- **Soporte WCAG** en sistema de temas con paletas de colores dinámicas y contraste accesible.

### Changed
- Proyecto renombrado de **AYUDIN** a **HelPy**: spec (`helpy.spec`), exe (`HelPy.exe`), módulo (`helpy`), carpeta de datos (`%APPDATA%\helpy`), artefactos de release (`HelPy-*.zip`) y prefijos de exportación/logs.
- Reorganización modular de ventanas: `overlay_window` y `script_window` extraídos en subpaquetes con componentes de UI independientes.
- Iconos de copiar/descargar actualizados a SVGs coherentes con el tema.

### Fixed
- Controladores corregidos y ajustes varios de UI para estabilidad general.

## [0.6.0] - 2026-07-08

### Added
- **Onboarding interactivo** — diálogo de primer lanzamiento con formularios funcionales de configuración de LLM y STT, guía de instalación para LM Studio y llama.cpp
- **VU meter** — medidor de nivel de audio en tiempo real para monitoreo de entrada
- **Modo compacto** — animación colapsable, exportación de transcripciones, scroll inteligente y búsqueda en texto
- **Hotkeys configurables** — atajos de teclado personalizables desde el panel de configuración
- **Validador de configuración** — verifica API keys y proveedores al iniciar la aplicación
- **Logo HelPy** — logo en SVG y PNG reemplazando texto en taskbar, headers, system tray y onboarding, con soporte theme-aware
- **AppUserModelID** — correcta agrupación en la barra de tareas de Windows
- **Selector de temas por modo** — nuevo botón cíclico (🌙 sol / ☀️ luna / 🧬 dna) que filtra el combo de temas mostrando solo variantes Oscuro, Claro o Clásico
- **Iconos temáticos** — sun, moon, dna, audio-lines, brain, info, keyboard

### Changed
- Los nombres de temas en el combo ya no muestran el sufijo `(Clasico/Oscuro/Claro)` — el botón de modo indica la categoría
- Los SVGs sun, moon y dna ahora se tiñen correctamente con el color del tema activo (stroke `#ffffff`)
- Onboarding rediseñado como ventana independiente no-modal

### Fixed
- App ya no se cierra al cerrar el onboarding
- Garbage collection ya no elimina la referencia al onboarding
- Onboarding con presencia correcta en la barra de tareas de Windows
- Escalado correcto de logos en diferentes resoluciones
- Fondo transparente en renderizado de logos PNG
- Tema oscuro aplicado correctamente al diálogo de onboarding
- Icono de exportar ahora se diferencia visualmente del de copiar
- Crash del onboarding al cargar iconos temáticos

### Styling
- Tooltips descriptivos agregados a botones y controles
- Altura del onboarding reducida significativamente
- Título de app cambiado de AYUDIN a HelPy en el onboarding
- Emojis reemplazados por bullets en sección de instrucciones
- Sub-título "¿Cómo funciona?" estilizado como sectionLabel

## [0.5.2] - 2026-06-14

### Added
- Carga de contexto documental para el LLM: panel colapsable para cargar archivos `.md`, `.txt` y `.pdf` como contexto de referencia.
- `text_extractor.py`: utilidad para extraer texto de documentos (soporta Markdown, TXT y PDF).
- `LlmClient` ahora inyecta el contexto en cada consulta y usa un system prompt adaptado cuando hay contexto cargado.

### Fixed
- API key sanitizada con `.strip()` al cargar configuración para evitar errores de cabecera HTTP inválida.
- `get_llm_client()` tolera fallos de inicialización (ej. API key faltante) sin dejar la instancia en `None`.

## [0.5.1] - 2026-06-13

### Fixed
- PyInstaller build process updated with a custom hook for `webrtcvad-wheels` compatibility to prevent DLL import errors.

## [0.5.0] - 2026-06-13

### Added
- Hybrid STT system with `faster-whisper` for local transcription and `Google` for cloud transcription.
- `webrtcvad` for accurate Voice Activity Detection (VAD) on microphone.
- Dynamic selection of STT Provider and Whisper Model size in AI Config Panel.
- Dependencies for `faster-whisper` and `webrtcvad-wheels` in `pyproject.toml` and `requirements.txt`.

### Changed
- `DualChannelTranscriber` refactored to support multiple STT providers.
- System audio loopback updated to support `faster-whisper` without fixed chunks using continuous RMS validation.
- `AssistantController` updated to handle STT provider configuration hot-swapping.
- `app.main` import order adjusted to resolve DLL loading conflicts between `torch` and `PyQt5`.

## [0.4.0] - 2026-06-12

### Added
- Animated collapse functionality and new light themes for improved UI experience
- `reload_icons` method for dynamic icon updates across UI components

### Fixed
- Groq client initialization with optional HTTP client for better connection handling

## [0.3.0] - 2026-06-12

### Added
- Integration test suite for all LLM providers (`tests/test_providers.py`)
- `.env.template` with documented environment variables for development
- Automated release workflow via GitHub Actions (`.github/workflows/release.yml`)
- `flask` and `waitress` as explicit project dependencies for Local provider
- New path utilities module (`path_utils.py`) for centralized model download path
- PyInstaller spec file (`ayudin.spec`) for reproducible builds

### Changed
- Default Google model updated from `gemini-2.0-flash` to `gemini-3.1-flash-lite`
- Model download path centralized in `path_utils.writable_models_dir()`
- Model ID placeholder in UI reflects current Google model
- UI components refactored: `overlay_window` and `script_window` extracted into modular packages
- Dependencies consolidated into `pyproject.toml` as single source of truth
- Build-backend updated from legacy to `setuptools.build_meta`
- `download_model.py` moved to `scripts/` directory
- `test_run.py` moved to `tests/` directory
- `README.md` updated with application overview, features, and installation instructions

### Fixed
- Inference server path in development mode (`llm_client.py:106`): `.parents[1]` → `.parent` — Local provider no longer crashes in dev
- `_local_error` not reset on successful Local server start — stale errors no longer persist across reloads
- CI workflow issues resolved with proper build configuration

### Removed
- Stale `.bak` files from git tracking; `*.bak` added to `.gitignore`
- `.vscode/settings.json` from version control
- Empty `app/recordings/` directory
- Redundant `package.json` (Python project, not Node.js)

## [0.2.0] - 2026-06-06

### Added
- Theme support with customizable palettes and dynamic styling in OverlayWindow and ScriptWindow
- Script loading for multiple file formats: Markdown (`.md`), PDF (`.pdf`), and plain text (`.txt`)
- PDF and Markdown viewing capabilities in ScriptWindow with opacity control and drag support
- Draggable headers with opacity control in OverlayWindow and ScriptWindow
- Installation and run scripts for Windows (`.bat`) and Unix/macOS (`.sh`) environments
- `package.json` with cross-platform installation and start scripts
- `.env.example` with environment variable documentation
- Model download script (excludes heavy model from repository)
- Environment management configuration (`.gitignore` for `.env`)

### Changed
- OverlayWindow and ScriptWindow layout and styling: position adjustments, enhanced opacity controls
- Improved script window layout with better positioning and styling

## [0.1.0] - 2026-05-25

### Added
- Initial project setup and module initialization
- Main application interface with overlay and script windows
- Audio capture from microphone and system audio in parallel
- `DualChannelTranscriber` for simultaneous audio transcription
- Window visibility toggle functionality
- UI settings and audio capture configuration

### Changed
- Transcription system updated from initial implementation
- Audio processing and transcription pipeline refactored
- Window layout and transcription field adjustments in the UI
- Requirements reorganized and settings updated for environment management
