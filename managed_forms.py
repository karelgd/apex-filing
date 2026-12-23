"""Edition-pinned questionnaires. No runtime field detection or name guessing."""
import json
import uuid
from functools import lru_cache
from io import BytesIO
from pathlib import Path
from xml.sax.saxutils import escape

from flask import abort, current_app, flash, redirect, render_template, request, send_file, url_for
from flask_login import current_user
from pypdf import PdfReader, PdfWriter
from pypdf.generic import NameObject

from models import CaseAnswer, CaseDocument, CaseQuestion, FormTemplate, GeneratedForm, db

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
        if client and not spec["client"]:
            continue
        q = records.get(spec["key"])
        if q is None:
            abort(503, description="This managed edition has not been installed.")
        result.append(dict(spec, id=q.id, value=saved.get(q.id, "")))
    return result


def save_answers(case, questions):
    existing = {a.question_id: a for a in case.answers}
    for spec in questions:
        key = f"question_{spec['id']}"
        if key not in request.form:
            continue
        value = request.form[key].strip()
        if len(value) > 30000:
            abort(400, description="An answer exceeds the 30,000-character limit.")
        if spec["choices"] and value and value not in [item["label"] for item in spec["choices"]]:
            abort(400, description="Select a listed answer.")
        answer = existing.get(spec["id"]) or CaseAnswer(case_id=case.id, question_id=spec["id"])
        answer.answer_text = value
        db.session.add(answer)
    db.session.flush()
    db.session.expire(case, ["answers"])
    client_questions = questions_and_answers(case, client=True)
    case.progress_percentage = round(100 * sum(bool(q["value"]) for q in client_questions) / max(1, len(client_questions)))


def client_questionnaire(case):
    questions = questions_and_answers(case, client=True)
    pages = sorted({q["page"] for q in questions})
    page = request.args.get("section", pages[0], type=int)
    if page not in pages:
        abort(404)
    current = [q for q in questions if q["page"] == page]
    if request.method == "POST":
        save_answers(case, current)
        action = request.form.get("action")
        if action == "submit":
            case.status = "Ready for Review"
        db.session.commit()
        if action in {"exit", "submit"}:
            flash("Your answers have been saved." if action == "exit" else "Your answers were sent for agency review.", "success")
            return redirect(url_for("client_dashboard"))
        index = pages.index(page)
        next_page = pages[min(index + 1, len(pages)-1)] if action == "next" else pages[max(index-1, 0)]
        return redirect(url_for("questionnaire", case_id=case.id, section=next_page))
    return render_template("managed_questionnaire.html", case=case, questions=current, all_questions=questions,
                           pages=pages, page=page, edition=catalogue()["edition"])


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
