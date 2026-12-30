"""C9-only I-765 intake and review; client originals stay separate from PDF edits."""
from io import BytesIO
from pathlib import Path
import re
import uuid
from xml.sax.saxutils import escape

from flask import abort, current_app, jsonify, redirect, render_template, request, send_file, session, url_for
from flask_login import current_user
from pypdf import PdfReader, PdfWriter
from pypdf.generic import NameObject

from forms import US_STATES
from models import CaseAnswer, CaseDocument, CaseQuestion, FormTemplate, GeneratedForm, db
from managed_i485 import AnswerError, appearance, matches, validated
from managed_i765_content import ASSETS, CODE, LABEL, button, catalogue, field, office_defaults, schema, unit_field
from pdf_downloads import final_pdf_filename


def install():
    template=FormTemplate.query.filter_by(code=CODE).first()
    if template is None:
        template=FormTemplate(code=CODE,name=LABEL,description='C9 only: pending adjustment of status; edition 08/21/25',
            pdf_generation_strategy='managed_acroform')
        db.session.add(template)
    template.is_active=True
    for index,spec in enumerate(schema()['questions']):
        q=CaseQuestion.query.filter_by(case_type=CODE,field_key=spec['key']).first()
        if q is None:
            q=CaseQuestion(case_type=CODE,field_key=spec['key']);db.session.add(q)
        q.prompt=spec['en'][:255];q.prompt_en=spec['en'];q.prompt_es=spec['es']
        q.input_type=spec['kind'];q.sort_order=index;q.required=False;q.client_visible=True
    db.session.commit()
    return template


def answers(case):
    records={q.id:q.field_key for q in CaseQuestion.query.filter_by(case_type=CODE)}
    return {records[a.question_id]:a.answer_text or '' for a in case.answers if a.question_id in records}


def client_required(q,values):
    if re.fullmatch(r'alias[0-9]+_(first|last)',q['key']):
        prefix,suffix=q['key'].rsplit('_',1)
        return not bool(values.get(prefix+('_last' if suffix=='first' else '_first')))
    if q['key'].endswith('_unit_type'):
        return bool(values.get(q['key'].removesuffix('_type')))
    if q['key'].endswith('_unit'):
        return bool(values.get(q['key']+'_type'))
    return not q.get('optional')


def client_groups(case):
    values=answers(case)
    records={q.field_key:q.id for q in CaseQuestion.query.filter_by(case_type=CODE)}
    result=[]
    for g in schema()['groups']:
        if not matches(g['when'],values):continue
        specs=[q for q in schema()['questions'] if q['group']==g['key']]
        if any(q['key'] not in records for q in specs):
            abort(503,description='The I-765 C9 questionnaire has not been installed.')
        questions=[dict(q,id=records[q['key']],value=values.get(q['key'],'')) for q in specs]
        required=[q for q in questions if matches(q['when'],values) and client_required(q,values)]
        result.append(dict(g,questions=questions,complete=all(q['value'].strip() for q in required)))
    return result


def missing_fields(groups,values):
    return [dict(q,section_key=g['key'],section_en=g['en'],section_es=g['es']) for g in groups
        for q in g['questions'] if matches(q['when'],values) and client_required(q,values) and not q['value'].strip()]


def save(case,specs):
    saved={a.question_id:a for a in case.answers}
    for spec in specs:
        key=f"question_{spec['id']}"
        if key not in request.form:continue
        try:
            value=validated(spec,request.form[key].strip())
            fmt=spec.get('format')
            if value and fmt=='zip' and not re.fullmatch(r'[0-9]{5}',value):
                raise AnswerError('Enter a five-digit U.S. ZIP code. / Ingrese un código postal de EE. UU. de cinco dígitos.')
            if value and fmt=='account' and not re.fullmatch(r'[0-9]{12}',value):
                raise AnswerError('Enter 12 digits. / Ingrese 12 dígitos.')
            if value and fmt=='i94' and not re.fullmatch(r'[A-Za-z0-9]{11}',value):
                raise AnswerError('Enter the 11-character I-94 number. / Ingrese los 11 caracteres del número I-94.')
            if value and fmt=='sevis' and not re.fullmatch(r'[0-9]{10}',value):
                raise AnswerError('Enter 10 digits, without N-. / Ingrese 10 dígitos, sin N-.')
        except AnswerError as exc:
            raise AnswerError(f"{spec['en']} / {spec['es']}: {exc}") from exc
        row=saved.get(spec['id']) or CaseAnswer(case_id=case.id,question_id=spec['id'])
        row.answer_text=value;db.session.add(row);saved[spec['id']]=row
    db.session.flush();db.session.expire(case,['answers'])
    groups=client_groups(case)
    case.progress_percentage=round(100*sum(g['complete'] for g in groups)/max(1,len(groups)))


def client_questionnaire(case):
    groups=client_groups(case);keys=[g['key'] for g in groups]
    first=next((g['key'] for g in groups if not g['complete']),'complete')
    resume=f'managed_i765_resume_{case.id}'
    selected=request.args.get('q') or session.get(resume) or first
    if selected not in keys+['complete']:selected=first
    current=next((g for g in groups if g['key']==selected),None)
    error=None;missing=[]
    if request.method=='POST':
        try:
            save(case,current['questions'] if current else [])
            action=request.form.get('action','next')
            updated=client_groups(case)
            present=next((g for g in updated if g['key']==selected),None)
            if action=='next' and present and not present['complete']:
                missing=missing_fields([present],answers(case));raise AnswerError('missing_fields')
            if action=='submit':
                missing=missing_fields(updated,answers(case))
                if missing:raise AnswerError('missing_fields')
                case.status='Ready for Review'
            db.session.commit()
            keys=[g['key'] for g in updated]
            index=keys.index(selected) if selected in keys else len(keys)
            target=keys[max(0,index-1)] if action=='back' else keys[index+1] if index+1<len(keys) else 'complete'
            if action=='jump':
                target=request.form.get('jump_to','')
                if target not in keys+['complete']:abort(400)
            session[resume]=target
            if action in ('exit','submit'):return redirect(url_for('client_dashboard'))
            return redirect(url_for('questionnaire',case_id=case.id,q=target))
        except AnswerError as exc:
            db.session.rollback();error=str(exc)
            if current:
                for q in current['questions']:q['value']=request.form.get(f"question_{q['id']}",q['value'])
    return render_template('managed_i485_questionnaire.html',case=case,groups=groups,current=current,label=LABEL,
        percent=round(100*sum(g['complete'] for g in groups)/max(1,len(groups))),first_missing=first,
        error=error,missing=missing,missing_ids={q['id'] for q in missing},translation_enabled=False,states=US_STATES,values=answers(case)),400 if error else 200


def render_pdf(case,review_edits=True):
    from managed_pdf_editor import apply, wrap_multiline_appearances
    values={f['name']:'/Off' if f['kind']=='/Btn' else '' for f in catalogue()['fields'] if 'BarCode' not in f['leaf']}
    values.update(office_defaults(case.agency_id))
    saved=answers(case)
    active_groups={g['key'] for g in schema()['groups'] if matches(g['when'],saved)}
    for q in schema()['questions']:
        if q['group'] not in active_groups or not matches(q['when'],saved):continue
        value=saved.get(q['key'],'')
        for name in q['fields']:values[name]=value
        for choice in q['choices']:
            if 'field' in choice:values[choice['field']]=choice['state'] if value==choice['value'] else '/Off'
    for leaf,key in [('Line1a_FamilyName[0]','name_last'),('Line1b_GivenName[0]','name_first'),('Line1c_MiddleName[0]','name_middle'),('Line7_AlienNumber[0]','alien')]:
        values[field(7,leaf)['name']]=saved.get(key,'')
    notes=[]
    if saved.get('other_names')=='Yes':
        for row in range(4,min(10,int(saved.get('alias_count') or '0'))+1):
            name=' '.join(saved.get(f'alias{row}_{suffix}','') for suffix in ('first','middle','last')).strip()
            if name:notes.append((1,2,2,f'Other name: {name}'))
    for row in range(3,min(10,int(saved.get('citizenship_count') or '0'))+1):
        if saved.get(f'citizenship{row}'):notes.append((2,2,14,saved[f'citizenship{row}']))
    for slot,(page,part,item,text) in zip(range(3,8),notes):
        for suffix,value in [('a_PageNumber',page),('b_PartNumber',part),('c_ItemNumber',item)]:
            values[field(7,f'Pt6Line{slot}{suffix}[0]')['name']]=str(value)
        leaf='Pt6Line4d_AdditionalInfo[1]' if slot==3 else f'Pt6Line{slot}d_AdditionalInfo[0]'
        values[field(7,leaf)['name']]=text
    writer=PdfWriter();writer.clone_document_from_reader(PdfReader(ASSETS/'i765-c9-20250821.pdf'))
    writer._root_object['/AcroForm'].pop(NameObject('/XFA'),None)
    writer.update_page_form_field_values(None,values,auto_regenerate=False)
    for page in writer.pages:
        for pointer in page.get('/Annots',[]):
            obj=pointer.get_object()
            if obj.get('/FT')=='/Tx' and obj.get('/V') and int(obj.get('/Ff',0)) & (1<<24):
                appearance(writer,obj,str(obj['/V']),boxed=True)
    wrap_multiline_appearances(writer)
    if len(notes)>5:
        from reportlab.lib.styles import getSampleStyleSheet
        from reportlab.platypus import SimpleDocTemplate,Paragraph,Spacer
        styles=getSampleStyleSheet();buffer=BytesIO()
        story=[Paragraph('I-765 - Part 6. Additional Information (continued)',styles['Title']),
            Paragraph(escape(' '.join(saved.get('name_'+s,'') for s in ('first','middle','last')))+' | A-number: '+escape(saved.get('alien','')),styles['Normal'])]
        for page,part,item,text in notes[5:]:
            story.extend([Spacer(1,10),Paragraph(f'Page {page}, Part {part}, Item {item}',styles['Heading3']),Paragraph(escape(text),styles['Normal'])])
        SimpleDocTemplate(buffer,pagesize=(612,792)).build(story)
        writer.append(PdfReader(BytesIO(buffer.getvalue())))
    output=BytesIO();writer.write(output)
    return apply(case,output.getvalue()) if review_edits else output.getvalue()


def validate_review(data):
    values={k:str(v.get('/V','')) for k,v in (PdfReader(BytesIO(data)).get_fields() or {}).items()}
    get=lambda page,leaf: values.get(field(page,leaf)['name'],'').strip()
    checked=lambda page,leaf: values.get(button(page,leaf)[0])==button(page,leaf)[1]
    if get(3,'section_1[0]').lower()!='c' or get(3,'section_2[0]')!='9' or get(3,'section_3[0]'):
        raise AnswerError('This questionnaire is C9 only. Review eligibility category 27 before downloading.')
    if sum(checked(1,f'Part1_Checkbox[{i}]') for i in range(3))!=1:
        raise AnswerError('Select exactly one reason for applying in Part 1.')
    if sum(checked(4,f'Pt3Line1Checkbox[{i}]') for i in range(2))!=1:
        raise AnswerError("Review the applicant's English/interpreter statement in Part 3.")
    if checked(4,'Pt3Line1Checkbox[0]'):
        if not get(4,'Pt3Line1b_Language[0]') or get(4,'Pt3Line1b_Language[0]').casefold()!=get(5,'Part4_NameofLanguage[0]').casefold():
            raise AnswerError('The applicant and interpreter certification languages must match.')
        if not all(get(p,leaf) for p,leaf in [(4,'Pt4Line1a_InterpreterFamilyName[0]'),(4,'Pt4Line1b_InterpreterGivenName[0]'),(5,'Pt5Line3a_StreetNumberName[0]'),(5,'Pt4Line4_InterpreterDaytimeTelephone[0]')]):
            raise AnswerError('Complete and review the interpreter information.')
    if checked(4,'Part3_Checkbox[0]'):
        if not all(get(5,leaf) for leaf in ['Pt5Line1a_PreparerFamilyName[0]','Pt5Line1b_PreparerGivenName[0]','Pt6Line3a_StreetNumberName[0]','Pt5Line4_DaytimePhoneNumber1[0]']):
            raise AnswerError('Complete and review the preparer information.')
        if sum(checked(6,f'Part5Line7_Checkbox[{i}]') for i in range(2))!=1:
            raise AnswerError('Select and review the preparer statement in Part 5.')


def review(case,generate=False):
    import managed_pdf_editor as editor
    error=None
    if request.method=='POST':
        try:
            if not editor.save(case):abort(400,description='Open the PDF review before saving this form.')
            if generate:
                editor.ensure_current(case)
                if request.form.get('review_confirmed')!='yes':
                    raise AnswerError('Confirm review of C9 eligibility, all answers, and interpreter/preparer statements before downloading.')
                data=render_pdf(case);validate_review(data)
                folder=Path(current_app.config['UPLOAD_FOLDER'])/'cases'/str(case.id)/'generated';folder.mkdir(parents=True,exist_ok=True)
                path=folder/f'i765-c9-20250821-{uuid.uuid4().hex}.pdf';path.write_bytes(data)
                relative=path.relative_to(current_app.config['UPLOAD_FOLDER']).as_posix()
                db.session.add(GeneratedForm(case_id=case.id,filename=relative))
                db.session.add(CaseDocument(case_id=case.id,uploaded_by_role=current_user.role,original_filename=final_pdf_filename(case),stored_filename=relative,document_type='Generated Form'))
                case.status='Generated';db.session.commit()
                return send_file(BytesIO(data),mimetype='application/pdf',as_attachment=True,download_name=final_pdf_filename(case))
            db.session.commit()
            return jsonify(saved=True) if request.accept_mimetypes.best=='application/json' else redirect(url_for('case_review',case_id=case.id))
        except AnswerError as exc:
            db.session.rollback();error=str(exc)
    context=editor.context(case)
    unit_labels={unit_field(page,stem,kind)['name']:f'{label}: {kind}'
        for page,stem,label in [(2,'Pt2Line5_Unit','Mailing address'),(2,'Pt2Line7_Unit','Physical address'),
            (5,'Pt5Line3b_Unit','Interpreter address'),(5,'Pt6Line3b_Unit','Preparer address')]
        for kind in ('Apartment','Suite','Floor')}
    for spec in context['editor_fields']:
        if spec['name'] in unit_labels:spec['label']=unit_labels[spec['name']]
    return render_template('managed_review.html',case=case,questions=[],form_name='I-765 C9-only',edition='08/21/25',
        translation_enabled=False,i485_error=error,review_confirmation='I verified the C9 pending-adjustment basis, all answers, and the interpreter/preparer information and statements. These statements reflect the assistance actually provided; signatures and signing dates are not supplied automatically.',
        **context),400 if error else 200
