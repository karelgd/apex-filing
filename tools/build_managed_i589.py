"""Build the checked-in I-589 catalogue once, not during uploads or requests."""
import json
import re
from pathlib import Path

import fitz

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "assets" / "managed_forms" / "i589-20260728.pdf"


def build():
    sections = ["About you", "Your spouse and children", "Your children (continued)",
                "Your background", "Your application", "Your application (continued)",
                "Additional information", "Additional information (continued)",
                "Applicant and preparer details", "Interview and hearing (reserved)",
                "Additional children", "Additional information supplement"]
    document = fitz.open(SOURCE)
    questions, excluded = [], []
    for page_no, page in enumerate(document, 1):
        groups = {}
        for widget in sorted(page.widgets() or [], key=lambda w: (round(w.rect.y0 / 14), w.rect.x0)):
            label = " ".join((widget.field_label or "").split())
            if "BarCode" in widget.field_name or page_no == 10 or "can not be signed electronically" in label:
                excluded.append(widget.field_name)
                continue
            if not label:
                raise ValueError(f"Missing label: {widget.field_name}")
            group = re.sub(r"\[\d+\]$", "", widget.field_name) if widget.field_type_string == "CheckBox" else widget.field_name
            groups.setdefault(group, []).append((widget, label))
        for group, entries in groups.items():
            first, label = entries[0]
            choices = []
            if first.field_type_string == "CheckBox":
                for widget, text in entries:
                    choice = re.split(r"\bSelect[.:]?\s*", text, flags=re.I)[-1].strip(" .")
                    choices.append({"label": choice, "field": widget.field_name})
                if len(entries) == 1:
                    choices = [{"label": "Yes", "field": first.field_name}, {"label": "No", "field": None}]
                label = re.split(r"\bSelect[.:]?\s*", label, flags=re.I)[0].strip()
            label = re.sub(r"Information About (?:Your [Aa]pplication|You)\.?\s*", "", label)
            label = re.sub(r"^Part\.?\s*A\.?\s*(?:I{1,3}|[123])\.\s*", "", label)
            questions.append({"key": f"i589_{len(questions)+1:03}", "page": page_no,
                              "section": sections[page_no-1], "prompt": label,
                              "kind": "select" if choices else "textarea" if first.rect.height > 35 else "text",
                              "width": round(first.rect.width, 2), "height": round(first.rect.height, 2),
                              "multiline": bool(first.field_flags & fitz.PDF_TX_FIELD_IS_MULTILINE),
                              "choices": choices, "fields": [w.field_name for w, _ in entries],
                              "client": page_no != 9 or not (label.lower().startswith("part e.") or any(term in label.lower() for term in ("preparer", "attorney", "representative")))})
    result = {"code": "I-589-20260728", "edition": "07/28/26", "source": "https://www.uscis.gov/i-589",
              "questions": questions, "excluded_fields": excluded}
    (SOURCE.parent / "i589-20260728.json").write_text(json.dumps(result, indent=2, ensure_ascii=True) + "\n", encoding="utf-8")
    print(f"Built {len(questions)} questions; {len(excluded)} reserved/signature/barcode fields excluded.")


if __name__ == "__main__":
    build()
