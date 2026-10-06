#!/usr/bin/env python3
"""
Herramienta administrativa de generación de licencias para HelPy.
Permite emitir claves de activación firmadas con Ed25519 con expiración y bloqueo por HWID.
"""

import argparse
import os
import sys
from datetime import date, timedelta
from pathlib import Path

# Añadir la raíz del proyecto al path
PROJECT_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(PROJECT_ROOT))

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ed25519

from app.core.license_manager import create_license_token, LicenseManager
from app.core.hardware_id import get_machine_id

DEFAULT_PRIVATE_KEY_PATH = PROJECT_ROOT / "keys" / "helpy_private_key.pem"


def load_or_create_private_key(key_path: Path) -> ed25519.Ed25519PrivateKey:
    """Carga la clave privada existente o genera una nueva si no existe."""
    key_path.parent.mkdir(parents=True, exist_ok=True)
    if key_path.exists():
        try:
            return serialization.load_pem_private_key(
                key_path.read_bytes(),
                password=None
            )
        except Exception as e:
            print(f"[ERROR] No se pudo leer la clave privada desde {key_path}: {e}")
            sys.exit(1)
    else:
        print(f"[AVISO] Generando nuevo par de claves Ed25519 en {key_path}...")
        priv = ed25519.Ed25519PrivateKey.generate()
        priv_bytes = priv.private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.PKCS8,
            encryption_algorithm=serialization.NoEncryption()
        )
        key_path.write_bytes(priv_bytes)
        print(f"[OK] Clave privada guardada exitosamente en {key_path}")
        return priv


def parse_args():
    parser = argparse.ArgumentParser(
        description="Generador de Claves de Licencia para HelPy"
    )
    parser.add_argument(
        "--user", "-u",
        help="Nombre del cliente o usuario (ej: 'Carlos Pérez')"
    )
    parser.add_argument(
        "--hwid", "-w",
        help="Hardware ID del equipo del usuario (ej: 'HP-1234-5678-ABCD-EF01'). Usa '*' para cualquier PC."
    )
    parser.add_argument(
        "--days", "-d",
        type=int,
        help="Días de validez a partir de hoy (ej: 30, 365)"
    )
    parser.add_argument(
        "--date",
        help="Fecha exacta de vencimiento (formato YYYY-MM-DD)"
    )
    parser.add_argument(
        "--never", "--lifetime",
        action="store_true",
        help="Emitir licencia permanente sin fecha de expiración"
    )
    parser.add_argument(
        "--any-pc",
        action="store_true",
        help="Permitir que la clave se active en cualquier computadora (sin bloqueo de HWID)"
    )
    parser.add_argument(
        "--plan", "-p",
        default="pro",
        choices=["standard", "pro", "enterprise", "lifetime"],
        help="Nivel de plan de la licencia (default: pro)"
    )
    parser.add_argument(
        "--key-file", "-k",
        default=str(DEFAULT_PRIVATE_KEY_PATH),
        help="Ruta al archivo PEM de la clave privada"
    )
    parser.add_argument(
        "--my-hwid",
        action="store_true",
        help="Muestra el HWID de esta computadora actual y sale"
    )
    return parser.parse_args()


def interactive_mode(private_key: ed25519.Ed25519PrivateKey):
    """Asistente interactivo guiado por consola."""
    print("\n" + "=" * 50)
    print("      Generador Interactivo de Licencias HelPy")
    print("=" * 50)

    user = input("\nNombre o Alias del Cliente: ").strip()
    while not user:
        user = input("El nombre es obligatorio. Intenta de nuevo: ").strip()

    print("\n¿Deseas bloquear la clave a la computadora del usuario?")
    print("  1) Sí, ingresar el Hardware ID del usuario")
    print("  2) Usar el Hardware ID de esta computadora actual (para pruebas)")
    print("  3) No, permitir cualquier computadora (*)")
    opcion_hwid = input("Opción [1/2/3] (default: 1): ").strip() or "1"

    if opcion_hwid == "2":
        hwid = get_machine_id()
        print(f"-> Usando HWID actual: {hwid}")
    elif opcion_hwid == "3":
        hwid = "*"
        print("-> Clave universal (sin restricción de máquina)")
    else:
        hwid = input("Pega el HWID del usuario (ej: HP-XXXX-XXXX-XXXX-XXXX): ").strip().upper()
        while not hwid:
            hwid = input("HWID requerido: ").strip().upper()

    print("\nDuración de la licencia:")
    print("  1) 30 días")
    print("  2) 90 días")
    print("  3) 1 año (365 días)")
    print("  4) Permanente (vitalicia)")
    print("  5) Otra cantidad de días personalizada")
    opcion_dur = input("Opción [1/2/3/4/5] (default: 1): ").strip() or "1"

    if opcion_dur == "1":
        expiry = (date.today() + timedelta(days=30)).isoformat()
    elif opcion_dur == "2":
        expiry = (date.today() + timedelta(days=90)).isoformat()
    elif opcion_dur == "3":
        expiry = (date.today() + timedelta(days=365)).isoformat()
    elif opcion_dur == "4":
        expiry = "never"
    else:
        dias_str = input("Número de días: ").strip()
        dias = int(dias_str) if dias_str.isdigit() else 30
        expiry = (date.today() + timedelta(days=dias)).isoformat()

    plan = "pro"
    return user, hwid, expiry, plan


def main():
    args = parse_args()

    if args.my_hwid:
        print(f"\nHardware ID de este equipo: {get_machine_id()}\n")
        return

    key_path = Path(args.key_file)
    private_key = load_or_create_private_key(key_path)

    # Modo CLI directo o Interactivo
    if not args.user and not args.hwid and not args.days and not args.never:
        user, hwid, expiry, plan = interactive_mode(private_key)
    else:
        user = args.user or "Usuario HelPy"
        if args.any_pc:
            hwid = "*"
        elif args.hwid:
            hwid = args.hwid.strip().upper()
        else:
            hwid = get_machine_id()

        if args.never:
            expiry = "never"
        elif args.date:
            expiry = args.date.strip()
        elif args.days:
            expiry = (date.today() + timedelta(days=args.days)).isoformat()
        else:
            expiry = (date.today() + timedelta(days=30)).isoformat()

        plan = args.plan or "pro"

    # Generar token
    token = create_license_token(
        private_key=private_key,
        user_name=user,
        hwid=hwid,
        expiry=expiry,
        plan=plan
    )

    # Validar que el token sea verificado por LicenseManager correctamente
    mgr = LicenseManager(public_key=private_key.public_key())
    is_valid, msg, payload = mgr.validate_license_string(token, current_hwid=hwid if hwid != "*" else None)

    if not is_valid:
        print(f"[ERROR CRÍTICO] La clave generada no pudo ser verificada: {msg}")
        sys.exit(1)

    print("\n" + "=" * 60)
    print("                LICENCIA HELPY GENERADA CON ÉXITO")
    print("=" * 60)
    print(f"  Usuario:      {user}")
    print(f"  Hardware ID:  {hwid}")
    print(f"  Vencimiento:  {expiry if expiry != 'never' else 'Permanente / Vitalicia'}")
    print(f"  Plan:         {plan.upper()}")
    print("-" * 60)
    print("CLAVE DE ACTIVACIÓN (copia la línea completa a continuación):")
    print("-" * 60)
    print(token)
    print("=" * 60 + "\n")


if __name__ == "__main__":
    main()
