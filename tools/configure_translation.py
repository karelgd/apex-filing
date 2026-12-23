"""Interactive, private API setup. Never pass the key on a command line."""
import argparse
import getpass
import json
import os
import sys
from pathlib import Path
import tempfile


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--agency-id", type=int, required=True)
    args = parser.parse_args()
    if args.agency_id < 1:
        raise SystemExit("Use the agency's numeric ID.")
    if not sys.stdin.isatty():
        raise SystemExit("Run this interactively in a private Bash console; do not pipe credentials.")
    print("This enables optional OpenAI translation for this agency with a $5 monthly Apex allowance.")
    print("Use a dedicated OpenAI project key. Disable training/data-sharing opt-in in that project.")
    print("Other applications using the key are not covered by the Apex allowance.")
    if input("Have you reviewed the bilingual notice and disabled provider data-sharing opt-in? Type YES: ").strip() != "YES":
        raise SystemExit("No changes made.")
    key = getpass.getpass("OpenAI project API key (hidden): ").strip()
    if not key.startswith("sk-") or any(c.isspace() for c in key):
        raise SystemExit("Invalid key format. No changes made.")
    path = Path(os.environ.get("APEX_TRANSLATION_CONFIG", str(Path.home() / ".apex-translation.json")))
    if path.is_symlink():
        raise SystemExit("Refusing symbolic-link configuration.")
    fd, temporary = tempfile.mkstemp(prefix=".apex-translation-", dir=path.parent)
    try:
        os.chmod(temporary, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as output:
            json.dump({"enabled": True, "agency_id": args.agency_id, "api_key": key}, output)
        os.replace(temporary, path)
    finally:
        if os.path.exists(temporary):
            os.unlink(temporary)
    print("Private translation configuration saved. No API request was made; no client data was sent.")


if __name__ == "__main__":
    main()
