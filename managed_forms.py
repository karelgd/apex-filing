"""Edition-pinned questionnaires. No runtime field detection or name guessing."""
import json
import uuid
from functools import lru_cache
from io import BytesIO
from pathlib import Path
from xml.sax.saxutils import escape

from flask import abort, current_app, flash, redirect, render_template, request, send_file, session, url_for
from flask_login import current_user
from pypdf import PdfReader, PdfWriter
from pypdf.generic import NameObject

from models import CaseAnswer, CaseDocument, CaseQuestion, FormTemplate, GeneratedForm, db
from managed_i589_content import PAIRS, RESERVED, SECTIONS, address_title, choice_text, question_text
from forms import US_STATES, normalize_us_phone

CODE = "I-589-20260728"
ASSETS = Path(__file__).resolve().parent / "assets" / "managed_forms"


@lru_cache(maxsize=1)
def catalogue():
    return json.loads((ASSETS / "i589-20260728.json").read_text(encoding="utf-8"))


def is_managed(code):
    return code == CODE


def install():
    """Add this edition without altering legacy questions, answers or PDFs."""
    template = FormTemplate.query.filter_by(code=CODE).first()
    if template is None:
        template = FormTemplate(code=CODE, name="I-589 - Application for Asylum (07/28/26)",
                                description="Managed edition 07/28/26", pdf_generation_strategy="managed_acroform")
        db.session.add(template)
    for index, spec in enumerate(catalogue()["questions"]):
        question = CaseQuestion.query.filter_by(case_type=CODE, field_key=spec["key"]).first()
        if question is None:
            question = CaseQuestion(case_type=CODE, field_key=spec["key"])
            db.session.add(question)
        question.prompt = spec["prompt"][:255]
        question.prompt_en = spec["prompt"]
        question.input_type = spec["kind"]
        question.sort_order = index
        question.client_visible = spec["client"]
        question.required = False
    db.session.commit()
    return template


def questions_and_answers(case, client=False):
    records = {q.field_key: q for q in CaseQuestion.query.filter_by(case_type=case.case_type).all()}
    saved = {a.question_id: a.answer_text or "" for a in case.answers}
    result = []
    for spec in catalogue()["questions"]:
        number = int(spec["key"].split("_")[1])
        if number in RESERVED or number in PAIRS.values():
            continue
        if client and not spec["client"]:
            continue
        q = records.get(spec["key"])
        if q is None:
            abort(503, description="This managed edition has not been installed.")
        item = dict(spec, id=q.id, value=saved.get(q.id, ""))
        if number in PAIRS:
            sibling = next(s for s in catalogue()["questions"] if s["key"] == f"i589_{PAIRS[number]:03}")
            item["fields"] = spec["fields"] + sibling["fields"]
            item["choices"] = [{"label": "Yes", "field": spec["fields"][0]},
                               {"label": "No", "field": sibling["fields"][0]}]
            other = records[sibling["key"]]
            item["paired_question_id"] = other.id
            if not item["value"] and saved.get(other.id) == "Yes":
                item["value"] = "No"
        item["prompt_en"], item["prompt_es"] = question_text(item)
        if not client and number in {14, 15, 17, 18}:
            item["prompt_en"] = ("Phone area code" if number in {14, 17} else "Phone number without area code") + (" (mailing address)" if number in {17, 18} else "")
        item["section_en"], item["section_es"] = SECTIONS[spec["page"]]
        item["choices"] = [dict(choice, label_es=choice_text(choice["label"]),
                                label_en=("Yes" if choice["label"].startswith("Yes") else "No" if choice["label"].startswith("No") else
                                          "Male" if choice["label"].endswith("Check Male") else "Female" if choice["label"].endswith("Check Female") else choice["label"]))
                           for choice in item["choices"]]
        result.append(item)
    return result


def client_steps(questions):
    """Group related inputs for presentation only; retain individual answer/PDF keys."""
    address_fields = [
        ("Street address", "Dirección"), ("Apartment / unit (optional)", "Apartamento / unidad (opcional)"),
        ("City", "Ciudad"), ("State", "Estado"), ("ZIP code", "Código postal"),
    ]
    groups = [
        ([9, 10, 11, 12, 13], ("What is your current U.S. address?", "¿Cuál es su dirección actual en Estados Unidos?"), address_fields, {10}),
        ([16, 19, 20, 21, 22, 23], ("Where do you receive mail, if different?", "¿Dónde recibe su correo, si es una dirección diferente?"),
         [("In care of (optional)", "A nombre de (opcional)"), *address_fields], {16, 20}),
    ]
    history_fields = [("Street address", "Dirección"), ("City / town", "Ciudad / pueblo"),
                      ("State / province / department", "Estado / provincia / departamento"), ("Country", "País"),
                      ("From (MM/YY)", "Desde (MM/AA)"), ("To (MM/YY, or Present)", "Hasta (MM/AA, o actualidad)")]
    for start in range(184, 226, 6):
        title = address_title(start)
        groups.append((list(range(start, start + 6)), title, history_fields, set()))
    by_key = {q["key"]: q for q in questions}
    grouped, consumed = {}, set()
    for numbers, title, labels, optional in groups:
        components = []
        for number, label in zip(numbers, labels):
            key = f"i589_{number:03}"
            component = dict(by_key[key], label_en=label[0], label_es=label[1], optional=number in optional)
            component["state_select"] = number in {12, 22}
            component["autocomplete"] = ({9: "address-line1", 10: "address-line2", 11: "address-level2",
                                          12: "address-level1", 13: "postal-code", 19: "address-line1",
                                          20: "address-line2", 21: "address-level2", 22: "address-level1",
                                          23: "postal-code"}).get(number, "off")
            components.append(component)
            consumed.add(key)
        complete = all(c["value"].strip() for c in components if not c["optional"])
        grouped[components[0]["key"]] = dict(components[0], kind="address", components=components,
                                             prompt_en=title[0], prompt_es=title[1], value="complete" if complete else "")
    for first, last in ((14, 15), (17, 18)):
        components = [by_key[f"i589_{number:03}"] for number in (first, last)]
        value = "".join(c["value"].strip() for c in components)
        grouped[components[0]["key"]] = dict(components[0], kind="phone", components=components,
                                             phone_value=value, value="complete" if normalize_us_phone(value) else "")
        consumed.update(c["key"] for c in components)
    return [grouped[q["key"]] if q["key"] in grouped else q for q in questions
            if q["key"] not in consumed or q["key"] in grouped]


class PhoneAnswerError(ValueError):
    pass


def save_answers(case, questions):
    submitted = request.form.copy()
    for step in questions:
        key = f"phone_{step['id']}"
        if step["kind"] != "phone" or key not in submitted:
            continue
        value = submitted[key].strip()
        normalized = normalize_us_phone(value) if value else ""
        if value and not normalized:
            raise PhoneAnswerError()
        # The client enters one number; the PDF still needs area code and local number.
        for component, part in zip(step["components"], (normalized[2:5], normalized[5:])):
            submitted[f"question_{component['id']}"] = part
    questions = [component for q in questions for component in q.get("components", [q])]
    existing = {a.question_id: a for a in case.answers}
    for spec in questions:
        key = f"question_{spec['id']}"
        if key not in submitted:
            continue
        value = submitted[key].strip()
        if len(value) > 30000:
            abort(400, description="An answer exceeds the 30,000-character limit.")
        if spec["choices"] and value and value not in [item["label"] for item in spec["choices"]]:
            abort(400, description="Select a listed answer.")
        answer = existing.get(spec["id"]) or CaseAnswer(case_id=case.id, question_id=spec["id"])
        answer.answer_text = value
        db.session.add(answer)
        if spec.get("paired_question_id") in existing:
            existing[spec["paired_question_id"]].answer_text = ""
    db.session.flush()
    db.session.expire(case, ["answers"])
    client_questions = client_steps(questions_and_answers(case, client=True))
    case.progress_percentage = round(100 * sum(bool(q["value"]) for q in client_questions) / max(1, len(client_questions)))


def client_questionnaire(case):
    questions = client_steps(questions_and_answers(case, client=True))
    aliases = {c["key"]: q["key"] for q in questions for c in q.get("components", [q])}
    resume_key = f"managed_resume_{case.id}"
    keys = [q["key"] for q in questions]
    first_missing = next((q["key"] for q in questions if not q["value"].strip()), "complete")
    selected = request.args.get("q") or session.get(resume_key) or first_missing
    selected = aliases.get(selected, selected)
    if not request.args.get("q") and request.args.get("section", type=int):
        selected = next((q["key"] for q in questions if q["page"] == request.args.get("section", type=int)), "")
    if selected != "complete" and selected not in keys:
        abort(404)
    index = keys.index(selected) if selected in keys else len(keys)
    current = questions[index] if index < len(questions) else None
    if request.method == "POST":
        # Accept already-open section forms from before the single-question release.
        legacy = not request.args.get("q") and request.args.get("section", type=int)
        posted_questions = [q for q in questions if q["page"] == legacy] if legacy else [current] if current else []
        try:
            save_answers(case, posted_questions)
        except PhoneAnswerError:
            for step in posted_questions:
                if step["kind"] == "phone":
                    step["phone_value"] = request.form.get(f"phone_{step['id']}", step["phone_value"])
            return client_page(case, questions, current, index, first_missing, phone_error=True), 400
        action = request.form.get("action")
        jump = request.form.get("jump_to") if action == "jump" else None
        jump = aliases.get(jump, jump)
        if action == "jump" and jump not in keys + ["complete"]:
            abort(400)
        if action == "submit":
            case.status = "Ready for Review"
        db.session.commit()
        next_key = keys[index+1] if index+1 < len(keys) else "complete"
        refreshed = client_steps(questions_and_answers(case, client=True))
        completed = current and next(q for q in refreshed if q["key"] == selected)["value"].strip()
        session[resume_key] = next_key if completed else selected
        if action in {"exit", "submit"}:
            flash("Your answers have been saved." if action == "exit" else "Your answers were sent for agency review.", "success")
            return redirect(url_for("client_dashboard"))
        target = jump if action == "jump" else keys[max(0, index-1)] if action == "back" else next_key
        session[resume_key] = target
        return redirect(url_for("questionnaire", case_id=case.id, q=target))
    return client_page(case, questions, current, index, first_missing)


def client_page(case, questions, current, index, first_missing, phone_error=False):
    answered = sum(bool(q["value"].strip()) for q in questions)
    percent = round(answered * 100 / max(1, len(questions)), 1)
    return render_template("managed_questionnaire.html", case=case, current_question=current,
                           all_questions=questions, current_index=index+1, first_missing=first_missing,
                           answered=answered, percent=percent, states=US_STATES, phone_error=phone_error,
                           edition=catalogue()["edition"])


def review(case, generate=False):
    questions = questions_and_answers(case)
    if request.method == "POST":
        save_answers(case, questions)
        if generate:
            data = render_pdf(case)
            folder = Path(current_app.config["UPLOAD_FOLDER"]) / "cases" / str(case.id) / "generated"
            folder.mkdir(parents=True, exist_ok=True)
            path = folder / f"i589-20260728-{uuid.uuid4().hex}.pdf"
            path.write_bytes(data)
            relative = path.relative_to(current_app.config["UPLOAD_FOLDER"]).as_posix()
            db.session.add(GeneratedForm(case_id=case.id, filename=relative))
            db.session.add(CaseDocument(case_id=case.id, uploaded_by_role=current_user.role, original_filename=path.name,
                                       stored_filename=relative, document_type="Generated Form"))
            case.status = "Generated"
            db.session.commit()
            return send_file(BytesIO(data), mimetype="application/pdf", as_attachment=True, download_name="I-589-07-28-26.pdf")
        db.session.commit()
        flash("Review edits saved.", "success")
        return redirect(url_for("case_review", case_id=case.id))
    return render_template("managed_review.html", case=case, questions=questions, edition=catalogue()["edition"])


def render_pdf(case):
    import fitz
    source = ASSETS / "i589-20260728.pdf"
    reader = PdfReader(str(source))
    fields = reader.get_fields() or {}
    writer = PdfWriter()
    writer.clone_document_from_reader(reader)
    writer.root_object["/AcroForm"].pop(NameObject("/XFA"), None)
    values = {name: "/Off" if fields[name].get("/FT") == "/Btn" else ""
              for name in catalogue()["excluded_fields"] if name in fields and "BarCode" not in name}
    for spec in catalogue()["questions"]:
        if int(spec["key"].split("_")[1]) in RESERVED:
            values.update({name: "" for name in spec["fields"]})
    continuation = []
    for spec in questions_and_answers(case):
        value = spec["value"]
        if spec["choices"]:
            for choice in spec["choices"]:
                name = choice["field"]
                if name:
                    states = fields[name].get("/_States_", [])
                    on = next((str(s) for s in states if str(s) != "/Off"), "/1")
                    values[name] = on if value == choice["label"] else "/Off"
        else:
            line_width = max(10, spec["width"] - 6)
            lines = max(1, int((spec["height"] - 4) / 10)) if spec["multiline"] else 1
            needed = sum(max(1, int(fitz.get_text_length(line, fontsize=8) / line_width) + 1)
                         for line in value.splitlines())
            if value and (len(value) > 180 or needed > lines):
                continuation.append((spec, value))
                value = f"[{len(continuation)}]"
            for name in spec["fields"]:
                values[name] = value
    missing = set(values) - set(fields)
    if missing:
        raise ValueError(f"Managed PDF fields missing: {sorted(missing)}")
    for page in writer.pages:
        writer.update_page_form_field_values(page, values, auto_regenerate=False)
    if continuation:
        from reportlab.lib.styles import getSampleStyleSheet
        from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer
        buffer = BytesIO()
        styles = getSampleStyleSheet()
        story = [Paragraph("I-589 (07/28/26) - Additional Information", styles["Title"]),
                 Paragraph(escape(case.client.full_name) + " - A-Number: " + escape(case.client.a_number or "Not provided"), styles["Normal"])]
        for number, (spec, value) in enumerate(continuation, 1):
            story.extend([Spacer(1, 12), Paragraph(f"Continuation {number} - Form page {spec['page']}", styles["Heading2"]),
                          Paragraph(escape(spec["prompt"]), styles["Normal"]), Spacer(1, 8),
                          Paragraph(escape(value).replace("\n", "<br/>"), styles["Normal"])])
        SimpleDocTemplate(buffer).build(story)
        writer.append(PdfReader(buffer))
    output = BytesIO()
    writer.write(output)
    return output.getvalue()
