import tempfile
import unittest
from io import BytesIO
from pathlib import Path

from pypdf import PdfReader

import test_client_tags as fixtures
from models import Case, CaseAnswer, CaseQuestion, Client, CrmCase, SubscriptionTool, db
from managed_forms import ASSETS, CODE, catalogue, install, render_pdf


class ManagedFormsTest(unittest.TestCase):
    def setUp(self):
        self.fixture = fixtures.ClientTagsTest()
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.app = self.fixture.app
        self.web = self.fixture.web
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.app.config['UPLOAD_FOLDER'] = self.folder.name
        with self.app.app_context():
            template = install()
            self.assertEqual(template.label, 'i589 v.07.28.2026')
            client = db.session.get(Client, 1)
            client.set_password('client-test')
            client.agency.subscriptions.append(SubscriptionTool(name='Form Filler'))
            db.session.add(Case(id=20, agency_id=1, client_id=1, case_type=CODE))
            db.session.commit()

    def question(self, fragment):
        spec = next(q for q in catalogue()['questions'] if any(fragment in name for name in q['fields']))
        return CaseQuestion.query.filter_by(case_type=CODE, field_key=spec['key']).one(), spec

    def test_catalogue_coverage_and_install_is_repeatable(self):
        with self.app.app_context():
            before = [(q.id, q.field_key) for q in CaseQuestion.query.filter_by(case_type=CODE)]
            install()
            self.assertEqual(before, [(q.id, q.field_key) for q in CaseQuestion.query.filter_by(case_type=CODE)])
        import fitz
        source = fitz.open(ASSETS / 'i589-20260728.pdf')
        names = {w.field_name for p in source for w in p.widgets()}
        used = [field for spec in catalogue()['questions'] for field in spec['fields']]
        self.assertEqual(len(used), len(set(used)))
        self.assertEqual(names, set(used) | set(catalogue()['excluded_fields']))

    def test_client_save_review_edit_generate_and_canonical_pdf(self):
        client_web = self.app.test_client()
        self.assertEqual(client_web.post('/login/client', data={'username':'legacy', 'password':'client-test'}).status_code,302)
        with self.app.app_context():
            q, spec = self.question('PtAILine5_FirstName')
            key = f'question_{q.id}'
        response = client_web.post('/client/cases/20/questionnaire?section=1', data={key:'ANA', 'action':'exit'})
        self.assertEqual(response.status_code,302)
        self.assertEqual(self.web.get('/cases/20/review').status_code,200)
        self.assertEqual(self.web.post('/cases/20/review',data={key:'ANABEL'}).status_code,302)
        generated = self.web.post('/cases/20/generate',data={key:'ANABEL'})
        self.assertEqual(generated.status_code,200)
        self.assertIn('i589_Legacy_Client.pdf',generated.headers['Content-Disposition'])
        pdf = PdfReader(BytesIO(generated.data))
        self.assertEqual(len(pdf.pages),12)
        self.assertEqual(pdf.get_fields()[spec['fields'][0]]['/V'],'ANABEL')
        self.assertNotIn('/XFA',pdf.trailer['/Root']['/AcroForm'])
        self.assertEqual(len(list(Path(self.folder.name).rglob('*.pdf'))),1)
        with self.app.app_context():
            from models import GeneratedForm
            stored=GeneratedForm.query.filter_by(case_id=20).one().filename
        archived=self.web.get('/uploads/'+stored)
        self.assertEqual(archived.status_code,200)
        self.assertIn('i589_Legacy_Client.pdf',archived.headers['Content-Disposition'])
        archived.close()
        preview = self.web.get('/cases/20/review/filled.pdf')
        self.assertEqual(preview.status_code,200)
        self.assertIn('no-store',preview.headers['Cache-Control'])
        self.assertIn(client_web.get('/cases/20/review/filled.pdf').status_code,(302,403))
        image = self.web.get('/cases/20/review/filled-page/1.png')
        self.assertEqual(image.status_code, 200)
        self.assertTrue(image.data.startswith(b'\x89PNG'))
        self.assertEqual(self.web.get('/cases/20/review/filled-page/99.png').status_code,404)

    def test_agency_preparer_and_generation_date_are_automatic(self):
        from bs4 import BeautifulSoup
        from datetime import datetime
        from unittest.mock import patch
        from zoneinfo import ZoneInfo
        from managed_forms import questions_and_answers
        client = self.app.test_client()
        client.post('/login/client', data={'username': 'legacy', 'password': 'client-test'})
        with self.app.app_context():
            specs = {q['key']: q for q in questions_and_answers(db.session.get(Case, 20))}
            db.session.add(CaseAnswer(case_id=20, question_id=specs['i589_320']['id'], answer_text='No'))
            db.session.commit()
            self.assertNotIn('i589_322', {q['key'] for q in questions_and_answers(db.session.get(Case, 20), client=True)})
            before = PdfReader(BytesIO(render_pdf(db.session.get(Case, 20)))).get_fields()
            self.assertIn(before[specs['i589_322']['fields'][0]].get('/V'), ('', None))
        review = BeautifulSoup(self.web.get('/cases/20/review').data, 'html.parser')
        for key in ('i589_320', 'i589_322'):
            self.assertIsNone(review.select_one(f'[name="question_{specs[key]["id"]}"]'))
        for day in (4, 5):
            with patch('managed_forms.datetime') as clock:
                clock.now.return_value = datetime(2026, 11, day, 23, 30, tzinfo=ZoneInfo('America/New_York'))
                response = self.web.post('/cases/20/generate', data={f'question_{specs["i589_322"]["id"]}': '01/01/1900',
                                                                    f'question_{specs["i589_320"]["id"]}': 'No'})
                self.assertEqual(response.status_code, 200)
                clock.now.assert_called_once_with(ZoneInfo('America/New_York'))
            fields = PdfReader(BytesIO(response.data)).get_fields()
            self.assertEqual(fields[specs['i589_322']['fields'][0]]['/V'], f'11/0{day}/2026')
            for choice in specs['i589_320']['choices']:
                self.assertEqual(str(fields[choice['field']]['/V']) != '/Off', choice['label'].startswith('Yes'))
            with self.app.app_context():
                saved = CaseAnswer.query.filter_by(case_id=20, question_id=specs['i589_322']['id']).one()
                self.assertEqual(saved.answer_text, f'11/0{day}/2026')
            with patch('managed_forms.datetime') as clock:
                preview = PdfReader(BytesIO(self.web.get('/cases/20/review/filled.pdf').data))
                clock.now.assert_not_called()
                self.assertEqual(preview.get_fields()[specs['i589_322']['fields'][0]]['/V'], f'11/0{day}/2026')

    def test_choices_and_long_answers_are_preserved(self):
        with self.app.app_context():
            case=db.session.get(Case,20)
            q,spec=self.question('PartALine9Sex')
            choice=spec['choices'][0]
            db.session.add(CaseAnswer(case_id=20,question_id=q.id,answer_text=choice['label']))
            narrative=next(s for s in catalogue()['questions'] if s['kind']=='textarea')
            text='Complete factual narrative. '*100
            nq=CaseQuestion.query.filter_by(case_type=CODE,field_key=narrative['key']).one()
            db.session.add(CaseAnswer(case_id=20,question_id=nq.id,answer_text=text))
            parent=CaseQuestion.query.filter_by(case_type=CODE,field_key='i589_288').one()
            parent_spec=next(s for s in catalogue()['questions'] if s['key']=='i589_288')
            db.session.add(CaseAnswer(case_id=20,question_id=parent.id,answer_text=next(c['label'] for c in parent_spec['choices'] if c['label'].startswith('Yes'))))
            db.session.commit()
            pdf=PdfReader(BytesIO(render_pdf(case)))
            self.assertNotEqual(str(pdf.get_fields()[choice['field']]['/V']),'/Off')
            self.assertGreater(len(pdf.pages),12)
            self.assertIn('Complete factual narrative.',pdf.pages[12].extract_text())
            for field in catalogue()['excluded_fields']:
                if 'BarCode' not in field:
                    self.assertIn(pdf.get_fields().get(field,{}).get('/V'), (None, '', '/Off'))
        self.assertEqual(self.web.post('/cases/20/review',data={f'question_{q.id}':'Invalid option'}).status_code,400)

    def test_crm_assignment_legacy_preservation_and_access(self):
        from app import available_form_templates, sync_crm_case_questionnaire
        with self.app.app_context():
            legacy=CaseQuestion(case_type='I-589',field_key='legacy-test',prompt='Legacy question')
            db.session.add(legacy)
            db.session.flush()
            old=Case(id=21,agency_id=1,client_id=1,case_type='I-589')
            db.session.add(old)
            db.session.add(CaseAnswer(case_id=21,question_id=legacy.id,answer_text='Original answer'))
            crm=CrmCase(id=30,agency_id=1,client_id=1,title='Asylum')
            db.session.add(crm)
            db.session.commit()
        with self.web.session_transaction() as session:
            login_id=session['_user_id']
        with self.app.test_request_context('/test',method='POST',data={'form_codes':CODE}):
            from flask_login import login_user
            from models import AgencyUser
            login_user(db.session.get(AgencyUser,1))
            crm=db.session.get(CrmCase,30)
            sync_crm_case_questionnaire(crm)
            db.session.commit()
            self.assertEqual(crm.form_filler_case.case_type,CODE)
            install()
            self.assertEqual(db.session.get(Case,21).answers[0].answer_text,'Original answer')
            self.assertIn(CODE,[template.code for template in available_form_templates()])
        self.assertEqual(self.web.get('/apex/subscriptions/form-filler/new').status_code,410)
        self.web.post('/login/agency',data={'username':'owner2','password':'test-password'})
        self.assertIn(self.web.get('/cases/20/review').status_code,(403,404))
        self.assertIn(self.web.get('/cases/20/review/filled-page/1.png').status_code,(403,404))
        with self.web.session_transaction() as session:
            session['_user_id']=login_id
        with unittest.mock.patch.dict(self.app.config,WTF_CSRF_ENABLED=True):
            self.assertEqual(self.web.post('/cases/20/review',data={}).status_code,400)

    def test_every_mapped_field_retains_value_and_appearance(self):
        with self.app.app_context():
            expected={}
            for index,spec in enumerate(catalogue()['questions']):
                q=CaseQuestion.query.filter_by(case_type=CODE,field_key=spec['key']).one()
                value=spec['choices'][0]['label'] if spec['choices'] else f'TEST{index:03}'
                db.session.add(CaseAnswer(case_id=20,question_id=q.id,answer_text=value))
                if not spec['choices'] and int(spec['key'].split('_')[1]) not in range(52,58):
                    expected.update({field:value for field in spec['fields']})
            db.session.commit()
            from managed_forms import pdf_questions
            expected = {field: spec['value'] for spec in pdf_questions(db.session.get(Case,20))
                        if not spec['choices'] for field in spec['fields']}
            data=render_pdf(db.session.get(Case,20))
            pdf=PdfReader(BytesIO(data))
            continuation_text=' '.join(page.extract_text() for page in pdf.pages[12:])
            for name,value in expected.items():
                actual=pdf.get_fields()[name]['/V']
                if actual.startswith('['):
                    self.assertIn(value,continuation_text)
                else:
                    self.assertEqual(actual,value,name)
            import fitz
            rendered=fitz.open(stream=data,filetype='pdf')
            for page in rendered:
                for widget in page.widgets():
                    if widget.field_name in expected:
                        self.assertEqual(widget.field_value,pdf.get_fields()[widget.field_name]['/V'])
            for page in pdf.pages:
                for annotation in page.get('/Annots',[]):
                    widget=annotation.get_object()
                    if widget.get('/T') in expected:
                        self.assertIn('/N',widget.get('/AP',{}))

    def test_single_question_navigation_resume_and_translations(self):
        from bs4 import BeautifulSoup
        from managed_forms import questions_and_answers
        client=self.app.test_client()
        client.post('/login/client',data={'username':'legacy','password':'client-test'})
        with self.app.app_context():
            questions=questions_and_answers(db.session.get(Case,20),client=True)
            self.assertTrue(all(q['prompt_es'] and q['prompt_en'] for q in questions))
            self.assertTrue(all(c['label_es'] for q in questions for c in q['choices']))
            self.assertFalse(any('use only' in q['prompt'].lower() for q in questions))
            first=questions[0]
            second=questions[1]
        response=client.get('/client/cases/20/questionnaire')
        page=BeautifulSoup(response.data,'html.parser')
        self.assertEqual(len(page.select('.managed-current-question [name^="question_"]')),1)
        self.assertEqual(page.select_one('label[for^="answer-"]')['data-question-es'],first['prompt_es'])
        self.assertEqual(len(page.select('.managed-question-nav [aria-current="step"]')),1)
        saved=client.post('/client/cases/20/questionnaire?q='+first['key'],data={f'question_{first["id"]}':'Yes',f'question_{second["id"]}':'FORGED','action':'exit'})
        self.assertEqual(saved.status_code,302)
        resumed=BeautifulSoup(client.get('/client/cases/20/questionnaire').data,'html.parser')
        self.assertIsNotNone(resumed.select_one(f'[name="question_{second["id"]}"]'))
        self.assertGreater(float(resumed.select_one('progress')['value']),0)
        with self.app.app_context():
            self.assertIsNone(CaseAnswer.query.filter_by(case_id=20,question_id=second['id']).first())
        client.post('/client/cases/20/questionnaire?q='+second['key'],data={f'question_{second["id"]}':'123456789','action':'back'})
        revisited=BeautifulSoup(client.get('/client/cases/20/questionnaire?q='+first['key']).data,'html.parser')
        self.assertEqual(revisited.select_one('option[selected]')['value'],'Yes')
        jumped=client.post('/client/cases/20/questionnaire?q='+second['key'],data={f'question_{second["id"]}':'987654321','action':'jump','jump_to':first['key']})
        self.assertEqual(jumped.status_code,302)
        self.assertIn(first['key'],jumped.location)
        with self.app.app_context():
            self.assertEqual(CaseAnswer.query.filter_by(case_id=20,question_id=second['id']).one().answer_text,'987654321')

    def test_paired_yes_no_maps_both_pdf_boxes_without_duplicate_question(self):
        from managed_forms import questions_and_answers
        with self.app.app_context():
            q=CaseQuestion.query.filter_by(case_type=CODE,field_key='i589_082').one()
            legacy=CaseQuestion.query.filter_by(case_type=CODE,field_key='i589_083').one()
            db.session.add(CaseAnswer(case_id=20,question_id=legacy.id,answer_text='Yes'))
            db.session.commit()
            presented=questions_and_answers(db.session.get(Case,20),client=True)
            primary=next(s for s in presented if s['key']=='i589_082')
            self.assertEqual(primary['value'],'No')
            self.assertFalse(any(s['key']=='i589_083' for s in presented))
            fields=PdfReader(BytesIO(render_pdf(db.session.get(Case,20)))).get_fields()
            self.assertEqual(str(fields[primary['choices'][0]['field']]['/V']),'/Off')
            self.assertNotEqual(str(fields[primary['choices'][1]['field']]['/V']),'/Off')

    def test_grouped_addresses_preserve_individual_answers_and_pdf_mapping(self):
        from bs4 import BeautifulSoup
        from managed_forms import client_steps, questions_and_answers
        client = self.app.test_client()
        client.post('/login/client', data={'username': 'legacy', 'password': 'client-test'})
        with self.app.app_context():
            flat = questions_and_answers(db.session.get(Case, 20), client=True)
            steps = client_steps(flat)
            self.assertEqual(len(steps), len(flat) - 46)
            address = next(q for q in steps if q['key'] == 'i589_009')
            mailing = next(q for q in steps if q['key'] == 'i589_016')
            self.assertEqual(len(address['components']), 5)
            self.assertEqual(len(mailing['components']), 6)
            self.assertNotIn('i589_010', [q['key'] for q in steps])
            self.assertIn('i589_014', [q['key'] for q in steps])
            values = ['123 Main Street', '', 'Miami', 'FL', '33101']
            payload = {f'question_{q["id"]}': v for q, v in zip(address['components'], values)}
            forged = flat[0]
        page = BeautifulSoup(client.get('/client/cases/20/questionnaire?q=i589_010').data, 'html.parser')
        self.assertEqual(len(page.select('.managed-address [name^="question_"]')), 5)
        self.assertEqual(page.select_one('legend')['data-question-es'], address['prompt_es'])
        self.assertIsNone(page.select_one('.managed-question-nav a[href$="q=i589_010"]'))
        response = client.post('/client/cases/20/questionnaire?q=i589_009', data={
            **payload, f'question_{forged["id"]}': 'Yes', 'action': 'exit'})
        self.assertEqual(response.status_code, 302)
        resumed = BeautifulSoup(client.get('/client/cases/20/questionnaire').data, 'html.parser')
        self.assertIsNotNone(resumed.select_one('.managed-current-question [name="phone_%s"]' % next(q['id'] for q in flat if q['key'] == 'i589_014')))
        with self.app.app_context():
            case = db.session.get(Case, 20)
            self.assertIsNone(CaseAnswer.query.filter_by(case_id=20, question_id=forged['id']).first())
            self.assertTrue(next(q for q in client_steps(questions_and_answers(case, client=True)) if q['key'] == address['key'])['value'])
            fields = PdfReader(BytesIO(render_pdf(case))).get_fields()
            for component, value in zip(address['components'], values):
                self.assertEqual(fields[component['fields'][0]].get('/V', ''), value)
        page = BeautifulSoup(client.get('/client/cases/20/questionnaire?q=i589_009').data, 'html.parser')
        self.assertEqual(page.select_one('.managed-address input')['value'], values[0])
        # Partial addresses stay resumable, including old component-key bookmarks.
        client.post('/client/cases/20/questionnaire?q=i589_013', data={**payload, f'question_{address["components"][2]["id"]}': '', 'action': 'exit'})
        page = BeautifulSoup(client.get('/client/cases/20/questionnaire').data, 'html.parser')
        self.assertIsNotNone(page.select_one('.managed-address'))
        self.assertEqual(page.select_one('.managed-address input')['value'], values[0])
        with client.session_transaction() as saved:
            saved['managed_resume_20'] = 'i589_022'
        client.post('/client/cases/20/questionnaire?q=flow_mailing', data={'question_flow_mailing': 'Yes', 'action': 'exit'})
        with client.session_transaction() as saved:
            saved['managed_resume_20'] = 'i589_022'
        page = BeautifulSoup(client.get('/client/cases/20/questionnaire').data, 'html.parser')
        self.assertEqual(len(page.select('.managed-address [name^="question_"]')), 6)

    def test_simple_questions_and_combined_phone_keep_pdf_components(self):
        from bs4 import BeautifulSoup
        from managed_forms import client_steps, questions_and_answers
        from managed_i589_content import address_title
        self.assertEqual(address_title(184)[1], '¿Dónde vivía usted antes de entrar a Estados Unidos?')
        self.assertIn('you, the applicant', address_title(184)[0])
        client = self.app.test_client()
        client.post('/login/client', data={'username': 'legacy', 'password': 'client-test'})
        with self.app.app_context():
            flat = questions_and_answers(db.session.get(Case, 20), client=True)
            steps = client_steps(flat)
            for step in steps:
                self.assertFalse(step['prompt_en'].startswith(('Part ', 'Supplement ', 'Your spouse:', 'Child ', 'School ', 'Employment ')), step['key'])
                self.assertFalse(step['prompt_es'].startswith(('Parte ', 'Suplemento ', 'Su cónyuge:', 'Hijo/a ', 'Escuela ', 'Empleo ')), step['key'])
            phone = next(q for q in steps if q['key'] == 'i589_014')
            self.assertEqual(phone['prompt_en'], 'What is your phone number?')
            self.assertEqual(phone['prompt_es'], '¿Cuál es su número de teléfono?')
            self.assertNotIn('i589_015', [q['key'] for q in steps])
            self.assertIn('cónyuge', next(q for q in steps if q['key'] == 'i589_064')['prompt_es'])
            self.assertNotIn('Part B', next(q for q in steps if q['key'] == 'i589_288')['prompt_en'])
            for component, value in zip(phone['components'], ['305', '5550123']):
                db.session.add(CaseAnswer(case_id=20, question_id=component['id'], answer_text=value))
            db.session.commit()
        page = BeautifulSoup(client.get('/client/cases/20/questionnaire?q=i589_015').data, 'html.parser')
        self.assertEqual(page.select_one('input[type="tel"]')['value'], '3055550123')
        self.assertEqual(len(page.select('input[type="tel"]')), 1)
        response = client.post('/client/cases/20/questionnaire?q=i589_014', data={f'phone_{phone["id"]}': '+1 (305) 555-0456', 'action': 'exit'})
        self.assertEqual(response.status_code, 302)
        with self.app.app_context():
            case = db.session.get(Case, 20)
            fields = PdfReader(BytesIO(render_pdf(case))).get_fields()
            for component, value in zip(phone['components'], ['305', '5550456']):
                self.assertEqual(CaseAnswer.query.filter_by(case_id=20, question_id=component['id']).one().answer_text, value)
                self.assertEqual(fields[component['fields'][0]]['/V'], value)
        invalid = client.post('/client/cases/20/questionnaire?q=i589_014', data={f'phone_{phone["id"]}': '123', 'action': 'next'})
        self.assertEqual(invalid.status_code, 400)
        page = BeautifulSoup(invalid.data, 'html.parser')
        self.assertEqual(page.select_one('input[type="tel"]')['value'], '123')
        self.assertIsNotNone(page.select_one('[role="alert"][data-question-es]'))
        with self.app.app_context():
            self.assertEqual(CaseAnswer.query.filter_by(case_id=20, question_id=phone['components'][1]['id']).one().answer_text, '5550456')
        # Already-open old forms still save one component without erasing the other.
        client.post('/client/cases/20/questionnaire?q=i589_015', data={f'question_{phone["components"][1]["id"]}': '5550789', 'action': 'exit'})
        page = BeautifulSoup(client.get('/client/cases/20/questionnaire?q=i589_014').data, 'html.parser')
        self.assertEqual(page.select_one('input[type="tel"]')['value'], '3055550789')
        client.post('/client/cases/20/questionnaire?q=i589_014', data={f'phone_{phone["id"]}': '', 'action': 'exit'})
        with self.app.app_context():
            self.assertTrue(all(not CaseAnswer.query.filter_by(case_id=20, question_id=c['id']).one().answer_text for c in phone['components']))


if __name__=='__main__':
    unittest.main()
