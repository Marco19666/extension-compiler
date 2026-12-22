#!/usr/bin/env python3
"""Entry point del workflow GitHub Actions.

Legge la spec guidata da file JSON (o da stdin), la espande con i modelli
guidati (niente Java dell'utente), compila con generator.py e stampa il
percorso dell'.aix. Uso:

    python3 scripts/build_from_spec.py spec.json
    echo '{...}' | python3 scripts/build_from_spec.py -
"""
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import generator as gen
import guided


def main(argv):
    if len(argv) != 2:
        print("Uso: build_from_spec.py <spec.json | ->", file=sys.stderr)
        return 2
    raw = sys.stdin.read() if argv[1] == "-" \
        else Path(argv[1]).read_text(encoding="utf-8")
    try:
        spec = json.loads(raw)
    except json.JSONDecodeError as e:
        print(f"Spec JSON non valida: {e}", file=sys.stderr)
        return 1
    try:
        full = guided.expand(spec)
        aix, info = gen.build(full)
    except gen.GenError as e:
        print(f"Errore generazione: {e}", file=sys.stderr)
        return 1
    java_path = aix.with_suffix(".java")
    java_path.write_text(info["java"], encoding="utf-8")
    print(f"AIX={aix}")
    print(f"JAVA={java_path}")
    print(f"NAME={info['spec']['name']}")
    for entry in info["entries"]:
        print(f" - {entry}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
