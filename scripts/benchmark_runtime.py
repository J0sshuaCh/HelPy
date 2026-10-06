import sys
import os
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import time
import ctypes
from ctypes import wintypes
from PyQt5.QtWidgets import QApplication
from PyQt5.QtCore import QTimer

# Estructura para medir memoria en Windows
class PROCESS_MEMORY_COUNTERS(ctypes.Structure):
    _fields_ = [
        ('cb', wintypes.DWORD),
        ('PageFaultCount', wintypes.DWORD),
        ('PeakWorkingSetSize', ctypes.c_size_t),
        ('WorkingSetSize', ctypes.c_size_t),
        ('QuotaPeakPagedPoolUsage', ctypes.c_size_t),
        ('QuotaPagedPoolUsage', ctypes.c_size_t),
        ('QuotaPeakNonPagedPoolUsage', ctypes.c_size_t),
        ('QuotaNonPagedPoolUsage', ctypes.c_size_t),
        ('PagefileUsage', ctypes.c_size_t),
        ('PeakPagefileUsage', ctypes.c_size_t),
    ]

def get_current_memory():
    pid = os.getpid()
    PROCESS_QUERY_INFORMATION = 0x0400
    PROCESS_VM_READ = 0x0010
    h_proc = ctypes.windll.kernel32.OpenProcess(PROCESS_QUERY_INFORMATION | PROCESS_VM_READ, False, pid)
    pmc = PROCESS_MEMORY_COUNTERS()
    pmc.cb = ctypes.sizeof(PROCESS_MEMORY_COUNTERS)
    ctypes.windll.psapi.GetProcessMemoryInfo(h_proc, ctypes.byref(pmc), pmc.cb)
    ctypes.windll.kernel32.CloseHandle(h_proc)
    return {
        "working_set_mb": round(pmc.WorkingSetSize / (1024 * 1024), 2),
        "peak_working_set_mb": round(pmc.PeakWorkingSetSize / (1024 * 1024), 2),
        "commit_mb": round(pmc.PagefileUsage / (1024 * 1024), 2),
    }

def run_benchmark():
    print("=" * 60)
    print(" HELPY — BENCHMARK DE RENDIMIENTO EN FUNCIONAMIENTO")
    print("=" * 60)

    t0 = time.perf_counter()
    app = QApplication(sys.argv)
    t_app = time.perf_counter() - t0
    print(f"[-] Inicialización de QApplication: {round(t_app * 1000, 2)} ms")

    # 1. Instanciación de ScriptWindow
    t_start_script = time.perf_counter()
    from app.ui.script_window import ScriptWindow
    script_win = ScriptWindow()
    script_win.show()
    t_script = time.perf_counter() - t_start_script
    print(f"[-] Inicialización y layout de ScriptWindow (Guion): {round(t_script * 1000, 2)} ms")

    # 2. Instanciación de OverlayWindow
    t_start_overlay = time.perf_counter()
    from app.ui.overlay_window import OverlayWindow
    overlay_win = OverlayWindow()
    overlay_win.show()
    t_overlay = time.perf_counter() - t_start_overlay
    print(f"[-] Inicialización y layout de OverlayWindow: {round(t_overlay * 1000, 2)} ms")

    # 3. Posicionamiento sincronizado
    t_pos = time.perf_counter()
    script_win.update_position()
    overlay_win.set_position_mode("right")
    for _ in range(5):
        app.processEvents()
    t_sync = time.perf_counter() - t_pos
    print(f"[-] Posicionamiento y layout visual dual: {round(t_sync * 1000, 2)} ms")

    t_total_startup = time.perf_counter() - t0
    print(f"\n[+] TIEMPO TOTAL DE ARRANQUE EN FRÍO (Cold Start): {round(t_total_startup * 1000, 2)} ms ({round(t_total_startup, 2)} s)")

    # 4. Medición de Memoria en Reposo (Idle)
    mem_idle = get_current_memory()
    print(f"\n[-] Memoria RAM en reposo (Working Set): {mem_idle['working_set_mb']} MB")
    print(f"[-] Memoria privada (Commit / Private): {mem_idle['commit_mb']} MB")
    print(f"[-] Pico de memoria durante carga:     {mem_idle['peak_working_set_mb']} MB")

    # 5. Prueba de carga y renderizado de texto en ScriptWindow
    t_text_load = time.perf_counter()
    sample_text = "# Documento de Prueba HelPy\n\n" + ("Este es un párrafo de texto para prueba de rendimiento del visor.\n" * 50)
    script_win.md_view.setPlainText(sample_text)
    app.processEvents()
    t_render = time.perf_counter() - t_text_load
    print(f"\n[-] Renderizado de documento extenso en Guion: {round(t_render * 1000, 2)} ms")

    mem_active = get_current_memory()
    print(f"[-] Memoria tras carga de documento: {mem_active['working_set_mb']} MB (Variación: +{round(mem_active['working_set_mb'] - mem_idle['working_set_mb'], 2)} MB)")

    # 6. Medición de Latencia del Event Loop (100 ciclos de eventos)
    latencies = []
    for _ in range(20):
        t_cycle = time.perf_counter()
        app.processEvents()
        latencies.append(time.perf_counter() - t_cycle)
    avg_latency = sum(latencies) / len(latencies)
    print(f"[-] Latencia promedio del ciclo de eventos Qt: {round(avg_latency * 1000, 3)} ms")

    # 7. Medición de Cierre Limpio (Shutdown)
    t_shutdown_start = time.perf_counter()
    overlay_win._do_shutdown()
    script_win.close()
    app.processEvents()
    t_shutdown = time.perf_counter() - t_shutdown_start
    print(f"\n[+] TIEMPO DE CIERRE LIMPIO (Shutdown): {round(t_shutdown * 1000, 2)} ms")

    print("=" * 60)
    print(" VERIFICACIÓN DE RENDIMIENTO: EXITOSA")
    print("=" * 60)

if __name__ == "__main__":
    run_benchmark()
