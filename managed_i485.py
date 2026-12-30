"""CAA-only questionnaire, scoped case answers, review and pinned PDF generation."""
from datetime import datetime
from functools import lru_cache
from io import BytesIO
import json
from pathlib import Path
import re
import unicodedata
import uuid
from xml.sax.saxutils import escape

from flask import abort, current_app, flash, redirect, render_template, request, send_file, session, url_for
from flask_login import current_user
from pypdf import PdfReader, PdfWriter
from pypdf.generic import ArrayObject, DecodedStreamObject, DictionaryObject, FloatObject, NameObject
from reportlab.pdfgen.canvas import Canvas
from reportlab.lib.utils import simpleSplit

from forms import US_STATES, normalize_us_phone
from models import CaseAnswer, CaseDocument, CaseQuestion, FormTemplate, GeneratedForm, db
from managed_i485_content import ASSETS, CODE, LABEL, button_choices, catalogue, pdf_field, schema
import managed_translation
from pdf_downloads import final_pdf_filename


def matches(condition, values):
    for key, expected in condition.items():
        actual = values.get(key, '')
        if isinstance(expected, dict):
            if not actual.isdigit() or int(actual) < expected['at_least']:
                return False
        elif actual not in (expected if isinstance(expected, list) else [expected]):
            return False
    return True


def active(spec, values):
    group = next(g for g in schema()['groups'] if g['key'] == spec['group'])
    return matches(group['when'], values) and matches(spec['when'], values)


@lru_cache(maxsize=1)
def staff_specs():
    used = {f for q in schema()['questions'] for f in q['fields']}
    used.update(c['field'] for q in schema()['questions'] for c in q['choices'] if 'field' in c)
    used.update(q['checkbox_field'] for q in schema()['questions'] if 'checkbox_field' in q)
    fields = catalogue()['fields']
    result, consumed = [], set()
    for index, field in enumerate(fields):
        if field['name'] in used or field['name'] in consumed or 'AlienNumber' in field['leaf'] or 'BarCode' in field['leaf']:
            continue
        if field['page'] < 14 and not (field['page'] == 8 and field['leaf'].startswith('Pt3Line1_CB')) and not (field['page']==7 and field['leaf'].startswith(('Pt2Line4_CB','Pt2Line5_CB'))):
            continue
        if field['page'] == 24 or 'Signature' in field['leaf'] or 'signature' in field['leaf']:
            continue
        prompt = field['tooltip'] or field['leaf']
        if field['kind'] == '/Btn':
            stem = field['leaf'].rsplit('[',1)[0]
            related = [f for f in fields if f['page']==field['page'] and f['leaf'].startswith(stem+'[')]
            states = {s for f in related for s in f['states'] if s != '/Off'}
            if states == {'/Y','/N'}:
                no_field = next(f for f in related if '/N' in f['states'])
                prompt = re.sub(r'\s*Select No\.?\s*$', '', no_field['tooltip'])
                choices = button_choices(field['page'],stem)
                default = 'No' if field['page'] >= 14 or field['page']==7 else ''
            else:
                choices = [dict(value=f['leaf'],en=f['tooltip'].rsplit('Select ',1)[-1] or f['leaf'],
                    es=f['tooltip'].rsplit('Select ',1)[-1] or f['leaf'],field=f['name'],state=next(s for s in f['states'] if s != '/Off')) for f in related]
                default = ''
                if field['page']==8 and stem=='Pt3Line1_CB':
                    default=next(f['leaf'] for f in related if '/4' in f['states'])
            consumed.update(f['name'] for f in related)
            result.append(dict(key=f'staff_{index}',en=prompt,es=prompt,page=field['page'],kind='select',choices=choices,
                               fields=[],default=default,staff=True))
            if states == {'/Y','/N'}:
                result.append(dict(key=f'staff_detail_{index}',en='If Yes, explain the events, dates, locations and outcome for the preceding question.',
                    es='',page=field['page'],kind='textarea',choices=[],fields=[],default='',staff=True,detail_for=f'staff_{index}',
                    supplement=(field['page'],9,re.search(r'(?:Grounds\.\s*|Public Charge\.\s*)(\d+)\.',prompt).group(1) if re.search(r'(?:Grounds\.\s*|Public Charge\.\s*)(\d+)\.',prompt) else '?')))
        else:
            result.append(dict(key=f'staff_{index}',en=prompt,es=prompt,page=field['page'],kind='text',choices=[],
                               fields=[field['name']],default='',staff=True,maxlen=field['maxlen']))
    return result


def install(retire_others=False):
    template = FormTemplate.query.filter_by(code=CODE).first()
    if template is None:
        template = FormTemplate(code=CODE,name=LABEL,description='CAA-only managed I-485, edition 09/18/26',pdf_generation_strategy='managed_acroform')
        db.session.add(template)
    template.is_active = True
    # Retain former intake counts without deleting their existing answers.
    for key,prompt in [('address_count','Legacy other-address count'),('prior_marriage_count','Legacy prior-marriage count')]:
        if CaseQuestion.query.filter_by(case_type=CODE,field_key=key).first() is None:
            db.session.add(CaseQuestion(case_type=CODE,field_key=key,prompt=prompt,
                input_type='number',client_visible=False,required=False))
    CaseQuestion.query.filter_by(case_type=CODE,field_key='prior_marriage_count').update({'client_visible':False})
    for state in ('WH','BL','AS','AI','HW'):
        key='race_'+state
        row=CaseQuestion.query.filter_by(case_type=CODE,field_key=key).first()
        if row is None:
            row=CaseQuestion(case_type=CODE,field_key=key,prompt='Legacy race selection',required=False)
            db.session.add(row)
        row.client_visible=False
    for index, spec in enumerate(schema()['questions'] + staff_specs()):
        row = CaseQuestion.query.filter_by(case_type=CODE,field_key=spec['key']).first()
        if row is None:
            row = CaseQuestion(case_type=CODE,field_key=spec['key'])
            db.session.add(row)
        row.prompt = spec['en'][:255]
        row.prompt_en = spec['en']
        row.prompt_es = spec['es']
        row.input_type = spec['kind']
        row.sort_order = index
        row.required = False
        row.client_visible = not (spec.get('staff') or spec.get('hidden'))
    if retire_others:
        FormTemplate.query.filter(FormTemplate.code.notin_([CODE,'I-589-20260728','I-765-C9-20250821'])).update({'is_active':False},synchronize_session=False)
        existing = FormTemplate.query.filter_by(code='I-589-20260728').first()
        if existing:
            existing.is_active = True
    db.session.commit()
    return template


def answers(case):
    records = {q.id:q.field_key for q in CaseQuestion.query.filter_by(case_type=CODE)}
    values = {records[a.question_id]:a.answer_text or '' for a in case.answers if a.question_id in records}
    for spec in schema()['questions']:
        if spec.get('hidden'):
            values[spec['key']]=spec.get('default','')
    if 'address_total_count' in values:
        total=values['address_total_count']
        values['address_count']=str(max(0,int(total)-1)) if total.isdigit() else ''
    elif values.get('address_count','').isdigit():
        values['address_total_count']=str(int(values['address_count'])+1)
    if 'married_more_than_once' not in values and values.get('prior_marriage_count','').isdigit():
        values['married_more_than_once']='Yes' if int(values['prior_marriage_count'])>0 else 'No'
    if 'race' not in values:
        selected=[c for c in next(q for q in schema()['questions'] if q['key']=='race')['choices']
                  if values.get('race_'+c['state'][1:])=='Yes']
        if len(selected)==1:
            values['race']=selected[0]['value']
    return values


def questions(case, staff=False):
    values = answers(case)
    records = {q.field_key:q.id for q in CaseQuestion.query.filter_by(case_type=CODE)}
    specs = schema()['questions'] + (staff_specs() if staff else [])
    result = []
    for spec in specs:
        if spec.get('hidden') or spec.get('staff') and not staff:
            continue
        if spec.get('group') and not active(spec, values):
            continue
        if spec['key'] not in records:
            abort(503,description='This I-485 edition has not been installed.')
        value = values.get(spec['key'],spec.get('default',''))
        if not value and spec.get('staff') and spec['page']<14:
            value=spec.get('default','')
        if spec.get('detail_for') and values.get(spec['detail_for'])!='Yes':
            continue
        # A positive crime disclosure cannot be reduced to default negatives.
        if spec.get('staff') and values.get('crime')=='Yes' and spec['page'] in (15,16) and spec['key'] not in values:
            value = ''
        result.append(dict(spec,id=records[spec['key']],value=value,prompt_en=spec['en'],prompt_es=spec['es'],form_code=CODE,
                           section_en='Agency review' if spec.get('staff') else next(g['en'] for g in schema()['groups'] if g['key']==spec['group']),
                           section_es='Revisión de la oficina' if spec.get('staff') else next(g['es'] for g in schema()['groups'] if g['key']==spec['group'])))
    return result


def client_required(spec, values):
    if spec.get('optional'):
        return False
    if spec.get('format') == 'address_zip':
        prefix = spec['key'].removesuffix('_zip')
        if prefix in ('foreign', 'foreign_work'):
            return False
        country = unicodedata.normalize('NFKD', values.get(prefix+'_country', '').lower())
        country = re.sub(r'[^a-z]', '', country)
        if country and country not in ('us', 'usa', 'unitedstates', 'unitedstatesofamerica', 'unitedstatesusa', 'estadosunidos', 'estadosunidosdeamerica', 'estadosunidosusa', 'eeuu', 'eua'):
            return False
    return True


def missing_fields(groups, values):
    return [dict(q,section_key=g['key'],section_en=g['en'],section_es=g['es'])
            for g in groups for q in g['questions']
            if matches(q['when'],values) and client_required(q,values) and not q['value'].strip()]


def client_groups(case):
    values = answers(case)
    records = {q.field_key:q.id for q in CaseQuestion.query.filter_by(case_type=CODE)}
    result = []
    for group in schema()['groups']:
        if not matches(group['when'],values):
            continue
        specs = [q for q in schema()['questions'] if q['group']==group['key'] and not (q.get('hidden') or q.get('staff'))]
        if not any(matches(q['when'],values) for q in specs):
            continue
        fields = [dict(q,id=records[q['key']],value=values.get(q['key'], 'USA' if q['key'] in ('current_country','mail_country') else '')) for q in specs]
        required = [q for q in fields if matches(q['when'],values) and client_required(q,values)]
        result.append(dict(group,questions=fields,complete=all(q['value'].strip() for q in required)))
    return result


class AnswerError(ValueError):
    pass


def validated(spec,value):
    if len(value)>12000:
        raise AnswerError('Answer is too long. / La respuesta es demasiado larga.')
    if not value:
        return ''
    if spec['choices'] and value not in [c['value'] for c in spec['choices']]:
        raise AnswerError('Select a listed answer. / Seleccione una respuesta de la lista.')
    if spec['kind']=='number' and (len(value)>3 or not value.isascii() or not value.isdigit() or not spec['minimum']<=int(value)<=spec['maximum']):
        raise AnswerError(f"Enter a number from {spec['minimum']} to {spec['maximum']}. / Ingrese un número entre {spec['minimum']} y {spec['maximum']}.")
    fmt = spec.get('format')
    if fmt in ('alien','ssn'):
        if not value.isascii() or not value.isdigit() or (fmt=='ssn' and len(value)!=9) or (fmt=='alien' and not 7<=len(value)<=9):
            raise AnswerError('Enter digits only: 7–9 for an A-number, 9 for Social Security. / Ingrese solo dígitos: 7–9 para número de extranjero, 9 para Seguro Social.')
        if fmt=='alien':
            value=value.zfill(9)
    if fmt=='phone':
        number=normalize_us_phone(value)
        if not number:
            raise AnswerError('Enter a valid U.S. phone number. / Ingrese un teléfono válido de Estados Unidos.')
        value=number[2:]
    if fmt=='date':
        try:
            datetime.strptime(value,'%m/%d/%Y')
        except ValueError:
            raise AnswerError('Use a valid MM/DD/YYYY date. / Use una fecha válida MM/DD/AAAA.')
    if fmt=='email' and not re.fullmatch(r'[^\s@]+@[^\s@]+\.[^\s@]+',value):
        raise AnswerError('Enter a valid email. / Ingrese un correo válido.')
    if spec['key'] in ('current_zip','mail_zip') and not re.fullmatch(r'\d{5}(?:-\d{4})?',value):
        raise AnswerError('Enter a U.S. ZIP code. / Ingrese un código postal de Estados Unidos.')
    if fmt in ('state','address_state') and spec.get('fields') and any('State[' in f for f in spec['fields']):
        if value not in US_STATES:
            raise AnswerError('Select a U.S. state. / Seleccione un estado de Estados Unidos.')
    if spec.get('maxlen') and len(value)>spec['maxlen']:
        raise AnswerError(f"Maximum {spec['maxlen']} characters. / Máximo {spec['maxlen']} caracteres.")
    return value


def save(case,specs):
    saved={a.question_id:a for a in case.answers}
    for spec in specs:
        name=f"question_{spec['id']}"
        if name not in request.form:
            continue
        try:
            value=validated(spec,request.form[name].strip())
        except AnswerError as exc:
            raise AnswerError(f"{spec['en']} / {spec['es']}: {exc}") from exc
        answer=saved.get(spec['id']) or CaseAnswer(case_id=case.id,question_id=spec['id'])
        answer.answer_text=value
        db.session.add(answer)
        saved[spec['id']]=answer
    db.session.flush()
    db.session.expire(case,['answers'])
    groups=client_groups(case)
    case.progress_percentage=round(100*sum(g['complete'] for g in groups)/max(1,len(groups)))


def client_questionnaire(case):
    gate=managed_translation.consent_gate(case)
    if gate is not None:
        return gate
    groups=client_groups(case)
    keys=[g['key'] for g in groups]
    first=next((g['key'] for g in groups if not g['complete']),'complete')
    resume=f'managed_i485_resume_{case.id}'
    selected=request.args.get('q') or session.get(resume) or first
    if selected not in keys+['complete']:
        selected=first
    current=next((g for g in groups if g['key']==selected),None)
    error=None
    missing=[]
    if request.method=='POST':
        try:
            save(case,current['questions'] if current else [])
            action=request.form.get('action','next')
            refreshed=client_groups(case)
            updated=next((g for g in refreshed if g['key']==selected),None)
            if action=='next' and updated and not updated['complete']:
                missing=missing_fields([updated],answers(case))
                raise AnswerError('missing_fields')
            if action=='submit':
                if any(not g['complete'] for g in refreshed):
                    missing=missing_fields(refreshed,answers(case))
                    raise AnswerError('missing_fields')
                case.status='Ready for Review'
            db.session.commit()
            keys=[g['key'] for g in refreshed]
            index=keys.index(selected) if selected in keys else len(keys)
            target=keys[max(0,index-1)] if action=='back' else keys[index+1] if index+1<len(keys) else 'complete'
            if action=='jump':
                target=request.form.get('jump_to','')
                if target not in keys+['complete']:
                    abort(400)
            session[resume]=target
            if action in ('exit','submit'):
                return redirect(url_for('client_dashboard'))
            return redirect(url_for('questionnaire',case_id=case.id,q=target))
        except AnswerError as exc:
            db.session.rollback()
            error=str(exc)
            if current:
                for q in current['questions']:
                    q['value']=request.form.get(f"question_{q['id']}",q['value'])
    percent=round(100*sum(g['complete'] for g in groups)/max(1,len(groups)))
    return render_template('managed_i485_questionnaire.html',case=case,groups=groups,current=current,
        label=LABEL,percent=percent,first_missing=first,error=error,missing=missing,translation_enabled=managed_translation.enabled(case),
        missing_ids={q['id'] for q in missing},states=US_STATES,values=answers(case)), 400 if error else 200


def review(case,generate=False):
    specs=questions(case,staff=True)
    error=None
    if request.method=='POST':
        try:
            import managed_pdf_editor
            pdf_edit=managed_pdf_editor.save(case)
            if not pdf_edit and managed_translation.enabled(case):
                managed_translation.save_english(case,specs)
            if not pdf_edit:
                save(case,[q for q in specs if not (managed_translation.enabled(case) and managed_translation.eligible(q))])
            if generate:
                managed_pdf_editor.ensure_current(case)
                if request.form.get('review_confirmed')!='yes':
                    raise AnswerError('Confirm review of the CAA category, proposed No answers and all positive disclosures before downloading.')
                values=answers(case)
                for key in (() if pdf_edit else ('visa_denied','court','relief','detained','crime')):
                    if values.get(key)=='Yes' and not values.get(key+'_details','').strip():
                        raise AnswerError('Each positive screening answer needs an explanation for Part 14.')
                for spec in ([] if pdf_edit else questions(case,staff=True)):
                    if spec.get('detail_for') and not spec['value'].strip():
                        raise AnswerError('Save and explain each additional positive eligibility answer before downloading.')
                if not values.get('caa_basis'):
                    raise AnswerError('Select the CAA filing basis before generating.')
                if managed_translation.enabled(case) and managed_translation.missing(case,questions(case)):
                    db.session.commit()
                    raise AnswerError('English drafts are missing. Wait for translation or enter the English drafts manually, then review before downloading.')
                data=render_pdf(case)
                if pdf_edit:
                    managed_pdf_editor.validate_i485_disclosures(data)
                folder=Path(current_app.config['UPLOAD_FOLDER'])/'cases'/str(case.id)/'generated'
                folder.mkdir(parents=True,exist_ok=True)
                path=folder/f'i485-caa-20260918-{uuid.uuid4().hex}.pdf'
                path.write_bytes(data)
                relative=path.relative_to(current_app.config['UPLOAD_FOLDER']).as_posix()
                db.session.add(GeneratedForm(case_id=case.id,filename=relative))
                db.session.add(CaseDocument(case_id=case.id,uploaded_by_role=current_user.role,original_filename=final_pdf_filename(case),
                    stored_filename=relative,document_type='Generated Form'))
                case.status='Generated'
                db.session.commit()
                return send_file(BytesIO(data),mimetype='application/pdf',as_attachment=True,download_name=final_pdf_filename(case))
            db.session.commit()
            if pdf_edit and request.accept_mimetypes.best == 'application/json':
                from flask import jsonify
                return jsonify(saved=True)
            return redirect(url_for('case_review',case_id=case.id))
        except AnswerError as exc:
            db.session.rollback()
            error=str(exc)
    specs=questions(case,staff=True)
    from managed_pdf_editor import context
    return render_template('managed_review.html',case=case,questions=managed_translation.decorate(case,[dict(q,choices=[dict(c,label=c['value'],label_en=c['en'],label_es=c['es']) for c in q['choices']]) for q in specs]),
        form_name='I-485 CAA',edition='09/18/26',translation_enabled=managed_translation.enabled(case),answer_error=None,i485_error=error,
        caa_review=True,**context(case)),400 if error else 200


def appearance(writer,obj,lines,boxed=False):
    x0,y0,x1,y1=map(float,obj['/Rect'])
    width,height=x1-x0,y1-y0
    buffer=BytesIO()
    canvas=Canvas(buffer,pagesize=(width,height))
    canvas.setFont('Courier-Bold',10 if boxed else 9)
    if boxed:
        cells=int(obj.get('/MaxLen',1))
        for index,char in enumerate(lines):
            canvas.drawCentredString((index+.5)*width/cells,(height-10)/2+2,char)
    else:
        for index,line in enumerate(lines):
            canvas.drawString(3,height-10-index*11,line)
    canvas.save()
    page=PdfReader(BytesIO(buffer.getvalue())).pages[0]
    stream=DecodedStreamObject()
    stream.set_data(page.get_contents().get_data())
    stream.update({NameObject('/Type'):NameObject('/XObject'),NameObject('/Subtype'):NameObject('/Form'),
        NameObject('/BBox'):ArrayObject([FloatObject(0),FloatObject(0),FloatObject(width),FloatObject(height)]),
        NameObject('/Resources'):page['/Resources'].clone(writer)})
    obj[NameObject('/AP')]=DictionaryObject({NameObject('/N'):writer._add_object(stream)})


def pdf_values(case):
    saved=answers(case)
    specs=managed_translation.pdf_values(case,questions(case,staff=True))
    values,notes={},[]
    for spec in specs:
        value=spec['value']
        for field in spec['fields']:
            values[field]=value
        for choice in spec['choices']:
            if 'field' in choice:
                values[choice['field']]=choice['state'] if value==choice['value'] else '/Off'
        if spec.get('checkbox_field'):
            values[spec['checkbox_field']]=spec['checkbox_state'] if value=='Yes' else '/Off'
        if spec.get('supplement') and value:
            notes.append((spec['supplement'],value))
    def put(page,leaf,value):
        values[pdf_field(page,leaf)['name']]=value
    alien=saved.get('alien','')
    for field in catalogue()['fields']:
        if re.fullmatch(r'Pt1Line4_AlienNumber\[\d+\]',field['leaf']):
            values[field['name']]=alien
    for choice in button_choices(2,'Pt1Line4_YN'):
        values[choice['field']]=choice['state'] if choice['value']==('Yes' if alien else 'No') else '/Off'
    put(7,'Pt2Line3f_CB[0]','/3f0')
    if 'race' not in saved:
        for choice in next(q for q in schema()['questions'] if q['key']=='race')['choices']:
            values[choice['field']]=choice['state'] if saved.get('race_'+choice['state'][1:])=='Yes' else '/Off'
    if saved.get('entry_type')=='Other / unsure' and saved.get('entry_details'):
        put(2,'Pt1Line11_Other[0]','See Part 14. Additional Information.')
    for choice in button_choices(5,'Pt2Line2_CB',{'/1fA':('Principal','Principal'),'/1fB':('Derivative','Derivado')}):
        selected='Principal' if saved.get('caa_basis')=='Cuban native or citizen' else 'Derivative' if saved.get('caa_basis') else ''
        values[choice['field']]=choice['state'] if choice['value']==selected else '/Off'
    for key,leaf in [('name_last','Pt1Line1_FamilyName[1]'),('name_first','Pt1Line1_GivenName[1]'),('name_middle','Pt1Line1_MiddleName[1]')]:
        put(24,leaf,saved.get(key,''))
    weight=saved.get('weight','').rjust(3)
    for index in range(3):
        put(13,f'Pt7Line4_Weight{index+1}[0]',weight[index].strip() if len(weight)==3 else '')
    if saved.get('address_count','').isdigit():
        for choice in button_choices(4,'Pt1Line18_last5yrs_YN'):
            values[choice['field']]=choice['state'] if choice['value']==('Yes' if saved['address_count']=='0' else 'No') else '/Off'
    # U.S. state/ZIP and foreign province/postal boxes are distinct in this edition.
    for prefix,page,state,zip_code,province,postal in [('address1',4,'Pt1Line18_PriorState[0]','Pt1Line18_PriorZipCode[0]','Pt1Line18_PriorProvince[0]','Pt1Line18_PriorPostalCode[0]'),
        ('foreign',4,'Pt1Line18_RecentState[0]','Pt1Line18_RecentZipCode[0]','Pt1Line18_RecentProvince[0]','Pt1Line18_RecentPostalCode[0]'),
        ('work1',9,'P4Line7_State[0]','P4Line7_ZipCode[0]','P4Line7_Province[0]','P4Line7_PostalCode[0]'),
        ('foreign_work',9,'P4Line8_State[0]','P4Line8_ZipCode[0]','P4Line8_Province[0]','P4Line8_PostalCode[0]'),
        ('spouse',10,'P6Line8_State[0]','P6Line8_ZipCode[0]','P6Line8_Province[0]','P6Line8_PostalCode[0]')]:
        if saved.get(prefix+'_country','').casefold() in ('usa','us','united states','united states of america','estados unidos'):
            put(page,state,saved.get(prefix+'_state','')); put(page,zip_code,saved.get(prefix+'_zip',''))
            put(page,province,''); put(page,postal,'')
    put(8,'Pt4Line7_EmployerName[0]',saved.get('work1_employer',''))
    for group,prefix,count_key,start,ref in [('addresses','address','address_count',2,(4,1,18)),('employment','work','work_count',2,(9,4,7)),('children','child','children_count',3,(12,7,2)),('organizations','org','organization_count',3,(13,9,1))]:
        count=int(saved.get(count_key,'0') or 0)
        for row in range(start,min(count,15)+1):
            fields=[q for q in specs if q.get('group')==group and q['key'].startswith(prefix+str(row)+'_') and q['value']]
            if fields and not (group=='organizations' and saved.get('organizations')!='Yes'):
                notes.append((ref,f'{group.title()} {row}\n'+'\n'.join(continuation_label(q)+': '+q['value'] for q in fields)))
    return values,notes


def continuation_label(question):
    key=question['key']
    suffix=key.split('_',1)[-1]
    labels={'employer':'Company Name','occupation':'Occupation','support':'Financial Support',
            'street':'Street Address','unit':'Apartment / Suite / Floor','unit_type':'Unit Type',
            'city':'City / Town','state':'State / Province','zip':'Postal Code','country':'Country',
            'from':'From','to':'To','last':'Last Name(s)','first':'First Name','middle':'Middle Name',
            'alien':'A-Number','dob':'Date of Birth','relationship':'Relationship','apply':'Applying for I-485',
            'name':'Organization Name','purpose':'Purpose and Activities','role':'Participation / Role'}
    if key.startswith('child') and suffix=='country':
        return 'Country of Birth'
    return labels[suffix]


def render_pdf(case, review_edits=True):
    from reportlab.platypus import SimpleDocTemplate,Paragraph,Spacer
    from reportlab.lib.styles import getSampleStyleSheet
    values,notes=pdf_values(case)
    writer=PdfWriter()
    writer.clone_document_from_reader(PdfReader(ASSETS/'i485-caa-20260918.pdf'))
    extras=[]
    for index,entry in enumerate(notes[:4]):
        ref,text=entry
        lines=simpleSplit(text.replace('\r','\n'),'Courier-Bold',9,509)
        if len(lines)>7:
            extras.append((ref,'\n'.join(lines[6:])))
            text='\n'.join(lines[:6]+['Continued on attached Part 14 continuation.'])
        leaf=f'P14_Line{index+2}_AdditionalInfo[0]'
        values[pdf_field(24,leaf)['name']]=text
        for component,number in zip(('a_PageNumber','b_PartNumber','c_ItemNumber'),ref):
            values[pdf_field(24,f'Pt9Line3{component}[{index}]')['name']]=str(number)
    extras.extend(notes[4:])
    writer.update_page_form_field_values(None,values,auto_regenerate=False)
    for page in writer.pages:
        for pointer in page.get('/Annots',[]):
            obj=pointer.get_object()
            if obj.get('/FT')!='/Tx' or not obj.get('/V') or 'BarCode' in obj.get('/T',''):
                continue
            x0,y0,x1,y1=map(float,obj['/Rect'])
            if int(obj.get('/Ff',0)) & (1<<24) or int(obj.get('/MaxLen',0))==1 and x1-x0<=24:
                appearance(writer,obj,str(obj['/V']),boxed=True)
            elif int(obj.get('/Ff',0)) & 4096:
                lines=simpleSplit(str(obj['/V']).replace('\r','\n'),'Courier-Bold',9,x1-x0-6)
                if len(lines)*11>y1-y0-4:
                    raise AnswerError('A long answer needs more PDF space; review the Part 14 continuation.')
                appearance(writer,obj,lines)
    if extras:
        output=BytesIO()
        styles=getSampleStyleSheet()
        story=[Paragraph('I-485 CAA - Part 14. Additional Information (continued)',styles['Title']),
               Paragraph(escape(case.client.full_name)+' | A-number: '+escape(answers(case).get('alien','')),styles['Normal']),Spacer(1,12)]
        for ref,text in extras:
            story.extend([Paragraph(f'PDF page {ref[0]}, Part {ref[1]}, Item {ref[2]}',styles['Heading3']),
                Paragraph(escape(text).replace('\n','<br/>'),styles['BodyText']),Spacer(1,10)])
        SimpleDocTemplate(output,pagesize=(612,792),leftMargin=42,rightMargin=42,topMargin=42,bottomMargin=42).build(story)
        for page in PdfReader(BytesIO(output.getvalue())).pages:
            writer.add_page(page)
    output=BytesIO()
    writer.write(output)
    from managed_pdf_editor import apply
    return apply(case, output.getvalue()) if review_edits else output.getvalue()
