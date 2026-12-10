"""Gemini-API-Key für den Kritiker sicher hinterlegen.

    uv run python scripts/set_critic_key.py

Die Eingabe ist verdeckt. Der Key landet nur in .env.critic (gitignored, Rechte 600),
wird nie ausgegeben und einmal kurz gegen die Gemini API geprüft.
"""

import getpass
import os
from pathlib import Path

TARGET = Path(__file__).resolve().parent.parent / ".env.critic"


def main() -> None:
    key = getpass.getpass("Gemini-API-Key (Eingabe unsichtbar, Enter zum Abschliessen): ").strip()
    if not key:
        print("Abgebrochen, nichts gespeichert.")
        return
    if not key.startswith("AIza"):
        print("Hinweis: Gemini-Keys aus AI Studio beginnen normalerweise mit 'AIza'.")

    print("Prüfe den Key gegen die Gemini API …")
    try:
        from google import genai

        client = genai.Client(api_key=key, vertexai=False)
        client.models.generate_content(model="gemini-3.5-flash", contents="Antworte nur mit: ok")
        print("Key funktioniert.")
    except Exception as exc:  # noqa: BLE001
        reason = str(exc).replace(key, "<key>")[:160]
        if getattr(exc, "code", None) in (400, 401, 403):
            print(f"Google lehnt den Key ab: {reason}")
            print("Nichts gespeichert. Einen Key holst du unter https://aistudio.google.com/apikey")
            return
        print(f"Key ist gültig, aber der Aufruf scheitert: {reason}")
        print("Gespeichert wird er trotzdem (z. B. Guthaben in AI Studio aufladen).")

    fd = os.open(TARGET, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as fh:
        fh.write(f"GOOGLE_API_KEY={key}\nGOOGLE_GENAI_USE_VERTEXAI=FALSE\n")
    os.chmod(TARGET, 0o600)
    print(f"Gespeichert in {TARGET.name} (nur für dich lesbar, nicht im Git).")


if __name__ == "__main__":
    main()
