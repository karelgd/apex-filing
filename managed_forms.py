"""Edition-pinned questionnaires. No runtime field detection or name guessing."""
import json
import uuid
from datetime import datetime
from functools import lru_cache
from io import BytesIO
from pathlib import Path
from xml.sax.saxutils import escape
from zoneinfo import ZoneInfo

from flask import abort, current_app, flash, redirect, render_template, request, send_file, session, url_for
from flask_login import current_user
from pypdf import PdfReader, PdfWriter
from pypdf.generic import NameObject

from models import CaseAnswer, CaseDocument, CaseQuestion, FormTemplate, GeneratedForm, db
from managed_i589_content import PAIRS, RESERVED, SECTIONS, address_title, choice_text, question_text
from forms import US_STATES, normalize_us_phone
from managed_i589_workflow import (DATA_KEY, MAX_ROWS, SIBLING_FIELDS, NARRATIVE_CONTROLS,
                                    NARRATIVE_GROUPS, Branches, apply_branches, workflow_specs)
import managed_translation
from pdf_downloads import final_pdf_filename

CODE = "I-589-20260728"
ASSETS = Path(__file__).resolve().parent / "assets" / "managed_forms"
MANAGED_ASSETS = {
    CODE: ('i589-20260728', 12),
    'I-485-CAA-20260918': ('i485-caa-20260918', 24),
    'I-765-C9-20250821': ('i765-c9-20250821', 7),
}


@lru_cache(maxsize=1)
def catalogue():
    return json.loads((ASSETS / "i589-20260728.json").read_text(encoding="utf-8"))


def is_managed(code):
    return code in MANAGED_ASSETS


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
    workflow_question(create=True)
    db.session.commit()
    return template


def workflow_question(create=False):
    question = CaseQuestion.query.filter_by(case_type=CODE, field_key=DATA_KEY).first()
    if question is None and create:
        question = CaseQuestion(case_type=CODE, field_key=DATA_KEY, prompt="Managed questionnaire navigation data",
                                input_type="textarea", client_visible=False, required=False)
        db.session.add(question)
        db.session.flush()
    return question


def workflow_values(case):
    question = workflow_question()
    saved = next((a.answer_text for a in case.answers if question and a.question_id == question.id), "")
    if not saved:
        return {}
    data = json.loads(saved)
    if not isinstance(data, dict) or not all(isinstance(v, str) for v in data.values()):
        abort(503, description="Questionnaire navigation data needs agency review.")
    return data


def questions_and_answers(case, client=False):
    records = {q.field_key: q for q in CaseQuestion.query.filter_by(case_type=case.case_type).all()}
    saved = {a.question_id: a.answer_text or "" for a in case.answers}
    result = []
    for spec in catalogue()["questions"]:
        number = int(spec["key"].split("_")[1])
        if number in RESERVED or number in PAIRS.values():
            continue
        if client and (not spec["client"] or 315 <= number <= 320 or number == 322):
            continue
        q = records.get(spec["key"])
        if q is None:
            abort(503, description="This managed edition has not been installed.")
        item = dict(spec, id=q.id, value=saved.get(q.id, ""))
        if number == 320:
            item["value"] = next(choice["label"] for choice in spec["choices"] if choice["label"].startswith("Yes"))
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
        if number == 87:
            item.update(kind="number", minimum=1, maximum=MAX_ROWS)
        if not client and number in {14, 15, 17, 18}:
            item["prompt_en"] = ("Phone area code" if number in {14, 17} else "Phone number without area code") + (" (mailing address)" if number in {17, 18} else "")
        item["section_en"], item["section_es"] = SECTIONS[spec["page"]]
        item["choices"] = [dict(choice, label_es=choice_text(choice["label"]),
                                label_en=("Yes" if choice["label"].startswith("Yes") else "No" if choice["label"].startswith("No") else
                                          "Male" if choice["label"].endswith("Check Male") else "Female" if choice["label"].endswith("Check Female") else choice["label"]))
                           for choice in item["choices"]]
        result.append(item)
    return result


def client_steps(questions, workflow=None):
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
    steps = [grouped[q["key"]] if q["key"] in grouped else q for q in questions
             if q["key"] not in consumed or q["key"] in grouped]
    if workflow is None:
        return steps
    active = apply_branches(steps, questions, workflow)
    result = []
    for step in active:
        if step.get("repeat_name") != "residence":
            result.append(step)
        elif step["repeat_column"] == 0:
            components = [dict(q, label_en=label[0], label_es=label[1], autocomplete="off", state_select=False)
                          for q, label in zip([q for q in active if q.get("repeat_name") == "residence" and q["repeat_row"] == step["repeat_row"]], history_fields)]
            en, es = address_title(196 + (step["repeat_row"] - 1) * 6)
            result.append(dict(step, kind="address", components=components, prompt_en=en, prompt_es=es,
                               value="complete" if all(q["value"].strip() for q in components) else ""))
    # Keep the pre-entry address and its branching decision on the same screen.
    country = next(q for q in result if q["key"] == "flow_persecution_country")
    before_us = next(q for q in result if q["key"] == "i589_184")
    before_us.update(address_components=before_us["components"], followup=country,
                     components=before_us["components"] + [country],
                     value="complete" if before_us["value"] and country["value"] else "")
    result.remove(country)
    addresses = [q for q in result if q["kind"] == "address" and
                 (q.get("repeat_name") == "residence" or q["key"] in {f"i589_{n:03}" for n in range(196, 226, 6)})]
    if addresses:
        blocks = []
        for index, address in enumerate(addresses, 1):
            en, es = (("Please enter your current address again.", "Complete aquí nuevamente su dirección actual.") if index == 1 else
                      ("Please enter another address where you have lived.", "Complete aquí otra de las direcciones donde ha vivido."))
            blocks.append(dict(address, prompt_en=en, prompt_es=es, address_number=index))
        history = dict(addresses[0], kind="address_history", blocks=blocks,
                       components=[field for block in blocks for field in block["components"]],
                       prompt_en="Please enter the addresses where you have lived during the past five years.",
                       prompt_es="Por favor, complete las direcciones donde ha vivido en los últimos cinco años.",
                       value="complete" if all(block["value"] for block in blocks) else "")
        result = [history if q is addresses[0] else q for q in result if q not in addresses or q is addresses[0]]
    schools = [q for q in result if q.get("repeat_name") == "school" or
               (q["key"].startswith("i589_") and 226 <= int(q["key"].split("_")[1]) <= 245)]
    if schools:
        labels = [("School name", "Nombre de la escuela"), ("Type of school", "Tipo de escuela"),
                  ("School address", "Dirección de la escuela"), ("From (MM/YY)", "Desde (MM/AA)"),
                  ("To (MM/YY)", "Hasta (MM/AA)")]
        blocks = []
        for offset in range(0, len(schools), 5):
            fields = [dict(q, prompt_en=label[0], prompt_es=label[1], school_column=column)
                      for column, (q, label) in enumerate(zip(schools[offset:offset + 5], labels))]
            blocks.append(dict(number=offset // 5 + 1, components=fields))
        history = dict(schools[0], kind="school_history", blocks=blocks,
                       components=[field for block in blocks for field in block["components"]],
                       prompt_en="Please enter the schools you have attended, starting with the most recent.",
                       prompt_es="Por favor, complete las escuelas a las que ha asistido, comenzando por la más reciente.",
                       value="complete" if all(q["value"].strip() for q in schools) else "")
        result = [history if q is schools[0] else q for q in result if q not in schools or q is schools[0]]
    jobs = [q for q in result if q.get("repeat_name") == "job" or
            (q["key"].startswith("i589_") and 246 <= int(q["key"].split("_")[1]) <= 257)]
    if jobs:
        labels = [("Employer name and address", "Nombre y dirección del empleador"), ("Occupation", "Ocupación"),
                  ("From (MM/YY)", "Desde (MM/AA)"), ("To (MM/YY, or Present)", "Hasta (MM/AA, o actualidad)")]
        blocks = []
        for offset in range(0, len(jobs), 4):
            fields = [dict(q, prompt_en=label[0], prompt_es=label[1], work_column=column)
                      for column, (q, label) in enumerate(zip(jobs[offset:offset + 4], labels))]
            blocks.append(dict(number=offset // 4 + 1, components=fields))
        history = dict(jobs[0], kind="work_history", blocks=blocks,
                       components=[field for block in blocks for field in block["components"]],
                       prompt_en="Please enter your workplaces during the past five years, starting with your current or most recent job.",
                       prompt_es="Por favor, complete sus lugares de trabajo de los últimos cinco años, comenzando por el actual o más reciente.",
                       value="complete" if all(q["value"].strip() for q in jobs) else "")
        result = [history if q is jobs[0] else q for q in result if q not in jobs or q is jobs[0]]
    branches = Branches(questions, workflow)
    candidates = {q["key"]: q for q in questions + workflow_specs(questions, workflow)}
    children, child_blocks = [], []
    child_labels = [
        ('A-Number (if any)', 'Número A (si tiene)'), ('Passport or ID number (if any)', 'Número de pasaporte o identificación (si tiene)'),
        ('Marital status', 'Estado civil'), ('U.S. Social Security number (if any)', 'Número de Seguro Social de EE. UU. (si tiene)'),
        ('Last names', 'Apellidos'), ('First name', 'Nombre'), ('Middle name (optional)', 'Segundo nombre (opcional)'),
        ('Date of birth (MM/DD/YYYY)', 'Fecha de nacimiento (MM/DD/AAAA)'), ('City and country of birth', 'Ciudad y país de nacimiento'),
        ('Nationality / citizenship', 'Nacionalidad / ciudadanía'), ('Race, ethnic or tribal group', 'Raza, grupo étnico o tribal'),
        ('Sex', 'Sexo'), ('Is this child in the United States?', '¿Este hijo está en Estados Unidos?'),
        ('Current location (city and country)', 'Ubicación actual (ciudad y país)'),
        ('Place of last U.S. entry', 'Lugar de la última entrada a Estados Unidos'),
        ('Date of last U.S. entry (MM/DD/YYYY)', 'Fecha de la última entrada a Estados Unidos (MM/DD/AAAA)'),
        ('I-94 number (if any)', 'Número I-94 (si tiene)'), ('Status at last admission', 'Estatus en la última admisión'),
        ('Current immigration status', 'Estatus migratorio actual'), ('Authorized stay expiration (if any)', 'Vencimiento de la estadía autorizada (si aplica)'),
        ('Is this child in immigration court proceedings?', '¿Este hijo está en un proceso ante la corte de inmigración?'),
        ('Include this child in this application?', '¿Desea incluir a este hijo en esta solicitud?')]
    for row in range(1, branches.count('children') + 1):
        start = 88 + (row-1)*24 if row <= 4 else 337 + (row-5)*22
        keys = [f'i589_{n:03}' for n in range(start, start+(24 if row <= 4 else 22))] if row <= 6 else [f'flow_extra_child_{row}_{column}' for column in range(24)]
        control = candidates[keys[12]]
        components = []
        for column, key in enumerate(keys):
            if key not in candidates:
                continue
            spec = candidates[key]
            condition = 'no' if column == 13 else 'yes' if column >= 14 else ''
            label_index = column if 5 <= row <= 6 or column < 18 else {18:20,19:20,20:18,21:19,22:21,23:21}[column]
            en, es = child_labels[label_index]
            components.append(dict(spec, child_condition=condition, child_control=control['id'],
                visible=branches.active(spec), prompt_en=en, prompt_es=es,
                optional=column in {0,1,3,6} or 'if any' in spec['prompt'].lower()))
        children.extend(components)
        child_blocks.append(dict(number=row, components=components,
            complete=all(q['value'].strip() for q in components if q['visible'] and not q['optional'])))
    if children:
        group = dict(children[0], kind='children', blocks=child_blocks, components=children,
            prompt_en="Please enter information for each of your children.",
            prompt_es="Por favor, complete la información de cada uno de sus hijos.",
            value='complete' if all(block['complete'] for block in child_blocks) else '')
        child_keys = {q['key'] for q in children}
        result = [group if q['key'] == group['key'] else q for q in result
                  if q['key'] not in child_keys or q['key'] == group['key']]
    sibling_count = branches.count("siblings")
    siblings = []
    for row in range(1, sibling_count + 1):
        keys = [f"i589_{n:03}" for n in SIBLING_FIELDS[row - 1]] if row <= 4 else [f"flow_extra_sibling_{row}_{column}" for column in range(4)]
        siblings.extend(candidates[key] for key in keys)
    if siblings:
        labels = [("Full name", "Nombre completo"), ("City/town and country of birth", "Ciudad o pueblo y país de nacimiento"),
                  ("Has this person passed away?", "¿Ha fallecido esta persona?"),
                  ("Current location (city and country)", "Ubicación actual (ciudad y país)")]
        blocks = []
        for offset in range(0, len(siblings), 4):
            fields = [dict(q, prompt_en=label[0], prompt_es=label[1], sibling_column=column)
                      for column, (q, label) in enumerate(zip(siblings[offset:offset + 4], labels))]
            complete = all(q["value"].strip() for q in fields[:3]) and (not fields[2]["value"].startswith("No") or bool(fields[3]["value"].strip()))
            blocks.append(dict(number=offset // 4 + 1, components=fields, complete=complete))
        history = dict(siblings[0], kind="siblings", blocks=blocks,
                       components=[field for block in blocks for field in block["components"]],
                       prompt_en="Please enter your siblings' information.",
                       prompt_es="Por favor, complete la información de sus hermanos y hermanas.",
                       value="complete" if all(block["complete"] for block in blocks) else "")
        result = [history if q is siblings[0] else q for q in result if q not in siblings or q is siblings[0]]
    for numbers in NARRATIVE_GROUPS:
        components = []
        for number in numbers:
            component = dict(by_key[f"i589_{number:03}"])
            controls = NARRATIVE_CONTROLS.get(number, (302, 303) if number == 304 else ())
            component.update(controls=[str(by_key[f"i589_{n:03}"]["id"]) for n in controls],
                             controls_any=number == 304,
                             visible=Branches(questions, workflow).active(component))
            components.append(component)
        group = dict(components[0], kind="conditional", components=components,
                     value="complete" if all(q["value"].strip() for q in components if q["visible"]) else "")
        keys = {q["key"] for q in components}
        result = [group if q["key"] == group["key"] else q for q in result
                  if q["key"] not in keys or q["key"] == group["key"]]
    return result


class QuestionAnswerError(ValueError):
    def __init__(self, en, es):
        self.en, self.es = en, es


class PhoneAnswerError(QuestionAnswerError):
    def __init__(self):
        super().__init__("Enter a valid U.S. phone number, for example (305) 555-0123.",
                         "Ingrese un teléfono válido de Estados Unidos, por ejemplo (305) 555-0123.")


def save_answers(case, questions):
    submitted = request.form.copy()
    workflow = workflow_values(case)
    workflow_changed = False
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
        if spec["kind"] == "number" and value and (not value.isascii() or not value.isdigit() or len(value) > 3 or not spec["minimum"] <= int(value) <= spec["maximum"]):
            raise QuestionAnswerError(f"Enter a whole number from {spec['minimum']} to {spec['maximum']}.",
                                      f"Ingrese un número entero entre {spec['minimum']} y {spec['maximum']}.")
        if len(value) > 30000:
            abort(400, description="An answer exceeds the 30,000-character limit.")
        if spec["choices"] and value and value not in [item["label"] for item in spec["choices"]]:
            abort(400, description="Select a listed answer.")
        if spec.get("workflow_key"):
            workflow[spec["workflow_key"]] = value
            workflow_changed = True
            continue
        answer = existing.get(spec["id"]) or CaseAnswer(case_id=case.id, question_id=spec["id"])
        answer.answer_text = value
        db.session.add(answer)
        if spec.get("paired_question_id") in existing:
            existing[spec["paired_question_id"]].answer_text = ""
    if workflow_changed:
        question = workflow_question(create=True)
        answer = existing.get(question.id) or CaseAnswer(case_id=case.id, question_id=question.id)
        answer.answer_text = json.dumps(workflow)
        db.session.add(answer)
    db.session.flush()
    db.session.expire(case, ["answers"])
    client_questions = client_steps(questions_and_answers(case, client=True), workflow_values(case))
    case.progress_percentage = round(100 * sum(bool(q["value"]) for q in client_questions) / max(1, len(client_questions)))


def client_questionnaire(case):
    if case.case_type == 'I-765-C9-20250821':
        from managed_i765 import client_questionnaire as i765_questionnaire
        return i765_questionnaire(case)
    if case.case_type != CODE:
        from managed_i485 import client_questionnaire as i485_questionnaire
        return i485_questionnaire(case)
    gate = managed_translation.consent_gate(case)
    if gate is not None:
        return gate
    flat = questions_and_answers(case, client=True)
    workflow = workflow_values(case)
    full_steps = client_steps(flat)
    questions = client_steps(flat, workflow)
    aliases = {c["key"]: q["key"] for q in full_steps + questions for c in q.get("components", [q])}
    resume_key = f"managed_resume_{case.id}"
    keys = [q["key"] for q in questions]
    first_missing = next((q["key"] for q in questions if not q["value"].strip()), "complete")
    selected = request.args.get("q") or session.get(resume_key) or first_missing
    selected = aliases.get(selected, selected)
    if not request.args.get("q") and request.args.get("section", type=int):
        selected = next((q["key"] for q in questions if q["page"] == request.args.get("section", type=int)), "")
    if selected != "complete" and selected not in keys:
        known = {q["key"] for q in full_steps} | {q["key"] for q in workflow_specs(flat, workflow)}
        if selected not in known and not (selected.startswith("flow_extra_") and selected[5:] in workflow):
            abort(404)
        if request.method == "POST":
            return redirect(url_for("questionnaire", case_id=case.id, q=first_missing))
        selected = first_missing
    index = keys.index(selected) if selected in keys else len(keys)
    current = questions[index] if index < len(questions) else None
    if request.method == "POST":
        # Accept already-open section forms from before the single-question release.
        legacy = not request.args.get("q") and request.args.get("section", type=int)
        posted_questions = [q for q in questions if q["page"] == legacy] if legacy else [current] if current else []
        try:
            save_answers(case, posted_questions)
        except QuestionAnswerError as error:
            for step in posted_questions:
                if step["kind"] == "phone":
                    step["phone_value"] = request.form.get(f"phone_{step['id']}", step["phone_value"])
                else:
                    step["value"] = request.form.get(f"question_{step['id']}", step["value"])
            return client_page(case, questions, current, index, first_missing,
                               phone_error=isinstance(error, PhoneAnswerError), answer_error=error), 400
        action = request.form.get("action")
        jump = request.form.get("jump_to") if action == "jump" else None
        jump = aliases.get(jump, jump)
        if action == "jump" and jump not in keys + ["complete"] and jump not in {q["key"] for q in full_steps}:
            abort(400)
        if action == "submit":
            case.status = "Ready for Review"
        db.session.commit()
        refreshed = client_steps(questions_and_answers(case, client=True), workflow_values(case))
        keys = [q["key"] for q in refreshed]
        index = keys.index(selected) if selected in keys else len(keys)
        next_key = keys[index+1] if index+1 < len(keys) else "complete"
        completed = current and next((q["value"].strip() for q in refreshed if q["key"] == selected), "")
        session[resume_key] = next_key if completed else selected
        if action in {"exit", "submit"}:
            flash("Your answers have been saved." if action == "exit" else "Your answers were sent for agency review.", "success")
            return redirect(url_for("client_dashboard"))
        target = jump if action == "jump" and jump in keys + ["complete"] else keys[max(0, index-1)] if action == "back" else next_key
        session[resume_key] = target
        return redirect(url_for("questionnaire", case_id=case.id, q=target))
    return client_page(case, questions, current, index, first_missing)


def client_page(case, questions, current, index, first_missing, phone_error=False, answer_error=None):
    answered = sum(bool(q["value"].strip()) for q in questions)
    percent = round(answered * 100 / max(1, len(questions)), 1)
    return render_template("managed_questionnaire.html", case=case, current_question=current,
                           all_questions=questions, current_index=index+1, first_missing=first_missing,
                           translation_enabled=managed_translation.enabled(case),
                           answered=answered, percent=percent, states=US_STATES, phone_error=phone_error,
                           answer_error=answer_error, edition=catalogue()["edition"])


def review(case, generate=False):
    if case.case_type == 'I-765-C9-20250821':
        from managed_i765 import review as i765_review
        return i765_review(case, generate=generate)
    if case.case_type != CODE:
        from managed_i485 import review as i485_review
        return i485_review(case, generate=generate)
    flat = questions_and_answers(case)
    questions = [q for q in apply_branches(flat, flat, workflow_values(case)) if q["key"] not in {"i589_320", "i589_322"}]
    if request.method == "POST":
        try:
            import managed_pdf_editor
            pdf_edit = managed_pdf_editor.save(case)
            if not pdf_edit and managed_translation.enabled(case):
                managed_translation.save_english(case, questions)
            if not pdf_edit:
                save_answers(case, [q for q in questions if not (managed_translation.enabled(case) and managed_translation.eligible(q))])
        except QuestionAnswerError as error:
            db.session.rollback()
            for spec in questions:
                spec["value"] = request.form.get(f"question_{spec['id']}", spec["value"])
            return review_page(case, questions, answer_error=error), 400
        if generate:
            managed_pdf_editor.ensure_current(case)
            if managed_translation.enabled(case) and managed_translation.missing(case, managed_translation.active_questions(case)):
                db.session.commit()
                flash("English translations are still missing. Complete and review them before generating the PDF.", "warning")
                return redirect(url_for("case_review", case_id=case.id))
            date_question = CaseQuestion.query.filter_by(case_type=CODE, field_key="i589_322").one()
            answer = next((a for a in case.answers if a.question_id == date_question.id), None)
            if answer is None:
                answer = CaseAnswer(case_id=case.id, question_id=date_question.id)
                db.session.add(answer)
            answer.answer_text = datetime.now(ZoneInfo("America/New_York")).strftime("%m/%d/%Y")
            db.session.flush()
            db.session.expire(case, ["answers"])
            data = render_pdf(case)
            folder = Path(current_app.config["UPLOAD_FOLDER"]) / "cases" / str(case.id) / "generated"
            folder.mkdir(parents=True, exist_ok=True)
            path = folder / f"i589-20260728-{uuid.uuid4().hex}.pdf"
            path.write_bytes(data)
            relative = path.relative_to(current_app.config["UPLOAD_FOLDER"]).as_posix()
            db.session.add(GeneratedForm(case_id=case.id, filename=relative))
            db.session.add(CaseDocument(case_id=case.id, uploaded_by_role=current_user.role, original_filename=final_pdf_filename(case),
                                       stored_filename=relative, document_type="Generated Form"))
            case.status = "Generated"
            db.session.commit()
            return send_file(BytesIO(data), mimetype="application/pdf", as_attachment=True, download_name=final_pdf_filename(case))
        db.session.commit()
        if pdf_edit and request.accept_mimetypes.best == 'application/json':
            from flask import jsonify
            return jsonify(saved=True)
        flash("Review edits saved.", "success")
        return redirect(url_for("case_review", case_id=case.id))
    return review_page(case, questions)


def review_page(case, questions, answer_error=None):
    from managed_pdf_editor import context
    return render_template("managed_review.html", case=case, questions=managed_translation.decorate(case, questions),
                           translation_enabled=managed_translation.enabled(case),
                           edition=catalogue()["edition"], answer_error=answer_error, **context(case))


def pdf_questions(case):
    questions = questions_and_answers(case)
    data = workflow_values(case)
    branches = Branches(questions, data)
    values = {q["key"]: q["value"] for q in questions}
    addresses = [tuple(" ".join(values.get(f"i589_{n:03}", "").split()).casefold()
                       for n in range(start, start + 4)) for start in (184, 190)]
    duplicate_address = all(addresses[0][i] for i in (0, 1, 3)) and addresses[0] == addresses[1]
    full_name = values.get("i589_313") or " ".join(values.get(f"i589_{n:03}", "") for n in (6, 7, 5)).strip() or case.client.full_name
    for spec in questions:
        number = int(spec["key"].split("_")[1])
        if not branches.active(spec):
            spec["value"] = ""
        if 190 <= number <= 195 and duplicate_address:
            spec["value"] = ""
        if number == 58:
            spec["value"] = ("No" if branches.married() else "Yes") if branches.answer(25) else ""
        if number == 87 and branches.answer(86).startswith("I do not have any children"):
            spec["value"] = "0"
        if 334 <= number <= 336 or 381 <= number <= 383:
            enabled = branches.children() and branches.count("children") > 4 if number < 381 else any(
                q["value"] and branches.active(q) for q in questions if q["key"] in {"i589_384", "i589_385", "i589_386"})
            if enabled:
                offset = number - (334 if number < 381 else 381)
                spec["value"] = [values.get("i589_002", ""), values.get("i589_322", ""), full_name][offset]
    return managed_translation.pdf_values(case, questions)


def render_pdf(case, review_edits=True):
    if case.case_type == 'I-765-C9-20250821':
        from managed_i765 import render_pdf as i765_pdf
        return i765_pdf(case, review_edits=review_edits)
    if case.case_type != CODE:
        from managed_i485 import render_pdf as i485_pdf
        return i485_pdf(case, review_edits=review_edits)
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
    for spec in pdf_questions(case):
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
    flat = questions_and_answers(case)
    data = workflow_values(case)
    branches = Branches(flat, data)
    continuation.extend((spec, spec["value"]) for spec in workflow_specs(flat, data)
                        if spec.get("repeat_name") and branches.active(spec) and spec["value"].strip())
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
    from managed_pdf_editor import wrap_multiline_appearances
    wrap_multiline_appearances(writer)
    output = BytesIO()
    writer.write(output)
    from managed_pdf_editor import apply
    return apply(case, output.getvalue()) if review_edits else output.getvalue()
