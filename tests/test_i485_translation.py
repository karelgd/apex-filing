import json
import unittest
from unittest.mock import Mock, patch

from bs4 import BeautifulSoup

import managed_i485 as managed
import managed_translation as translation
from managed_i485_content import ASSETS, pdf_field
from models import Case, CaseAnswer, db
from test_managed_i485 import I485CaaTest


class I485TranslationTest(unittest.TestCase):
    def setUp(self):
        fixture=I485CaaTest()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        self.app,self.web,self.client=fixture.app,fixture.web,fixture.client
        self.put,self.q=fixture.put,fixture.q
        self.app.config['MANAGED_TRANSLATION']={'enabled':True,'agency_id':1,'api_key':'sk-test-only'}

    def choose(self,choice='accept'):
        return self.client.post('/client/cases/21/questionnaire?translation_consent=1',data={
            'notice_version':translation.I485_NOTICE_VERSION,'translation_choice':choice,
            'translation_agree':'yes' if choice=='accept' else '', 'consent_language':'es'})

    def translate(self):
        return self.web.post('/cases/21/review/translate')

    def provider(self,**kwargs):
        return Mock(raise_for_status=Mock(),json=Mock(return_value={
            'status':'completed','usage':{'input_tokens':1000,'output_tokens':500},
            'output':[{'type':'message','content':[{'type':'output_text','text':json.dumps(kwargs)}]}]}))

    def test_i485_consent_is_separate_and_decline_prevents_api_calls(self):
        self.put({'work_count':'1','work1_occupation':'Maestro'})
        with patch('managed_translation.requests.post') as provider:
            self.assertEqual(self.translate().json['state'],'consent')
            page=self.client.get('/client/cases/21/questionnaire?q=identity')
            self.assertIn(b'Optional English translation',page.data)
            self.assertIn(b'job occupations',page.data)
            self.assertNotIn(b'pages 5',page.data)
            notice=self.client.get('/client/cases/21/questionnaire?translation_notice=1')
            self.assertIn(b'Foreign addresses remain in their original language',notice.data)
            self.assertIn('ocupaciones laborales'.encode(),notice.data)
            self.assertEqual(self.choose('decline').status_code,302)
            self.assertEqual(self.translate().json['state'],'consent')
            self.assertIn(b'i485-intake',self.client.get('/client/cases/21/questionnaire?q=identity').data)
            provider.assert_not_called()
        self.assertEqual(self.choose().status_code,302)
        with self.app.app_context():
            self.assertEqual(translation.consent_for(db.session.get(Case,21)).version,'i485-translation-1')

    def test_only_active_narratives_and_occupations_are_sent_and_used_in_pdf(self):
        self.choose()
        self.put({'work_count':'2','work1_employer':'COMPANIA PRIVADA','work1_occupation':'Maestro',
                  'work2_occupation':'Electricista','work3_occupation':'INACTIVE OCCUPATION',
                  'has_foreign_work':'Yes','foreign_occupation':'Carpintero',
                  'foreign_street':'Calle Privada 24','foreign_country':'Cuba','name_first':'NOMBRE PRIVADO',
                  'detained':'Yes','detained_details':'Me detuvieron al entrar.',
                  'relief':'No','relief_details':'INACTIVE NARRATIVE','organizations':'Yes',
                  'organization_count':'1','org1_name':'NOMBRE ORGANIZACION',
                  'org1_purpose':'Apoyo comunitario','org1_role':'Miembro'})
        expected={'work1_occupation':'Teacher','work2_occupation':'Electrician',
                  'foreign_occupation':'Carpenter','detained_details':'I was detained on entry.',
                  'org1_purpose':'Community support','org1_role':'Member'}
        with patch('managed_translation.requests.post',return_value=self.provider(**expected)) as provider:
            self.assertEqual(self.translate().json,{'state':'complete','count':len(expected)})
            payload=provider.call_args.kwargs['json']
            self.assertEqual(set(json.loads(payload['input'])),set(expected))
            for text in ('Calle Privada 24','COMPANIA PRIVADA','NOMBRE PRIVADO','NOMBRE ORGANIZACION','INACTIVE'):
                self.assertNotIn(text,payload['input'])
            self.assertFalse(payload['store'])
            self.assertIn('street addresses',payload['instructions'])
            self.assertEqual(self.translate().json['count'],0)
            provider.assert_called_once()
        with self.app.app_context():
            case=db.session.get(Case,21)
            values,notes=managed.pdf_values(case)
            self.assertEqual(values[pdf_field(8,'Pt4Line7_EmployerName[1]')['name']],'Teacher')
            self.assertEqual(values[pdf_field(9,'Pt4Line8_Occupation[0]')['name']],'Carpenter')
            self.assertEqual(values[pdf_field(4,'Pt1Line18_RecentStreetName[0]')['name']],'Calle Privada 24')
            self.assertIn('Occupation: Electrician',str(notes))
            self.assertIn(((14,9,22),'I was detained on entry.'),notes)
            self.assertEqual(managed.answers(case)['work1_occupation'],'Maestro')
        page=BeautifulSoup(self.web.get('/cases/21/review').data,'html.parser')
        self.assertEqual(page.select_one(f'[name="translation_{self.q("work1_occupation")}"]').get('value'),'Teacher')
        self.assertIn('Maestro',page.get_text())
        editor_data=json.loads(page.select_one('#pdf-editor-data').string)
        foreign=next(q for q in managed.schema()['questions'] if q['key']=='foreign_street')
        self.assertEqual(next(f['value'] for f in editor_data['fields'] if f['name']==foreign['fields'][0]),'Calle Privada 24')

    def test_manual_review_preserves_original_and_missing_or_stale_english_blocks_generation(self):
        self.choose('decline')
        self.put({'work_count':'1','work1_occupation':'Maestro','caa_basis':'Cuban native or citizen'})
        qid=self.q('work1_occupation')
        with patch('managed_i485.render_pdf',return_value=(ASSETS/'i485-caa-20260918.pdf').read_bytes()):
            response=self.web.post('/cases/21/generate',data={'review_confirmed':'yes'})
        self.assertEqual(response.status_code,400)
        self.assertIn(b'English drafts are missing',response.data)
        response=self.web.post('/cases/21/review',data={f'translation_{qid}':'Reviewed teacher',
            f'translation_source_{qid}':translation.digest('Maestro'),f'question_{qid}':'FORGED SOURCE'})
        self.assertEqual(response.status_code,302)
        with self.app.app_context():
            case=db.session.get(Case,21)
            self.assertEqual(managed.answers(case)['work1_occupation'],'Maestro')
            values,_=managed.pdf_values(case)
            self.assertEqual(values[pdf_field(8,'Pt4Line7_EmployerName[1]')['name']],'Reviewed teacher')
        self.put({'work1_occupation':'Mecanico'})
        response=self.web.post('/cases/21/review',data={f'translation_{qid}':'STALE',
            f'translation_source_{qid}':translation.digest('Maestro')})
        self.assertEqual(response.status_code,409)
        with self.app.app_context():
            self.assertTrue(translation.missing(db.session.get(Case,21),managed.questions(db.session.get(Case,21))))


if __name__=='__main__':
    unittest.main()
