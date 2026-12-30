import json
from io import BytesIO
import unittest

from bs4 import BeautifulSoup
from pypdf import PdfReader

from models import Case, CaseAnswer, db
from test_managed_forms import ManagedFormsTest
from test_managed_i485 import I485CaaTest
import managed_pdf_editor as editor


class PdfEditorTest(unittest.TestCase):
    def setup_form(self, i485=False):
        self.fixture = I485CaaTest() if i485 else ManagedFormsTest()
        self.fixture.setUp()
        self.addCleanup(self.fixture.doCleanups)
        self.app, self.web = self.fixture.app, self.fixture.web
        self.case_id = 21 if i485 else 20
        self.app.config['MANAGED_TRANSLATION'] = {}

    def review(self):
        response = self.web.get(f'/cases/{self.case_id}/review')
        self.assertEqual(response.status_code, 200)
        soup = BeautifulSoup(response.data, 'html.parser')
        self.assertIsNotNone(soup.select_one('#pdf-pages'))
        self.assertIsNotNone(soup.select_one('#pdf-page-position'))
        self.assertIsNone(soup.select_one('#preview-page'))
        self.assertIsNone(soup.select_one('#pdf-next'))
        return json.loads(soup.select_one('#pdf-editor-data').string), soup.select_one('[name=pdf_revision]')['value']

    def save(self, revision, changes, generate=False):
        return self.web.post(f'/cases/{self.case_id}/'+('generate' if generate else 'review'), data={
            'pdf_editor':'1', 'pdf_revision':revision, 'pdf_changes':json.dumps(changes), 'review_confirmed':'yes'})

    def test_i589_edits_blanks_checkboxes_and_retains_originals(self):
        self.setup_form()
        data, revision = self.review()
        text = next(f for f in data['fields'] if 'PtAILine5_FirstName' in f['name'])
        check = next(f for f in data['fields'] if f['kind'] == 'checkbox' and f['on'])
        response = self.save(revision, {text['name']:'REVIEWED', check['name']:check['on']})
        self.assertEqual(response.status_code,302)
        data, revision = self.review()
        self.assertEqual(next(f['value'] for f in data['fields'] if f['name']==text['name']),'REVIEWED')
        response = self.save(revision,{check['name']:'Off'},generate=True)
        self.assertEqual(response.status_code,200)
        fields=PdfReader(BytesIO(response.data)).get_fields()
        self.assertEqual(fields[text['name']]['/V'],'REVIEWED')
        self.assertEqual(str(fields[check['name']]['/V']),'/Off')
        with self.app.app_context():
            case=db.session.get(Case,20)
            self.assertEqual(CaseAnswer.query.filter_by(case_id=20).count(),2) # edits + generated date only
            self.assertEqual(editor.state(case)['actor_role'],'agency')

    def test_i485_comb_raw_blanks_and_cross_session_conflict(self):
        self.setup_form(i485=True)
        data, revision=self.review()
        comb=next(f for f in data['fields'] if f['comb'] and f['maxlen']==9)
        self.assertEqual(self.save(revision,{comb['name']:'123456789'}).status_code,302)
        self.assertEqual(self.save(revision,{comb['name']:'987654321'}).status_code,409)
        with self.app.app_context():
            from managed_i485 import render_pdf
            pdf=PdfReader(BytesIO(render_pdf(db.session.get(Case,21))))
            self.assertEqual(pdf.get_fields()[comb['name']]['/V'],'123456789')
            widget=next(a.get_object() for p in pdf.pages for a in p.get('/Annots',[]) if str(a.get_object().get('/T',''))==comb['name'].split('.')[-1])
            self.assertEqual(widget['/AP']['/N'].get_data().count(b'Tj'),9)
        _, revision=self.review()
        self.assertEqual(self.save(revision,{'not-a-field':'x'}).status_code,400)
        self.assertEqual(self.save(revision,{comb['name']:'1234567890'}).status_code,400)

    def test_changed_source_requires_new_review_and_tenant_access(self):
        self.setup_form(i485=True)
        data, revision=self.review()
        text=next(f for f in data['fields'] if f['kind']=='text' and not f['maxlen'])
        self.assertEqual(self.save(revision,{text['name']:'CORRECTION'}).status_code,302)
        self.fixture.put({'name_first':'NEW ORIGINAL'})
        with self.app.app_context():
            case=db.session.get(Case,21)
            with self.app.test_request_context():
                from werkzeug.exceptions import Conflict
                with self.assertRaises(Conflict): editor.ensure_current(case)
        data,revision=self.review()
        self.assertEqual(self.save(revision,{}).status_code,302)
        other=self.app.test_client()
        other.post('/login/agency',data={'username':'owner2','password':'test-password'})
        self.assertIn(other.get('/cases/21/review').status_code,(403,404))
        self.assertIn(other.get('/cases/21/review/filled-page/1.png?editor=1').status_code,(403,404))

    def test_continuation_paragraphs_are_editable_pdf_fields(self):
        self.setup_form()
        with self.app.app_context():
            from managed_forms import catalogue
            from models import CaseQuestion
            spec=next(q for q in catalogue()['questions'] if q['kind']=='textarea')
            question=CaseQuestion.query.filter_by(case_type='I-589-20260728',field_key=spec['key']).one()
            db.session.add(CaseAnswer(case_id=20,question_id=question.id,answer_text='Example narrative. '*100))
            parent=CaseQuestion.query.filter_by(case_type='I-589-20260728',field_key='i589_288').one()
            parent_spec=next(q for q in catalogue()['questions'] if q['key']=='i589_288')
            db.session.add(CaseAnswer(case_id=20,question_id=parent.id,answer_text=next(c['label'] for c in parent_spec['choices'] if c['label'].startswith('Yes'))))
            db.session.commit()
        data, revision=self.review()
        continuation=next(f for f in data['fields'] if f['name'].startswith('apex_continuation_') and len(f['value'])>100)
        self.assertEqual(self.save(revision,{continuation['name']:'Edited continuation answer.'}).status_code,302)
        response=self.web.get('/cases/20/review/filled.pdf')
        self.assertEqual(response.status_code,200)
        fields=PdfReader(BytesIO(response.data)).get_fields()
        self.assertEqual(fields[continuation['name']]['/V'],'Edited continuation answer.')
        image=self.web.get(f"/cases/20/review/filled-page/{continuation['page']}.png?editor=1")
        self.assertEqual(image.status_code,200)

    def test_i485_positive_pdf_disclosure_requires_part14_and_preserves_barcodes(self):
        self.setup_form(i485=True)
        from managed_i485_content import pdf_field, schema
        self.fixture.put({'caa_basis':'Cuban native or citizen','visa_denied':'No'})
        data,revision=self.review()
        question=next(q for q in schema()['questions'] if q['key']=='visa_denied')
        yes=next(c for c in question['choices'] if c['value']=='Yes')
        changes={c['field']:c['state'].lstrip('/') if c['value']=='Yes' else 'Off' for c in question['choices']}
        response=self.save(revision,changes,generate=True)
        self.assertEqual(response.status_code,400)
        self.assertIn(b'needs an explanation',response.data)
        for part,value in zip(('a_PageNumber','b_PartNumber','c_ItemNumber'),('14','9','11')):
            changes[pdf_field(24,f'Pt9Line3{part}[0]')['name']]=value
        changes[pdf_field(24,'P14_Line2_AdditionalInfo[0]')['name']]='A visa was denied in 2020.'
        response=self.save(revision,changes,generate=True)
        self.assertEqual(response.status_code,200)
        generated=PdfReader(BytesIO(response.data))
        self.assertIn('i485_Legacy_Client.pdf',response.headers['Content-Disposition'])
        self.assertEqual(str(generated.get_fields()[yes['field']]['/V']),yes['state'])
        from managed_i485_content import ASSETS
        source=PdfReader(ASSETS/'i485-caa-20260918.pdf')
        def barcodes(pdf):
            return [a.get_object()['/AP']['/N'].get_data() for p in pdf.pages for a in p.get('/Annots',[]) if 'BarCode' in a.get_object().get('/T','')]
        self.assertEqual(barcodes(source),barcodes(generated))
        with self.app.app_context():
            row=CaseAnswer.query.filter_by(case_id=21,question_id=self.fixture.q('visa_denied')).one()
            self.assertEqual(row.answer_text,'No')

    def test_overflow_and_invalid_checkbox_rejected_and_reset_restores_source(self):
        self.setup_form()
        data,revision=self.review()
        field=next(f for f in data['fields'] if 'PtAILine5_FirstName' in f['name'])
        self.assertEqual(self.save(revision,{field['name']:'X'*20000}).status_code,400)
        check=next(f for f in data['fields'] if f['kind']=='checkbox')
        self.assertEqual(self.save(revision,{check['name']:'forged'}).status_code,400)
        self.assertEqual(self.save(revision,{field['name']:'CORRECTED'}).status_code,302)
        _,revision=self.review()
        response=self.web.post('/cases/20/review',data={'pdf_editor':'1','pdf_revision':revision,
            'pdf_changes':'{}','pdf_reset':'1'},headers={'Accept':'application/json'})
        self.assertEqual(response.json,{'saved':True})
        data,_=self.review()
        self.assertEqual(next(f['value'] for f in data['fields'] if f['name']==field['name']),'')

    def test_english_draft_review_keeps_original_and_replaces_older_pdf_correction(self):
        self.setup_form()
        self.app.config['MANAGED_TRANSLATION']={'enabled':True,'agency_id':1,'api_key':'sk-test-only'}
        from managed_forms import catalogue
        from models import CaseQuestion
        import managed_translation as translation
        with self.app.app_context():
            records={q.field_key:q.id for q in CaseQuestion.query.filter_by(case_type='I-589-20260728')}
            for key,value in [('i589_288','Yes'),('i589_289','Recibi amenazas.')]:
                db.session.add(CaseAnswer(case_id=20,question_id=records[key],answer_text=value))
            db.session.commit()
            qid=records['i589_289']
        data,revision=self.review()
        def draft(revision,text):
            return self.web.post('/cases/20/review',data={'pdf_editor':'1','pdf_revision':revision,'pdf_changes':'{}',
                f'translation_{qid}':text,f'translation_source_{qid}':translation.digest('Recibi amenazas.')})
        self.assertEqual(draft(revision,'I received threats.').status_code,302)
        data,revision=self.review()
        name=next(q for q in catalogue()['questions'] if q['key']=='i589_289')['fields'][0]
        self.assertEqual(self.save(revision,{name:'Direct PDF correction.'}).status_code,302)
        _,revision=self.review()
        self.assertEqual(draft(revision,'Reviewed English answer.').status_code,302)
        data,_=self.review()
        self.assertEqual(next(f['value'] for f in data['fields'] if f['name']==name),'Reviewed English answer.')
        with self.app.app_context():
            self.assertEqual(CaseAnswer.query.filter_by(case_id=20,question_id=qid).one().answer_text,'Recibi amenazas.')

    def test_i589_revised_multiline_pdf_appearance_wraps_and_keeps_full_value(self):
        self.setup_form()
        data,revision=self.review()
        spec=next(f for f in data['fields'] if f['multiline'] and f['page']>=5 and f['rect'][3]-f['rect'][1]>70)
        value=('I applied for asylum in 2021 and later continued my application in immigration court. '*6)+'ENDOFANSWER'
        self.assertEqual(self.save(revision,{spec['name']:value}).status_code,302)
        _,revision=self.review()
        response=self.save(revision,{},generate=True)
        self.assertEqual(response.status_code,200)
        pdf=PdfReader(BytesIO(response.data))
        self.assertEqual(pdf.get_fields()[spec['name']]['/V'],value)
        widget=next(a.get_object() for a in pdf.pages[spec['page']-1].get('/Annots',[]) if a.get_object().get('/T') in (spec['name'],spec['name'].split('.')[-1]))
        appearance=widget['/AP']['/N'].get_data()
        self.assertGreater(appearance.count(b'Tj'),2)
        self.assertIn(b'ENDOFANSWER',appearance)


if __name__=='__main__': unittest.main()
