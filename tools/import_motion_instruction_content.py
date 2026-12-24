"""One-time development import of the user-provided instruction PDFs."""
import argparse
import json
from pathlib import Path
import re
import unicodedata

import fitz

SOURCES = [
    ("i589", "Notice of Filing - I-589", "INSTRUCCIONES PARA ENVIAR NOTICE OF FILING I589.pdf"),
    ("continuance-parole", "Continuance - I-94 or Parole", "INSTRUCCIONES PARA ENVIAR MOCIÓN  CONTINUACION I94 O PAROLE.pdf"),
    ("termination-parole", "Termination - I-94 or Parole", "INSTRUCCIONES PARA ENVIAR MOCIÓN  TERMINACION I94 O PAROLE.pdf"),
    ("termination-i130", "Termination - I-130", "INSTRUCCIONES PARA ENVIAR MOCIÓN  TERMINACION POR I130.pdf"),
    ("class-action", "Continuance - Class Action", "INSTRUCCIONES PARA ENVIAR MOCIÓN CONTINUANCE POR ESTAR EN DEMANDA COLECTIVA.pdf"),
    ("general", "General Motion", "INSTRUCCIONES PARA ENVIAR MOCIÓN GENERAL.pdf"),
    ("asylum-payment", "Notice of Filing - Asylum Payment", "INSTRUCCIONES PARA ENVIAR NOTICE OF FILING ASYLUM PAYMENT.pdf"),
    ("i485", "Notice of Filing - I-485", "INSTRUCCIONES PARA ENVIAR NOTICE OF FILING I485.pdf"),
]
TITLES = {
    "i589": "INSTRUCCIONES PARA ENVIAR NOTICE OF FILING I-589",
    "continuance-parole": "INSTRUCCIONES PARA ENVIAR MOCIÓN DE CONTINUACIÓN - I-94 O PAROLE",
    "termination-parole": "INSTRUCCIONES PARA ENVIAR MOCIÓN DE TERMINACIÓN - I-94 O PAROLE",
    "termination-i130": "INSTRUCCIONES PARA ENVIAR MOCIÓN DE TERMINACIÓN POR I-130",
    "class-action": "INSTRUCCIONES PARA ENVIAR MOCIÓN DE CONTINUACIÓN POR DEMANDA COLECTIVA",
    "i485": "INSTRUCCIONES PARA ENVIAR NOTICE OF FILING I-485",
}


def clean(value):
    return " ".join(value.split())


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("source", type=Path)
    args = parser.parse_args()
    result = []
    for code, name, filename in SOURCES:
        with fitz.open(args.source / filename) as document:
            text = "\n".join(p.get_text() for p in document)
        text = "".join(c for c in text if unicodedata.category(c) != "Cf")
        markers = list(re.finditer(r"(?m)^\s*\d+\.\s*", text))
        header = text[:markers[0].start()]
        title, disclaimer = header.split("Importante:", 1)
        steps = []
        for index, marker in enumerate(markers):
            part = clean(text[marker.end():markers[index + 1].start() if index + 1 < len(markers) else len(text)])
            if part.startswith(("De los dos paquetes", "Mande el otro paquete")):
                continue
            steps.append(part)
        closing = text.split("Luego solo debe esperar", 1)[1].split("Estas instrucciones solo tienen", 1)[0]
        warning = clean(text[text.index("NO ENVIAR ESTAS INSTRUCCIONES"):])
        result.append(dict(code=code, name=name, title=TITLES.get(code, clean(title)), disclaimer="Importante: " + clean(disclaimer),
            steps=steps, closing="Luego solo debe esperar " + clean(closing), warning=warning, source_filename=filename))
    target = Path(__file__).resolve().parents[1] / "assets" / "motion_instructions.json"
    target.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("Imported", len(result), "instruction contents; source PDFs unchanged.")


if __name__ == "__main__":
    main()
