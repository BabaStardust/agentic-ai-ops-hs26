"""Kritiker (Aufgabe 5) als privaten Hugging Face Space deployen.

    uv run --with huggingface_hub python scripts/deploy_critic_space.py [space-name]

Voraussetzungen: `hf auth login` (Token mit Schreibrecht) und .env.critic aus
scripts/set_critic_key.py. Der Gemini-Key wird als Space-Secret gesetzt und nie ausgegeben.
Am Ende trägt das Skript CRITIC_A2A_URL und CRITIC_HF_TOKEN in die lokale .env ein.
"""

import sys
import tempfile
from pathlib import Path

from huggingface_hub import HfApi, get_token

ROOT = Path(__file__).resolve().parent.parent
CRITIC = ROOT / "a2a_agents" / "critic"
SPACE_README = """---
title: Summary Critic
emoji: 🔍
colorFrom: yellow
colorTo: gray
sdk: docker
app_port: 7860
pinned: false
---

A2A-Agent, der Zusammenfassungen bewertet (CAS AI Operations, Agentic AI Ops, Aufgabe 5).
Agent Card: `/.well-known/agent-card.json`
"""


def read_env(path: Path) -> dict[str, str]:
    values = {}
    for line in path.read_text().splitlines():
        if "=" in line and not line.lstrip().startswith("#"):
            key, _, value = line.partition("=")
            values[key.strip()] = value.strip()
    return values


def set_env_value(path: Path, key: str, value: str) -> None:
    lines = path.read_text().splitlines() if path.exists() else []
    lines = [line for line in lines if not line.startswith(f"{key}=")]
    lines.append(f"{key}={value}")
    path.write_text("\n".join(lines) + "\n")


def main() -> None:
    space_name = sys.argv[1] if len(sys.argv) > 1 else "summary-critic"
    gemini_key = read_env(ROOT / ".env.critic")["GOOGLE_API_KEY"]
    api = HfApi()
    user = api.whoami()["name"]
    repo_id = f"{user}/{space_name}"
    host = f"{user.lower()}-{space_name.lower()}.hf.space"

    api.create_repo(repo_id, repo_type="space", space_sdk="docker", private=True, exist_ok=True)
    api.add_space_secret(repo_id, "GOOGLE_API_KEY", gemini_key)
    for key, value in {
        "GOOGLE_GENAI_USE_VERTEXAI": "FALSE",
        "PUBLIC_HOST": host,
        "PUBLIC_PORT": "443",
        "PUBLIC_PROTOCOL": "https",
    }.items():
        api.add_space_variable(repo_id, key, value)

    with tempfile.TemporaryDirectory() as tmp:
        folder = Path(tmp)
        for name in ("Dockerfile", "requirements.txt", "server.py"):
            (folder / name).write_bytes((CRITIC / name).read_bytes())
        (folder / "README.md").write_text(SPACE_README)
        api.upload_folder(repo_id=repo_id, repo_type="space", folder_path=folder,
                          commit_message="Deploy summary critic")

    set_env_value(ROOT / ".env", "CRITIC_A2A_URL", f"https://{host}")
    set_env_value(ROOT / ".env", "CRITIC_HF_TOKEN", get_token())
    print(f"Space: https://huggingface.co/spaces/{repo_id} (privat)")
    print(f"A2A-URL: https://{host}  -> in .env eingetragen, samt CRITIC_HF_TOKEN")


if __name__ == "__main__":
    main()
