from io import BytesIO
import json
import unittest

from bs4 import BeautifulSoup
from pypdf import PdfReader

from models import Case,CaseAnswer,CaseQuestion,FormTemplate,db
import managed_i765 as managed
from managed_i765_content import ASSETS,CODE,LABEL,button,catalogue,field,schema,unit_field
from test_managed_forms import ManagedFormsTest


class I765C9Test(unittest.TestCase):
    def setUp(self):
        fixture=ManagedFormsTest();fixture.setUp();self.addCleanup(fixture.doCleanups)
        self.app,self.web=fixture.app,fixture.web
        self.app.config['MANAGED_TRANSLATION']={'enabled':True,'agency_id':1,'api_key':'sk-test-never-used'}
        with self.app.app_context():
            managed.install()
            db.session.add(Case(id=22,agency_id=1,client_id=1,case_type=CODE));db.session.commit()
        self.client=self.app.test_client()
        self.client.post('/login/client',data={'username':'legacy','password':'client-test'})

    def put(self,values):
        with self.app.app_context():
            records={q.field_key:q.id for q in CaseQuestion.query.filter_by(case_type=CODE)}
            for key,value in values.items():
                row=CaseAnswer.query.filter_by(case_id=22,question_id=records[key]).first() or CaseAnswer(case_id=22,question_id=records[key])
                row.answer_text=value;db.session.add(row)
            db.session.commit()

    def revision(self):
        page=self.web.get('/cases/22/review');self.assertEqual(page.status_code,200)
        soup=BeautifulSoup(page.data,'html.parser')
        self.assertNotIn(b'translation-status',page.data)
        data=json.loads(soup.select_one('#pdf-editor-data').string)
        self.assertEqual(len(data['pages']),7)
        return soup.select_one('[name=pdf_revision]')['value']

    def post_review(self,changes=None,confirm=True):
        data={'pdf_editor':'1','pdf_revision':self.revision(),'pdf_changes':json.dumps(changes or {})}
        if confirm:data['review_confirmed']='yes'
        return self.web.post('/cases/22/generate',data=data)

    def test_install_and_c9_question_scope(self):
        with self.app.app_context():
            before=(Case.query.count(),CaseAnswer.query.count(),CaseQuestion.query.filter_by(case_type=CODE).count())
            managed.install()
            self.assertEqual(before,(Case.query.count(),CaseAnswer.query.count(),CaseQuestion.query.filter_by(case_type=CODE).count()))
            self.assertEqual(FormTemplate.query.filter_by(code=CODE).one().label,LABEL)
            self.assertTrue(FormTemplate.query.filter_by(code='I-589-20260728').one().is_active)
            from app import available_form_templates
            self.assertIn(CODE,[t.code for t in available_form_templates()])
        keys={q['key'] for q in schema()['questions']}
        self.assertTrue({'reason','previous_i765','ssn','sevis','current_status'}<=keys)
        self.assertFalse({'stem','everify','asylum_arrest','h1b_spouse','eligibility_category'}&keys)

    def test_default_values_signatures_and_barcodes(self):
        with self.app.app_context():
            case=db.session.get(Case,22);data=managed.render_pdf(case)
            pdf=PdfReader(BytesIO(data));values=pdf.get_fields()
            self.assertEqual(len(pdf.pages),7)
            for page,leaf,value in [(3,'section_1[0]','c'),(3,'section_2[0]','9'),
                (4,'Pt4Line1b_InterpreterGivenName[0]','Karel'),(4,'Pt4Line1a_InterpreterFamilyName[0]','Gonzalez Duardo'),
                (4,'Pt4Line2_InterpreterBusinessorOrg[0]','OCSLLC'),(5,'Part4_NameofLanguage[0]','Spanish'),
                (5,'Pt5Line3b_AptSteFlrNumber[0]','240U'),(5,'Pt6Line3a_StreetNumberName[0]','3700 W 16th AVE'),
                (5,'Pt6Line3e_ZipCode[0]','33012'),(5,'Pt5Line4_DaytimePhoneNumber1[0]','3059128613')]:
                self.assertEqual(values[field(page,leaf)['name']]['/V'],value)
            for target in [(4,'Pt3Line1Checkbox[0]'),(4,'Part3_Checkbox[0]'),(6,'Part5Line7_Checkbox[0]'),
                (5,unit_field(5,'Pt5Line3b_Unit','Suite')['leaf']),(5,unit_field(5,'Pt6Line3b_Unit','Suite')['leaf'])]:
                name,state=button(*target);self.assertEqual(str(values[name]['/V']),state)
            for f in catalogue()['fields']:
                if 'Signature' in f['leaf'] or f['leaf'] in ('Pt4Line6_Email[0]','Pt5Line6_Email[0]'):
                    self.assertIn(values[f['name']].get('/V'),('',None))
                if f['page']==3 and f['kind']=='/Btn':
                    self.assertIn(str(values[f['name']].get('/V','/Off')),('/Off',''))
            def barcodes(p):return [a.get_object()['/AP']['/N'].get_data() for page in p.pages for a in page.get('/Annots',[]) if 'BarCode' in a.get_object().get('/T','')]
            self.assertEqual(barcodes(pdf),barcodes(PdfReader(ASSETS/'i765-c9-20250821.pdf')))
            case.agency_id=2
            other=PdfReader(BytesIO(managed.render_pdf(case))).get_fields()
            self.assertEqual(other[field(4,'Pt4Line1b_InterpreterGivenName[0]')['name']]['/V'],'')
            self.assertEqual(other[field(3,'section_2[0]')['name']]['/V'],'9')
            db.session.rollback()

    def test_client_grouped_aliases_addresses_and_field_validation(self):
        self.put({'other_names':'Yes','alias_count':'4','mail_same':'No','citizenship_count':'3'})
        page=self.client.get('/client/cases/22/questionnaire?q=aliases')
        self.assertEqual(page.status_code,200)
        self.assertEqual(len(BeautifulSoup(page.data,'html.parser').select('.i485-block-title[data-i485-when]')),10)
        with self.app.app_context():
            groups=managed.client_groups(db.session.get(Case,22))
            self.assertIn('physical',[g['key'] for g in groups])
            self.assertEqual(len([q for q in next(g for g in groups if g['key']=='aliases')['questions'] if managed.matches(q['when'],managed.answers(db.session.get(Case,22)))]),12)
            mail=next(g for g in groups if g['key']=='mailing')
            zip_id=next(q['id'] for q in mail['questions'] if q['key']=='mail_zip')
            reason=next(q.id for q in CaseQuestion.query.filter_by(case_type=CODE,field_key='reason'))
        response=self.client.post('/client/cases/22/questionnaire?q=mailing',data={f'question_{zip_id}':'bad','action':'exit'})
        self.assertEqual(response.status_code,400);self.assertIn(b'ZIP',response.data)
        response=self.client.post('/client/cases/22/questionnaire?q=application',data={f'question_{reason}':'Initial permission','action':'next'})
        self.assertEqual(response.status_code,400);self.assertIn(b'previously filed',response.data)
        self.put({'mail_same':'Yes','other_names':'No'})
        with self.app.app_context():
            groups=managed.client_groups(db.session.get(Case,22))
            self.assertNotIn('physical',[g['key'] for g in groups]);self.assertNotIn('aliases',[g['key'] for g in groups])

    def test_pdf_mapping_continuations_and_character_boxes(self):
        self.put({'name_first':'ANA','name_last':'EXAMPLE','name_middle':'MARIA','alien':'123456789','ssn':'123456789',
            'other_names':'Yes','alias_count':'4','alias4_first':'OTHER','alias4_last':'NAME',
            'citizenship_count':'3','citizenship1':'Cuba','citizenship2':'Spain','citizenship3':'Canada'})
        with self.app.app_context():
            data=managed.render_pdf(db.session.get(Case,22));pdf=PdfReader(BytesIO(data));values=pdf.get_fields()
            self.assertEqual(values[field(7,'Line1a_FamilyName[0]')['name']]['/V'],'EXAMPLE')
            self.assertIn('OTHER',values[field(7,'Pt6Line4d_AdditionalInfo[1]')['name']]['/V'])
            self.assertEqual(values[field(7,'Pt6Line4d_AdditionalInfo[0]')['name']]['/V'],'Canada')
            for leaf in ('Line7_AlienNumber[0]','Line12b_SSN[0]'):
                obj=next(a.get_object() for a in pdf.pages[1]['/Annots'] if a.get_object().get('/T')==leaf)
                self.assertEqual(obj['/AP']['/N'].get_data().count(b'Tj'),9)

    def test_agency_review_download_guards_and_permissions(self):
        self.put({'reason':'Initial permission','name_first':'ANA','name_last':'EXAMPLE'})
        self.assertEqual(self.post_review(confirm=False).status_code,400)
        self.assertEqual(self.post_review({field(3,'section_2[0]')['name']:'8'}).status_code,400)
        result=self.post_review();self.assertEqual(result.status_code,200)
        self.assertIn('i765_Legacy_Client.pdf',result.headers['Content-Disposition'])
        self.assertIn(self.client.get('/cases/22/review').status_code,(302,403))
        self.assertIn(self.client.get('/cases/22/review/filled-page/1.png').status_code,(302,403))
        other=self.app.test_client();other.post('/login/agency',data={'username':'owner2','password':'test-password'})
        self.assertIn(other.get('/cases/22/review').status_code,(403,404))
        image=self.web.get('/cases/22/review/filled-page/5.png?editor=1')
        self.assertEqual(image.status_code,200)
        self.assertIn('no-store',image.headers['Cache-Control'])
