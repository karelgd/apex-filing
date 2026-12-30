"""Private agency PDF corrections, independent of questionnaire responses."""
from datetime import datetime, timezone
from functools import lru_cache
from hashlib import sha256
from io import BytesIO
import json
import re
from xml.sax.saxutils import escape

import fitz
from flask import abort, request
from flask_login import current_user
from pypdf import PdfReader, PdfWriter
from sqlalchemy.exc import IntegrityError

from models import CaseAnswer, CaseQuestion, db

KEY = '_agency_pdf_review'


def record(case, create=False):
    question = CaseQuestion.query.filter_by(case_type=case.case_type, field_key=KEY).first()
    if question is None and create:
        question = CaseQuestion(case_type=case.case_type, field_key=KEY,
            prompt='Agency PDF corrections', input_type='text', required=False, client_visible=False)
        db.session.add(question)
        db.session.flush()
    if question is None:
        return None
    answer = CaseAnswer.query.filter_by(case_id=case.id, question_id=question.id).first()
    if answer is None and create:
        answer = CaseAnswer(case_id=case.id, question_id=question.id, answer_text='{}')
        db.session.add(answer)
    return answer


def state(case):
    row = record(case)
    try:
        result = json.loads(row.answer_text or '{}') if row else {}
        if not isinstance(result, dict):
            raise ValueError()
        return result
    except (ValueError, TypeError):
        abort(503, description='Saved PDF corrections could not be read.')


def source_revision(case):
    from managed_translation import revision
    ignored = {q.id for q in CaseQuestion.query.filter(
        CaseQuestion.case_type == case.case_type,
        CaseQuestion.field_key.in_([KEY, 'i589_322']))}
    data = [case.id, case.agency_id, case.case_type, case.client.full_name, case.client.a_number,
            sorted((a.question_id, a.answer_text or '') for a in case.answers if a.question_id not in ignored),
            revision(case)]
    return sha256(json.dumps(data, sort_keys=True, default=str).encode()).hexdigest()


def token(case):
    return sha256((source_revision(case) + json.dumps(state(case), sort_keys=True)).encode()).hexdigest()


def protected(name, kind):
    return 'barcode' in name.lower() or kind == fitz.PDF_WIDGET_TYPE_SIGNATURE


@lru_cache(maxsize=4)
def editable_pdf(data, form_code):
    """Give generated continuation paragraphs real, editable PDF text fields."""
    from managed_forms import MANAGED_ASSETS
    start = MANAGED_ASSETS[form_code][1]
    with fitz.open(stream=data, filetype='pdf') as document:
        if len(document) <= start:
            return data
        for number in range(start, len(document)):
            page = document[number]
            blocks = [b for b in page.get_text('blocks') if len(b) > 6 and b[6] == 0 and b[4].strip()]
            for block in blocks:
                page.add_redact_annot(fitz.Rect(block[:4]), fill=(1, 1, 1))
            page.apply_redactions(images=0, graphics=0)
            for index, block in enumerate(blocks):
                widget = fitz.Widget()
                widget.field_name = f'apex_continuation_{number + 1}_{index}'
                widget.field_type = fitz.PDF_WIDGET_TYPE_TEXT
                widget.field_flags = 1 << 12
                widget.field_value = block[4].strip()
                widget.rect = fitz.Rect(block[:4]) + (-1, -1, 1, 3)
                widget.text_font = 'Helv'
                widget.text_fontsize = 9
                widget.text_color = (0, 0, 0)
                page.add_widget(widget)
        return document.tobytes()


def fields(data):
    result, pages = [], []
    reader = PdfReader(BytesIO(data))
    for number, page in enumerate(reader.pages, 1):
        width, height = float(page.mediabox.width), float(page.mediabox.height)
        pages.append(dict(width=width, height=height))
        for pointer in page.get('/Annots', []):
            widget = pointer.get_object()
            if widget.get('/Subtype') != '/Widget':
                continue
            chain, parent = [widget], widget
            while parent.get('/Parent'):
                parent = parent['/Parent'].get_object()
                chain.append(parent)
            def inherited(key, default=None):
                return next((obj[key] for obj in chain if key in obj), default)
            name = '.'.join(str(obj['/T']) for obj in reversed(chain) if obj.get('/T'))
            kind = inherited('/FT')
            if not name or protected(name, kind) or kind == '/Sig':
                continue
            x0, y0, x1, y1 = map(float, widget['/Rect'])
            flags = int(inherited('/Ff', 0))
            button = kind == '/Btn'
            states = widget.get('/AP', {}).get('/N', {})
            if hasattr(states, 'get_object'):
                states = states.get_object()
            on = next((str(s).lstrip('/') for s in states if s != '/Off'), None) if button else None
            font = re.search(r'([-\d.]+)\s+Tf', str(inherited('/DA', '')))
            result.append(dict(name=name, page=number, rect=[x0,height-y1,x1,height-y0],
                width=width, height=height, label=str(inherited('/TU', name.split('.')[-1])),
                kind='checkbox' if button else 'text', on=on,
                value=str(inherited('/V', '') or '').lstrip('/') if button else str(inherited('/V', '') or ''), multiline=bool(flags & (1 << 12)),
                comb=bool(flags & (1 << 24)), maxlen=int(inherited('/MaxLen', 0)),
                options=[str(option) for option in inherited('/Opt', [])],
                font=float(font.group(1)) if font and float(font.group(1)) > 0 else 9))
    return result, pages


def apply(case, data):
    saved = state(case)
    if not saved.get('fields') or saved.get('source') != source_revision(case):
        return data
    data = editable_pdf(data, case.case_type)
    writer = PdfWriter()
    writer.clone_document_from_reader(PdfReader(BytesIO(data)))
    values = saved['fields']
    definitions = {f['name']: f for f in fields(data)[0]}
    updates = {name: (value, '/Helv', fitting_size(definitions[name], value))
               if name in definitions and definitions[name]['kind'] == 'text' and not definitions[name]['comb']
               else value for name, value in values.items()}
    writer.update_page_form_field_values(None, updates, auto_regenerate=False)
    # Rebuild comb appearances character by character, including cleared values.
    from managed_i485 import appearance
    for page in writer.pages:
        for pointer in page.get('/Annots', []):
            obj = pointer.get_object()
            parent, parts = obj, []
            while parent:
                if parent.get('/T'):
                    parts.append(str(parent['/T']))
                parent = parent['/Parent'].get_object() if parent.get('/Parent') else None
            name = '.'.join(reversed(parts))
            if name not in values or obj.get('/FT') != '/Tx':
                continue
            rect = obj.get('/Rect', [0, 0, 0, 0])
            if int(obj.get('/Ff', 0)) & (1 << 24) or (int(obj.get('/MaxLen', 0)) == 1 and float(rect[2])-float(rect[0]) <= 24):
                appearance(writer, obj, str(values[name]), boxed=True)
    wrap_multiline_appearances(writer)
    output = BytesIO()
    writer.write(output)
    return output.getvalue()


def fitting_size(spec, value):
    """Never silently clip an agency correction in a fixed PDF rectangle."""
    if not value or spec['kind'] != 'text' or spec['comb']:
        return spec['font']
    x0, y0, x1, y1 = spec['rect']
    width, height = max(1, x1-x0-6), max(1, y1-y0-4)
    for size in (min(9, spec['font']), 8, 7, 6):
        if spec['multiline']:
            _, needed = wrapped_paragraph(value, width, size)
            fits = needed <= height
        else:
            fits = '\n' not in value and fitz.get_text_length(value, fontsize=size) <= width
        if fits:
            return size
    abort(400, description=f"The answer on PDF page {spec['page']} is too long for its field ({spec['label']}). Shorten it or update the English draft to regenerate its continuation. Your unsaved edits are still available.")


def wrapped_paragraph(value, width, size):
    from reportlab.lib.styles import ParagraphStyle
    from reportlab.platypus import Paragraph
    style = ParagraphStyle('PDF answer', fontName='Helvetica', fontSize=size,
                           leading=size*1.15, splitLongWords=True)
    paragraph = Paragraph(escape(value.replace('\r\n', '\n').replace('\r', '\n')).replace('\n', '<br/>'), style)
    _, height = paragraph.wrap(width, 100000)
    return paragraph, height


def wrap_multiline_appearances(writer):
    """PDF /V stays unchanged; /AP contains explicitly wrapped, printable text."""
    from pypdf.generic import ArrayObject, DecodedStreamObject, DictionaryObject, FloatObject, NameObject
    from reportlab.pdfgen.canvas import Canvas
    for number, page in enumerate(writer.pages, 1):
        for pointer in page.get('/Annots', []):
            obj = pointer.get_object()
            parent = obj.get('/Parent')
            parent = parent.get_object() if parent else {}
            flags = int(obj.get('/Ff', parent.get('/Ff', 0)))
            if obj.get('/FT', parent.get('/FT')) != '/Tx' or not flags & (1 << 12):
                continue
            value = str(obj.get('/V', parent.get('/V', '')) or '')
            if not value or 'barcode' in str(obj.get('/T', '')).lower():
                continue
            x0, y0, x1, y1 = map(float, obj['/Rect'])
            width, height = x1-x0, y1-y0
            spec = dict(kind='text', comb=False, multiline=True, font=9,
                        rect=[x0,y0,x1,y1], page=number, label=str(obj.get('/TU', obj.get('/T', ''))))
            size = fitting_size(spec, value)
            paragraph, needed = wrapped_paragraph(value, width-6, size)
            buffer = BytesIO()
            canvas = Canvas(buffer, pagesize=(width, height))
            paragraph.drawOn(canvas, 3, height-2-needed)
            canvas.save()
            appearance_page = PdfReader(BytesIO(buffer.getvalue())).pages[0]
            stream = DecodedStreamObject()
            stream.set_data(appearance_page.get_contents().get_data())
            stream.update({NameObject('/Type'):NameObject('/XObject'), NameObject('/Subtype'):NameObject('/Form'),
                NameObject('/BBox'):ArrayObject([FloatObject(v) for v in (0,0,width,height)]),
                NameObject('/Resources'):appearance_page['/Resources'].clone(writer)})
            obj[NameObject('/AP')] = DictionaryObject({NameObject('/N'):writer._add_object(stream)})


def context(case):
    from pdf_downloads import final_pdf_filename
    from managed_preview import preview_pdf
    data = editable_pdf(preview_pdf(case), case.case_type)
    widgets, pages = fields(data)
    saved = state(case)
    return dict(editor_fields=widgets, editor_pages=pages, editor_token=token(case), editor_download_name=final_pdf_filename(case),
                editor_stale=bool(saved.get('fields') and saved.get('source') != source_revision(case)))


def save(case):
    if request.form.get('pdf_editor') != '1':
        return False
    if request.form.get('pdf_revision') != token(case):
        abort(409, description='The document changed in another session. Reload before saving PDF edits.')
    previous_row = record(case)
    previous_text = previous_row.answer_text if previous_row else None
    original_source = source_revision(case)
    try:
        changes = json.loads(request.form.get('pdf_changes', '{}'))
    except (ValueError, TypeError):
        abort(400, description='Invalid PDF changes.')
    if not isinstance(changes, dict) or len(changes) > 1500:
        abort(400)
    from managed_preview import preview_pdf
    import managed_translation
    changed_translation_fields = set()
    translation_changed = False
    if managed_translation.enabled(case):
        questions = managed_translation.active_questions(case)
        for question in managed_translation.decorate(case, [dict(q) for q in questions]):
            submitted = request.form.get(f"translation_{question['id']}")
            if question.get('original_value') is not None and submitted is not None and submitted.strip() != question['value']:
                translation_changed = True
                changed_translation_fields.update(question.get('fields', []))
        managed_translation.save_english(case, questions)
        db.session.flush()
    if case.case_type.startswith('I-485') and 'caa_basis' in request.form:
        from managed_i485 import schema
        spec = next(q for q in schema()['questions'] if q['key'] == 'caa_basis')
        value = request.form['caa_basis']
        if value and value not in {choice['value'] for choice in spec['choices']}:
            abort(400)
        question = CaseQuestion.query.filter_by(case_type=case.case_type, field_key='caa_basis').one()
        answer = CaseAnswer.query.filter_by(case_id=case.id, question_id=question.id).first()
        if answer is None:
            answer = CaseAnswer(case_id=case.id, question_id=question.id)
            db.session.add(answer)
        answer.answer_text = value
        db.session.flush()
        db.session.expire(case, ['answers'])
    available, _ = fields(editable_pdf(preview_pdf(case, review_edits=False), case.case_type))
    definitions = {f['name']: f for f in available}
    saved = state(case)
    values = dict(saved.get('fields', {})) if saved.get('source') == original_source else {}
    if request.form.get('pdf_reset') == '1':
        values = {}
    if translation_changed:
        if any(name.startswith('apex_continuation_') for name in (*values, *changes)):
            abort(400, description='English draft changes regenerate continuation pages. Reset PDF corrections first before changing these drafts, so existing continuation corrections are not silently misplaced.')
        for name in changed_translation_fields:
            values.pop(name, None)
    for name, value in changes.items():
        spec = definitions.get(name)
        if spec is None or not isinstance(value, str) or len(value) > 30000:
            abort(400, description='Invalid PDF field.')
        if spec['kind'] == 'checkbox' and value not in ('Off', '/Off', spec['on']):
            abort(400, description='Invalid checkbox value.')
        if spec['maxlen'] and len(value) > spec['maxlen']:
            abort(400, description=f"The value is too long for {spec['label']}.")
        fitting_size(spec, value)
        values[name] = ('/' + value.lstrip('/')) if spec['kind'] == 'checkbox' else value
    encoded = json.dumps(dict(source=source_revision(case), fields=values,
        actor_id=current_user.id, actor_role=current_user.role,
        updated_at=datetime.now(timezone.utc).isoformat()), ensure_ascii=True)
    if previous_row:
        changed = CaseAnswer.query.filter_by(id=previous_row.id, answer_text=previous_text).update(
            {CaseAnswer.answer_text: encoded}, synchronize_session=False)
        if changed != 1:
            abort(409, description='Another reviewer saved changes. Reload before saving.')
        db.session.expire(previous_row)
    else:
        try:
            row = record(case, create=True)
            row.answer_text = encoded
            db.session.flush()
        except IntegrityError:
            db.session.rollback()
            abort(409, description='Another reviewer saved changes. Reload before saving.')
    db.session.expire(case, ['answers'])
    return True


def ensure_current(case):
    saved = state(case)
    if saved.get('fields') and saved.get('source') != source_revision(case):
        abort(409, description='Questionnaire answers changed after PDF editing. Review and save the current document before downloading.')


def validate_i485_disclosures(data):
    from managed_i485 import AnswerError, schema, staff_specs, pdf_field
    values = {name: str(field.get('/V', '')) for name, field in (PdfReader(BytesIO(data)).get_fields() or {}).items()}
    references = set()
    for index in range(4):
        ref = tuple(values.get(pdf_field(24, f'Pt9Line3{part}[{index}]')['name'], '').strip()
                    for part in ('a_PageNumber', 'b_PartNumber', 'c_ItemNumber'))
        text = values.get(pdf_field(24, f'P14_Line{index+2}_AdditionalInfo[0]')['name'], '').strip()
        if text:
            references.add(ref)
    continuation = '\n'.join(value for name, value in values.items() if name.startswith('apex_continuation_'))
    specs = schema()['questions'] + staff_specs()
    for detail in specs:
        parent = detail.get('detail_for')
        if not parent and detail['key'] in {key+'_details' for key in ('visa_denied','court','relief','detained','crime')}:
            parent = detail['key'].removesuffix('_details')
        if not parent:
            continue
        question = next(q for q in specs if q['key'] == parent)
        yes = next((c for c in question['choices'] if c['value'] == 'Yes'), None)
        if not yes or values.get(yes['field']) != yes['state']:
            continue
        ref = tuple(map(str, detail['supplement']))
        heading = f'PDF page {ref[0]}, Part {ref[1]}, Item {ref[2]}'
        if ref not in references and heading not in continuation:
            raise AnswerError(f'A Yes answer on PDF page {ref[0]}, Part {ref[1]}, Item {ref[2]} needs an explanation and matching page/part/item references in Part 14 before downloading.')
