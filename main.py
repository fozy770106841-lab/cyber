 """
main.py
=======
Entry point for CipherMaster Pro.

RESPONSIBILITIES (per architecture spec):
    1. Detect the runtime platform (Desktop OS vs Android/Mobile).
    2. Launch the matching frontend: desktop_ui (CustomTkinter) or
       mobile_ui (Flet) — whichever applies.
    3. NEVER crash. Every failure path is caught and degrades gracefully
       instead of throwing a raw traceback at the user (Zero-Crash Architecture).

CURRENT BUILD STATUS:
    desktop_ui/ is fully built — Cipher Workbench, File Encryptor,
    Steganography, Zero-Knowledge Vault (categories, TOTP, Trash, backup,
    PDF/CSV export), Encrypted Notes, Password Generator, File Integrity
    Checker, Secure Shredder, Audit Log, system tray, keyboard shortcuts.
    mobile_ui/ has not been started yet.

    If customtkinter isn't installed (or desktop_ui fails to import for
    any other reason), this file falls back to a CLI Demo Mode. BE HONEST
    ABOUT ITS SCOPE: the CLI only covers core/ciphers.py (the 11 classical
    ciphers + AES-256-GCM + RSA-4096-OAEP) and core/password_gen.py —
    modules that need zero GUI/file-dialog interaction to be useful. It
    does NOT cover the Vault, File Encryptor, Steganography, Notes,
    Integrity Checker, or Shredder — those genuinely need a window to
    pick files and manage state, so `pip install customtkinter` is the
    real fix rather than re-implementing all of that as a second CLI.

Run it:
    python main.py                  -> auto-detects platform, launches Desktop UI
    python main.py --ui cli         -> force CLI demo mode (ciphers + password gen only)
    python main.py --ui desktop     -> force desktop UI
    python main.py --ui mobile      -> force mobile UI (once it exists)
"""

from __future__ import annotations

import argparse
import os
import sys
import traceback

# core/ is pure logic, safe to import directly — no UI dependencies inside it.
from core import ciphers as c
from core import password_gen as pg


# ──────────────────────────────────────────────────────────────────────────
# PLATFORM DETECTION
# ──────────────────────────────────────────────────────────────────────────

def detect_platform() -> str:
    """
    Returns 'mobile' if running under Android (Flet/Buildozer/Kivy runtime
    sets these env vars / sys attributes), otherwise 'desktop'.
    """
    try:
        if "ANDROID_ARGUMENT" in os.environ or "ANDROID_BOOTLOGO" in os.environ:
            return "mobile"
        if hasattr(sys, "getandroidapilevel"):
            return "mobile"
        return "desktop"
    except Exception:
        # If detection itself fails for any reason, default safely to desktop.
        return "desktop"


# ──────────────────────────────────────────────────────────────────────────
# UI LAUNCHERS (each tries the real UI first, reports clearly if missing)
# ──────────────────────────────────────────────────────────────────────────

def launch_desktop() -> bool:
    """Attempts to launch the CustomTkinter desktop app. Returns True if launched."""
    try:
        from desktop_ui.app import run_desktop_app
        run_desktop_app()
        return True
    except ModuleNotFoundError as e:
        print(f"[main.py] Could not launch the Desktop UI — missing dependency: {e}")
        print("[main.py] Run: pip install -r requirements.txt")
        return False
    except Exception as e:
        print(f"[main.py] desktop_ui failed to launch: {e}")
        traceback.print_exc()
        return False


def launch_mobile() -> bool:
    """Attempts to launch the Flet mobile app. Returns True if launched."""
    try:
        from mobile_ui.app import run_mobile_app  # not built yet
        run_mobile_app()
        return True
    except ModuleNotFoundError:
        print("[main.py] mobile_ui module not found yet — it hasn't been built in this project stage.")
        return False
    except Exception as e:
        print(f"[main.py] mobile_ui failed to launch: {e}")
        traceback.print_exc()
        return False


# ──────────────────────────────────────────────────────────────────────────
# CLI DEMO MODE — fully functional fallback, exercises every core function
# ──────────────────────────────────────────────────────────────────────────

def _prompt(label: str, default: str = None) -> str:
    suffix = f" [{default}]" if default is not None else ""
    val = input(f"{label}{suffix}: ").strip()
    return val if val else (default or "")


def _print_header(title: str) -> None:
    print("\n" + "=" * 60)
    print(f"  {title}")
    print("=" * 60)


def _run_classical(choice: str, registry_entry: dict) -> None:
    """Dispatches a classical cipher menu choice to the right core function."""
    label = registry_entry["label"]
    needs_key = registry_entry["needs_key"]
    _print_header(label)

    action = _prompt("Encrypt or Decrypt? (e/d)", "e").lower()
    text = _prompt("Enter text")

    try:
        if choice == "caesar":
            shift = int(_prompt("Shift (integer)", "3"))
            ok, result = c.caesar_encrypt(text, shift) if action == "e" else c.caesar_decrypt(text, shift)
        elif choice == "rot13":
            ok, result = c.rot13(text)
        elif choice == "atbash":
            ok, result = c.atbash(text)
        elif choice == "vigenere":
            key = _prompt("Key (letters only)", "KEY")
            ok, result = c.vigenere_encrypt(text, key) if action == "e" else c.vigenere_decrypt(text, key)
        elif choice == "affine":
            a = int(_prompt("Value 'a' (must be coprime with 26)", "5"))
            b = int(_prompt("Value 'b'", "8"))
            ok, result = c.affine_encrypt(text, a, b) if action == "e" else c.affine_decrypt(text, a, b)
        elif choice == "railfence":
            rails = int(_prompt("Number of rails", "3"))
            ok, result = c.railfence_encrypt(text, rails) if action == "e" else c.railfence_decrypt(text, rails)
        elif choice == "playfair":
            key = _prompt("Key (letters only)", "PLAYFAIREXAMPLE")
            ok, result = c.playfair_encrypt(text, key) if action == "e" else c.playfair_decrypt(text, key)
        elif choice == "polybius":
            ok, result = c.polybius_encrypt(text) if action == "e" else c.polybius_decrypt(text)
        elif choice == "beaufort":
            key = _prompt("Key (letters only)", "KEY")
            ok, result = c.beaufort_cipher(text, key)  # reciprocal: same call both ways
        elif choice == "autokey":
            key = _prompt("Primer key (letters only)", "QUEEN")
            ok, result = c.autokey_encrypt(text, key) if action == "e" else c.autokey_decrypt(text, key)
        elif choice == "substitution":
            key = _prompt("26-letter substitution alphabet", "QWERTYUIOPASDFGHJKLZXCVBNM")
            ok, result = c.substitution_encrypt(text, key) if action == "e" else c.substitution_decrypt(text, key)
        else:
            ok, result = False, "Unknown cipher selection."
    except ValueError as e:
        ok, result = False, f"Invalid numeric input: {e}"

    if ok:
        print(f"\n  ✅ Result: {result}\n")
    else:
        print(f"\n  ❌ Error: {result}\n")


def _run_aes_demo() -> None:
    _print_header("AES-256-GCM (Authenticated Symmetric Encryption)")
    action = _prompt("Encrypt or Decrypt? (e/d)", "e").lower()
    password = _prompt("Master password", "MasterPass123!")

    if action == "e":
        text = _prompt("Plaintext to encrypt")
        ok, result = c.aes_gcm_encrypt_text(text, password)
        if ok:
            print(f"\n  ✅ Encrypted blob (base64, store this):\n  {result}\n")
        else:
            print(f"\n  ❌ Error: {result}\n")
    else:
        blob = _prompt("Paste the base64 encrypted blob")
        ok, result = c.aes_gcm_decrypt_text(blob, password)
        if ok:
            print(f"\n  ✅ Decrypted plaintext: {result}\n")
        else:
            print(f"\n  ❌ Error: {result}\n")


def _run_rsa_demo() -> None:
    _print_header("RSA-4096-OAEP (Key Exchange Simulation)")
    print("  Generating a fresh RSA-4096 keypair... (this may take a few seconds)")
    ok, keys = c.rsa_generate_keypair()
    if not ok:
        print(f"\n  ❌ Error: {keys}\n")
        return

    message = _prompt("Message to encrypt (e.g. a simulated AES session key)", "my-secret-session-key")
    ok2, ciphertext = c.rsa_encrypt(message, keys["public_pem"])
    if not ok2:
        print(f"\n  ❌ Encryption error: {ciphertext}\n")
        return
    print(f"\n  ✅ Encrypted (base64): {ciphertext[:80]}...\n")

    ok3, plaintext = c.rsa_decrypt(ciphertext, keys["private_pem"])
    if ok3:
        print(f"  ✅ Decrypted back with private key: {plaintext}\n")
    else:
        print(f"  ❌ Decryption error: {plaintext}\n")


def _run_password_gen_demo() -> None:
    _print_header("Password Generator")
    mode = _prompt("Random password or passphrase? (p/w)", "p").lower()

    if mode == "w":
        count = int(_prompt("Number of words", "5"))
        ok, result = pg.generate_passphrase(word_count=count)
    else:
        length = int(_prompt("Length", "16"))
        use_symbols = _prompt("Include symbols? (y/n)", "y").lower() == "y"
        ok, result = pg.generate_password(length, use_symbols=use_symbols)

    if ok:
        print(f"\n  ✅ Password: {result['password']}")
        print(f"     Strength: {result['strength']} ({result['bits']} bits of entropy)\n")
    else:
        print(f"\n  ❌ Error: {result}\n")


def run_cli_demo() -> None:
    """Main interactive menu loop. Wrapped by main() in a top-level try/except."""
    print("\n" + "#" * 60)
    print("#  CIPHERMASTER PRO — CLI FALLBACK MODE                  #")
    print("#" * 60)
    print("This is a ciphers-only fallback (the Desktop UI couldn't be launched).")
    print("Covers: classical ciphers, AES-256-GCM, RSA-4096-OAEP, and the password")
    print("generator. The Vault, File Encryptor, Steganography, Notes, Integrity")
    print("Checker, and Shredder all need a window and are NOT available here —")
    print("run 'pip install -r requirements.txt' and relaunch for the full app.")

    menu_order = [
        "caesar", "rot13", "atbash", "vigenere", "affine", "railfence",
        "playfair", "polybius", "beaufort", "autokey", "substitution",
        "aes256gcm", "rsa4096", "passwordgen",
    ]
    extra_labels = {"passwordgen": "🎲 Password Generator"}

    while True:
        _print_header("MAIN MENU")
        for idx, key in enumerate(menu_order, start=1):
            label = extra_labels.get(key) or c.CIPHER_REGISTRY[key]["label"]
            print(f"  {idx:>2}. {label}")
        print(f"  {len(menu_order) + 1:>2}. Exit")

        choice_raw = _prompt("\nSelect an option (number)")
        if not choice_raw.isdigit():
            print("  ⚠️  Please enter a valid number.")
            continue

        choice_num = int(choice_raw)
        if choice_num == len(menu_order) + 1:
            print("\nGoodbye! 👋")
            break
        if not (1 <= choice_num <= len(menu_order)):
            print("  ⚠️  Out of range, try again.")
            continue

        selected = menu_order[choice_num - 1]
        try:
            if selected == "aes256gcm":
                _run_aes_demo()
            elif selected == "rsa4096":
                _run_rsa_demo()
            elif selected == "passwordgen":
                _run_password_gen_demo()
            else:
                _run_classical(selected, c.CIPHER_REGISTRY[selected])
        except KeyboardInterrupt:
            raise
        except Exception as e:
            # Zero-Crash Architecture: never let a single operation kill the app.
            print(f"\n  ❌ Unexpected error in this operation: {e}\n")


# ──────────────────────────────────────────────────────────────────────────
# ENTRY POINT
# ──────────────────────────────────────────────────────────────────────────

def main() -> None:
    parser = argparse.ArgumentParser(description="CipherMaster Pro entry point")
    parser.add_argument(
        "--ui",
        choices=["auto", "desktop", "mobile", "cli"],
        default="auto",
        help="Force a specific frontend. Default: auto-detect platform.",
    )
    args = parser.parse_args()

    try:
        target = args.ui if args.ui != "auto" else detect_platform()
        print(f"[main.py] Target platform/UI: {target}")

        launched = False
        if target == "desktop":
            launched = launch_desktop()
        elif target == "mobile":
            launched = launch_mobile()
        elif target == "cli":
            launched = False  # force fallthrough to CLI demo below

        if not launched:
            if target in ("desktop", "mobile"):
                print(f"[main.py] Falling back to CLI mode since the '{target}' UI couldn't be launched.\n")
            run_cli_demo()

    except KeyboardInterrupt:
        print("\n\n[main.py] Interrupted by user. Exiting safely.")
        sys.exit(0)
    except Exception as e:
        # Absolute last line of defense — the app must never show a raw crash.
        print(f"\n[main.py] A critical error occurred but was contained: {e}")
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()
