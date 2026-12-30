from io import BytesIO
import unittest

from pypdf import PdfReader
from bs4 import BeautifulSoup

from test_managed_forms import ManagedFormsTest
from models import Case,CaseAnswer,CaseQuestion,FormTemplate,db
import managed_i485 as managed
from managed_i485_content import CODE,LABEL,pdf_field,schema


class I485CaaTest(unittest.TestCase):
    def setUp(self):
        base=ManagedFormsTest()
        base.setUp()
        self.addCleanup(base.doCleanups)
        self.app,self.web=base.app,base.web
        self.app.config['MANAGED_TRANSLATION']={}
        with self.app.app_context():
            managed.install()
            db.session.add(Case(id=21,agency_id=1,client_id=1,case_type=CODE))
            db.session.commit()
        self.client=self.app.test_client()
        self.client.post('/login/client',data={'username':'legacy','password':'client-test'})

    def q(self,key):
        with self.app.app_context():
            return CaseQuestion.query.filter_by(case_type=CODE,field_key=key).one().id

    def put(self,values):
        with self.app.app_context():
            records={q.field_key:q.id for q in CaseQuestion.query.filter_by(case_type=CODE)}
            for key,value in values.items():
                row=CaseAnswer.query.filter_by(case_id=21,question_id=records[key]).first() or CaseAnswer(case_id=21,question_id=records[key])
                row.answer_text=value
                db.session.add(row)
            db.session.commit()

    def test_install_retirement_preserves_cases_and_only_two_active_choices(self):
        with self.app.app_context():
            db.session.add(FormTemplate(code='TEST-OLD',name='Old questionnaire'))
            db.session.commit()
            before=Case.query.count()
            managed.install(retire_others=True)
            managed.install(retire_others=True)
            self.assertEqual({t.code for t in FormTemplate.query.filter_by(is_active=True)}, {CODE,'I-589-20260728'})
            self.assertIsNotNone(FormTemplate.query.filter_by(code='TEST-OLD').first())
            self.assertEqual(Case.query.count(),before)
            self.assertEqual(FormTemplate.query.filter_by(code=CODE).one().label,LABEL)

    def test_bilingual_grouped_client_ui_and_conditions(self):
        response=self.client.get('/client/cases/21/questionnaire?q=identity')
        self.assertEqual(response.status_code,200)
        self.assertIn('Apellidos'.encode(),response.data)
        self.assertIn(b'managed-client-sidebar',response.data)
        self.put({'children_count':'3','address_count':'3','work_count':'2','marital_status':'Single, never married'})
        with self.app.app_context():
            case=db.session.get(Case,21)
            groups=managed.client_groups(case)
            self.assertNotIn('spouse',[g['key'] for g in groups])
            active=managed.questions(case)
            self.assertIn('child3_first',[q['key'] for q in active])
            self.assertNotIn('child4_first',[q['key'] for q in active])
            self.assertEqual(len({q.get('block') for q in active if q['group']=='addresses'}),3)
        self.put({'marital_status':'Married'})
        with self.app.app_context():
            self.assertIn('spouse',[g['key'] for g in managed.client_groups(db.session.get(Case,21))])

    def test_client_validation_server_scoping_and_staff_only_defaults(self):
        result=self.client.post('/client/cases/21/questionnaire?q=identity',data={f'question_{self.q("alien")}':'A123456789','action':'exit'})
        self.assertEqual(result.status_code,400)
        staff=managed.staff_specs()[0]['key']
        self.client.post('/client/cases/21/questionnaire?q=identity',data={f'question_{self.q(staff)}':'Yes','action':'exit'})
        with self.app.app_context():
            self.assertNotIn(staff,managed.answers(db.session.get(Case,21)))
        self.assertIn(self.client.get('/cases/21/review').status_code,(302,403))

    def test_total_address_count_includes_current_and_preserves_legacy_answers(self):
        self.put({'address_count':'3','address3_street':'SAVED THIRD ADDRESS'})
        with self.app.app_context():
            case=db.session.get(Case,21)
            self.assertEqual(managed.answers(case)['address_total_count'],'4')
            self.assertIn('address3_street',[q['key'] for q in managed.questions(case)])
        self.put({'address_total_count':'3'})
        with self.app.app_context():
            case=db.session.get(Case,21)
            self.assertEqual(managed.answers(case)['address_count'],'2')
            self.assertIn('address2_street',[q['key'] for q in managed.questions(case)])
            self.assertNotIn('address3_street',[q['key'] for q in managed.questions(case)])
            self.assertEqual(managed.answers(case)['address3_street'],'SAVED THIRD ADDRESS')
        self.put({'address_total_count':'1'})
        with self.app.app_context():
            case=db.session.get(Case,21)
            self.assertNotIn('addresses',[g['key'] for g in managed.client_groups(case)])
            values,_=managed.pdf_values(case)
            self.assertEqual(values[pdf_field(4,'Pt1Line18_last5yrs_YN[0]')['name']],'/Y')

    def test_most_recent_foreign_address_is_asked_without_one_year_gate(self):
        self.put({'has_foreign_address':'Yes','foreign_street':'RETAINED OLD ADDRESS'})
        response=self.client.get('/client/cases/21/questionnaire?q=history_count')
        self.assertNotIn(f'question_{self.q("has_foreign_address")}'.encode(),response.data)
        with self.app.app_context():
            case=db.session.get(Case,21)
            self.assertEqual(managed.answers(case)['has_foreign_address'],'No')
            self.assertIn('last_foreign',[g['key'] for g in managed.client_groups(case)])
            values,_=managed.pdf_values(case)
            self.assertEqual(values[pdf_field(4,'Pt1Line18_RecentStreetName[0]')['name']],'RETAINED OLD ADDRESS')
            record=CaseQuestion.query.filter_by(case_type=CODE,field_key='has_foreign_address').one()
            self.assertFalse(record.client_visible)
            self.assertEqual(CaseAnswer.query.filter_by(case_id=21,question_id=record.id).one().answer_text,'Yes')
        response=self.client.get('/client/cases/21/questionnaire?q=last_foreign')
        self.assertIn('¿Cuál fue su dirección más reciente fuera de Estados Unidos?'.encode(),response.data)

    def test_requested_pdf_defaults_marriage_total_and_answer_only_continuations(self):
        self.put({'marriages':'4','married_more_than_once':'Yes','ex1_first':'LATEST EX',
                  'work_count':'2','work2_employer':'EXAMPLE COMPANY','work2_occupation':'Teacher',
                  'entry_type':'Other / unsure','entry_details':'This is only the answer.'})
        with self.app.app_context():
            case=db.session.get(Case,21)
            values,notes=managed.pdf_values(case)
            for stem in ('Pt2Line4_CB','Pt2Line5_CB'):
                for choice in managed.button_choices(7,stem):
                    self.assertEqual(values[choice['field']],'/N' if choice['value']=='No' else '/Off')
            for choice in managed.button_choices(8,'Pt3Line1_CB',{f'/{n}':(str(n),str(n)) for n in range(6)}):
                self.assertEqual(values[choice['field']],'/4' if choice['state']=='/4' else '/Off')
            self.assertEqual(values[pdf_field(10,'Pt6Line3_TimesMarried[0]')['name']],'4')
            self.assertIn('ex1_first',[q['key'] for q in managed.questions(case)])
            self.assertFalse(any(q['key'].startswith('ex2_') for q in managed.questions(case)))
            self.assertIn(((2,1,11),'This is only the answer.'),notes)
            continuation='\n'.join(text for _,text in notes)
            self.assertIn('Company Name: EXAMPLE COMPANY',continuation)
            self.assertIn('Occupation: Teacher',continuation)
            self.assertNotIn('if you work for yourself',continuation)
            self.assertNotIn('Describe your entry',continuation)
        response=self.client.get('/client/cases/21/questionnaire?q=marital')
        self.assertIn('¿Cuántas veces en total usted se ha casado legalmente?'.encode(),response.data)

    def test_address_history_unit_input_is_consistent_and_saved_type_is_preserved(self):
        self.put({'address_total_count':'3','address1_unit':'2','address1_unit_type':'Apartment'})
        page=BeautifulSoup(self.client.get('/client/cases/21/questionnaire?q=addresses').data,'html.parser')
        self.assertIsNone(page.select_one('[data-key="address1_unit_type"]'))
        for row in (1,2):
            self.assertIsNotNone(page.select_one(f'[data-key="address{row}_unit"]'))
        with self.app.app_context():
            case=db.session.get(Case,21)
            specs=managed.questions(case,staff=True)
            self.assertIn('address1_unit_type',[q['key'] for q in specs])
            self.assertNotIn('address1_unit_type',[q['key'] for q in managed.questions(case)])
            values,_=managed.pdf_values(case)
            self.assertEqual(values[pdf_field(4,'Pt1Line18_PriorAddress_Unit[0]')['name']],'/APT')
            self.assertEqual(values[pdf_field(4,'Pt1Line18_PriorAddress_Number[0]')['name']],'2')
        self.put({'address_total_count':'1'})
        with self.app.app_context():
            values,_=managed.pdf_values(db.session.get(Case,21))
            self.assertNotIn(pdf_field(4,'Pt1Line18_PriorAddress_Unit[0]')['name'],values)

    def test_biographic_race_selector_and_compact_height_preserve_pdf_mapping(self):
        self.put({'race_WH':'Yes'})
        page=BeautifulSoup(self.client.get('/client/cases/21/questionnaire?q=biographic').data,'html.parser')
        race=page.select_one('select[data-key="race"]')
        self.assertIsNotNone(race)
        self.assertEqual(len(race.select('option')),6)
        self.assertEqual(race.select_one('option[selected]').get('value'),'White')
        self.assertFalse(page.select('[data-key^="race_"]'))
        height=page.select_one('.i485-height[role="group"]')
        self.assertEqual(height.select_one('#i485-height-heading').get('data-question-es'),'Estatura (en pies)')
        self.assertEqual([i.get('data-key') for i in height.select('input')],['height_ft','height_in'])
        self.assertEqual(len(page.select('[data-key="height_in"]')),1)
        self.put({'race_BL':'Yes'})
        with self.app.app_context():
            case=db.session.get(Case,21)
            values,_=managed.pdf_values(case)
            choices=next(q for q in schema()['questions'] if q['key']=='race')['choices']
            self.assertEqual({c['state'] for c in choices if values[c['field']]!='/Off'},{'/WH','/BL'})
        with self.app.app_context():
            group=next(g for g in managed.client_groups(db.session.get(Case,21)) if g['key']=='biographic')
        data={f"question_{q['id']}":q['choices'][0]['value'] if q['choices'] else '1' for q in group['questions']}
        data.update({f'question_{self.q("race")}':'Asian',f'question_{self.q("height_ft")}':'5',
                     f'question_{self.q("height_in")}':'6','action':'next'})
        response=self.client.post('/client/cases/21/questionnaire?q=biographic',data=data)
        self.assertEqual(response.status_code,302)
        with self.app.app_context():
            case=db.session.get(Case,21)
            values,_=managed.pdf_values(case)
            self.assertEqual({c['state'] for c in choices if values[c['field']]!='/Off'},{'/AS'})
            self.assertEqual(values[pdf_field(13,'Pt7Line3_HeightFeet[0]')['name']],'5')
            self.assertEqual(values[pdf_field(13,'Pt7Line3_HeightInches[0]')['name']],'6')
            self.assertEqual(managed.answers(case)['race_WH'],'Yes')

    def test_followups_do_not_request_available_documents(self):
        self.put({'visa_denied':'Yes','court':'Yes','detained':'Yes','crime':'Yes'})
        response=self.client.get('/client/cases/21/questionnaire?q=screening')
        self.assertEqual(response.status_code,200)
        self.assertNotIn('documentos disponibles'.encode(),response.data)
        self.assertNotIn(b'available records',response.data)
        for spec in schema()['questions']:
            self.assertNotIn('documentos disponibles',spec['es'].lower())
            self.assertNotIn('available records',spec['en'].lower())

    def test_detention_question_covers_all_locations_with_immigration_and_asylum_examples(self):
        response=self.client.get('/client/cases/21/questionnaire?q=screening')
        self.assertEqual(response.status_code,200)
        self.assertIn('¿Ha sido arrestado, citado, acusado o detenido en algún lugar? (Esto incluye al entrar a Estados Unidos por inmigración o en su país por motivos relacionados con lo que puso en su solicitud de asilo).'.encode(),response.data)
        self.assertIn(b'Have you ever been arrested, cited, charged or detained anywhere?',response.data)
        self.assertNotIn('¿En su solicitud de asilo, usted dijo que había sido detenido alguna vez?'.encode(),response.data)

    def test_asylum_followup_requests_filing_date_and_case_number(self):
        self.put({'relief':'Yes','relief_details':'Filed 01/02/2025, case SAMPLE-123.'})
        page=BeautifulSoup(self.client.get('/client/cases/21/questionnaire?q=screening').data,'html.parser')
        field=page.select_one('[data-key="relief_details"]')
        label=page.select_one(f'label[for="{field.get("id")}"]')
        self.assertEqual(label.get('data-question-es'),'Mencione la fecha en que sometió el asilo y el número de caso.')
        specs={q['key']:q for q in schema()['questions']}
        self.assertIn('Explain what happened',specs['detained_details']['en'])
        with self.app.app_context():
            case=db.session.get(Case,21)
            _,notes=managed.pdf_values(case)
            self.assertIn('Filed 01/02/2025, case SAMPLE-123.',str(notes))
        self.put({'relief':'No'})
        with self.app.app_context():
            self.assertNotIn('relief_details',[q['key'] for q in managed.questions(db.session.get(Case,21))])

    def test_organization_question_mentions_military_service(self):
        response=self.client.get('/client/cases/21/questionnaire?q=organizations')
        self.assertEqual(response.status_code,200)
        self.assertIn('(incluyendo servicio militar)'.encode(),response.data)
        self.assertIn(b'(including military service)',response.data)

    def test_brown_eyes_display_as_pardos_without_changing_saved_value(self):
        self.put({'eyes':'Brown'})
        page=BeautifulSoup(self.client.get('/client/cases/21/questionnaire?q=biographic').data,'html.parser')
        option=page.select_one('[data-key="eyes"] option[value="Brown"]')
        self.assertEqual(option.get('data-question-es'),'Pardos')
        self.assertTrue(option.has_attr('selected'))
        with self.app.app_context():
            values,_=managed.pdf_values(db.session.get(Case,21))
            choice=next(c for q in schema()['questions'] if q['key']=='eyes' for c in q['choices'] if c['value']=='Brown')
            self.assertEqual(values[choice['field']],'/BN')

    def test_biographic_section_title_refers_to_applicant(self):
        response=self.client.get('/client/cases/21/questionnaire?q=biographic')
        self.assertEqual(response.status_code,200)
        self.assertIn('Información biográfica sobre usted'.encode(),response.data)
        self.assertIn(b'Biographic information about you',response.data)

    def test_child_i485_question_mentions_stepchildren_in_every_block(self):
        self.put({'children_count':'3'})
        response=self.client.get('/client/cases/21/questionnaire?q=children')
        self.assertEqual(response.status_code,200)
        self.assertIn('¿Este hijo/hijastro solicita un I-485?'.encode(),response.data)
        self.assertNotIn('¿Este hijo solicita con un I-485 separado?'.encode(),response.data)
        specs=[q for q in schema()['questions'] if q['key'].startswith('child') and q['key'].endswith('_apply')]
        self.assertEqual(len(specs),15)
        for spec in specs:
            self.assertEqual(spec['es'],'¿Este hijo/hijastro solicita un I-485?')
            self.assertEqual(spec['en'],'Is this child/stepchild applying for an I-485?')

    def test_previous_marriage_is_yes_no_and_only_one_ex_spouse_is_used(self):
        page=BeautifulSoup(self.client.get('/client/cases/21/questionnaire?q=prior_marriages').data,'html.parser')
        gate=page.select_one('[data-key="married_more_than_once"]')
        self.assertEqual(gate.name,'select')
        self.assertEqual([o.get('value') for o in gate.select('option')],['','Yes','No'])
        self.assertIn('¿Se ha casado más de una vez?',str(page))
        self.assertIsNone(page.select_one('[data-key="prior_marriage_count"]'))
        self.assertIsNone(page.select_one('[data-key="ex2_first"]'))
        self.put({'prior_marriage_count':'3','ex1_first':'SAVED EX SPOUSE'})
        with self.app.app_context():
            db.session.add(CaseQuestion(case_type=CODE,field_key='ex2_first',prompt='Legacy second former spouse'))
            db.session.commit()
        self.put({'ex2_first':'RETAINED OLDER SPOUSE'})
        with self.app.app_context():
            case=db.session.get(Case,21)
            self.assertEqual(managed.answers(case)['married_more_than_once'],'Yes')
            self.assertIn('ex1_first',[q['key'] for q in managed.questions(case)])
            self.assertNotIn('ex2_first',[q['key'] for q in managed.questions(case,staff=True)])
            pdf,notes=managed.pdf_values(case)
            self.assertEqual(pdf[pdf_field(11,'Pt6Line12_GivenName[0]')['name']],'SAVED EX SPOUSE')
            self.assertNotIn('RETAINED OLDER SPOUSE',str(notes))
        response=self.client.post('/client/cases/21/questionnaire?q=prior_marriages',data={
            f'question_{self.q("married_more_than_once")}':'No','action':'next'})
        self.assertEqual(response.status_code,302)
        with self.app.app_context():
            case=db.session.get(Case,21)
            self.assertEqual(managed.answers(case)['ex2_first'],'RETAINED OLDER SPOUSE')
            self.assertNotIn('ex1_first',[q['key'] for q in managed.questions(case)])
            pdf,_=managed.pdf_values(case)
            self.assertNotIn(pdf_field(11,'Pt6Line12_GivenName[0]')['name'],pdf)
        self.put({'married_more_than_once':'Yes'})
        response=self.client.post('/client/cases/21/questionnaire?q=prior_marriages',data={'action':'next'})
        self.assertEqual(response.status_code,400)
        self.assertIn(f'#answer-{self.q("ex1_last")}'.encode(),response.data)

    def test_spouse_section_saves_distinct_countries_without_duplicate_answers(self):
        self.put({'marital_status':'Married','spouse_country':'USA'})
        with self.app.app_context():
            specs=schema()['questions']
            self.assertEqual(len({q['key'] for q in specs}),len(specs))
            group=next(g for g in managed.client_groups(db.session.get(Case,21)) if g['key']=='spouse')
            self.assertEqual(len({q['id'] for q in group['questions']}),len(group['questions']))
        data={f"question_{q['id']}":'' if q.get('optional') else q['choices'][0]['value'] if q['choices'] else 'X' for q in group['questions']}
        for q in group['questions']:
            if q.get('format')=='date':
                data[f"question_{q['id']}"]='01/01/2020'
        for key,value in {'spouse_birth_country':'Venezuela','spouse_country':'USA','spouse_state':'FL',
                          'spouse_zip':'33130','spouse_first':'SAMPLE','spouse_last':'TEST'}.items():
            data[f'question_{self.q(key)}']=value
        data['action']='next'
        page=BeautifulSoup(self.client.get('/client/cases/21/questionnaire?q=spouse').data,'html.parser')
        ids=[field.get('id') for field in page.select('[data-key]')]
        self.assertEqual(len(ids),len(set(ids)))
        for _ in range(2):
            response=self.client.post('/client/cases/21/questionnaire?q=spouse',data=data)
            self.assertEqual(response.status_code,302,BeautifulSoup(response.data,'html.parser').select_one('[role="alert"]'))
        with self.app.app_context():
            case=db.session.get(Case,21)
            values=managed.answers(case)
            self.assertEqual(values['spouse_birth_country'],'Venezuela')
            self.assertEqual(values['spouse_country'],'USA')
            self.assertEqual(CaseAnswer.query.filter_by(case_id=21,question_id=self.q('spouse_country')).count(),1)
            pdf,_=managed.pdf_values(case)
            self.assertEqual(pdf[pdf_field(10,'Pt6Line7_Country[0]')['name']],'Venezuela')
            self.assertEqual(pdf[pdf_field(10,'P6Line8_Country[0]')['name']],'USA')

    def test_spouse_i485_question_uses_simplified_wording(self):
        self.put({'marital_status':'Married'})
        response=self.client.get('/client/cases/21/questionnaire?q=spouse')
        self.assertEqual(response.status_code,200)
        self.assertIn('¿Su cónyuge también solicita un I-485?'.encode(),response.data)
        self.assertNotIn('¿Su cónyuge también solicita con un I-485 separado?'.encode(),response.data)

    def test_parent_headings_name_mother_and_father_and_preserve_pdf_fields(self):
        self.put({'parent1_first':'SAMPLE MOTHER','parent2_first':'SAMPLE FATHER'})
        page=BeautifulSoup(self.client.get('/client/cases/21/questionnaire?q=parents').data,'html.parser')
        headings=[h.get('data-question-es') for h in page.select('.i485-block-title')]
        self.assertEqual(headings,['Su madre','Su madre - Otro nombre de nacimiento si es diferente del actual.',
                                  'Su padre','Su padre - Otro nombre de nacimiento si es diferente del actual.'])
        self.assertNotIn('Progenitor',str(page))
        with self.app.app_context():
            values,_=managed.pdf_values(db.session.get(Case,21))
            self.assertEqual(values[pdf_field(9,'Pt5Line1_GivenName[0]')['name']],'SAMPLE MOTHER')
            self.assertEqual(values[pdf_field(10,'Pt5Line6_GivenName[0]')['name']],'SAMPLE FATHER')

    def test_foreign_postal_codes_are_optional_and_missing_fields_are_specific(self):
        self.put({'has_foreign_work':'Yes'})
        with self.app.app_context():
            case=db.session.get(Case,21)
            group=next(g for g in managed.client_groups(case) if g['key']=='foreign_work')
        data={f"question_{q['id']}":'' if q.get('optional') else 'Example' for q in group['questions']}
        data.update({f'question_{self.q("foreign_work_country")}':'Cuba',
                     f'question_{self.q("foreign_work_from")}':'05/03/2021',
                     f'question_{self.q("foreign_work_to")}':'06/04/2022',
                     f'question_{self.q("foreign_work_zip")}':'', 'action':'next'})
        response=self.client.post('/client/cases/21/questionnaire?q=foreign_work',data=data)
        self.assertEqual(response.status_code,302,BeautifulSoup(response.data,'html.parser').select_one('[role="alert"]'))
        self.put({'work_count':'2','work1_country':'USA','work2_country':'Cuba'})
        response=self.client.post('/client/cases/21/questionnaire?q=employment',data={'action':'next'})
        self.assertEqual(response.status_code,400)
        page=BeautifulSoup(response.data,'html.parser')
        summary=page.select_one('.i485-missing-summary')
        links={a.get('href') for a in summary.select('a')}
        self.assertIn(f'#answer-{self.q("work1_zip")}',links)
        self.assertNotIn(f'#answer-{self.q("work2_zip")}',links)
        self.assertIn(f'#answer-{self.q("work2_employer")}',links)
        self.assertIn('Trabajo #2',str(summary))
        self.assertIn('Nombre de la compañía',str(summary))
        with self.app.app_context():
            case=db.session.get(Case,21)
            specs={q['key']:q for q in schema()['questions']}
            for key in ('foreign_zip','foreign_work_zip','address1_zip','work1_zip'):
                prefix=key.removesuffix('_zip')
                self.assertFalse(managed.client_required(specs[key],{prefix+'_country':'Cuba'}))
            self.assertTrue(managed.client_required(specs['address1_zip'],{'address1_country':'United States'}))
            self.assertTrue(managed.client_required(specs['address1_zip'],{'address1_country':'Estados Unidos de América'}))
        response=self.client.post('/client/cases/21/questionnaire?q=complete',data={'action':'submit'})
        self.assertEqual(response.status_code,400)
        self.assertIn(f'q=identity#answer-{self.q("name_first")}'.encode(),response.data)

    def test_employment_blocks_use_job_labels_and_hide_extra_client_questions(self):
        self.put({'work_count':'3','has_foreign_work':'Yes','work1_unit_type':'Apartment','work1_support':'SAVED SUPPORT'})
        for group in ('employment','foreign_work'):
            page=BeautifulSoup(self.client.get(f'/client/cases/21/questionnaire?q={group}').data,'html.parser')
            self.assertFalse(page.select('[data-key$="_unit_type"], [data-key$="_support"]'))
            self.assertIn('Nombre de la compañía (si trabaja para usted, ponga cuentapropia)',str(page))
            self.assertNotIn('Ocupación / estudios',str(page))
            if group=='employment':
                self.assertEqual([h.get('data-question-es') for h in page.select('.i485-block-title')],[f'Trabajo #{n}' for n in range(1,16)])
            else:
                self.assertIn('Último empleo fuera de Estados Unidos',str(page))
                self.assertIn('Most recent job outside the United States',page.get_text())
        with self.app.app_context():
            case=db.session.get(Case,21)
            staff={q['key']:q for q in managed.questions(case,staff=True)}
            self.assertEqual(staff['work1_support']['value'],'SAVED SUPPORT')
            values,_=managed.pdf_values(case)
            self.assertEqual(values[pdf_field(9,'P4Line7_Unit[0]')['name']],'/APT')

    def test_employment_count_prompts_use_requested_wording(self):
        response=self.client.get('/client/cases/21/questionnaire?q=employment_count')
        self.assertEqual(response.status_code,200)
        self.assertIn('¿Cuántos empleos ha tenido en total en los últimos cinco años?'.encode(),response.data)
        self.assertIn('¿Antes de venir a Estados Unidos, usted trabajaba? (Incluyendo cuentapropias)'.encode(),response.data)
        specs={q['key']:q for q in schema()['questions']}
        self.assertEqual(specs['work_count']['en'],'How many jobs have you had in total in the past five years?')
        self.assertEqual(specs['has_foreign_work']['en'],'Before coming to the United States, did you work? (Including self-employment)')

    def test_caa_category_is_staff_only_and_caa_box_is_always_selected(self):
        page=BeautifulSoup(self.client.get('/client/cases/21/questionnaire?q=caa').data,'html.parser')
        self.assertIsNone(page.select_one('[data-key="caa_basis"]'))
        with self.app.app_context():
            case=db.session.get(Case,21)
            self.assertNotIn('caa_basis',[q['key'] for q in managed.questions(case)])
            self.assertIn('caa_basis',[q['key'] for q in managed.questions(case,staff=True)])
            self.assertFalse(CaseQuestion.query.filter_by(case_type=CODE,field_key='caa_basis').one().client_visible)
            values,_=managed.pdf_values(case)
            self.assertEqual(values[pdf_field(7,'Pt2Line3f_CB[0]')['name']],'/3f0')
        self.put({'caa_basis':'Spouse of qualifying Cuban applicant','principal_first':'SAVED PRINCIPAL'})
        with self.app.app_context():
            case=db.session.get(Case,21)
            self.assertEqual(managed.answers(case)['caa_basis'],'Spouse of qualifying Cuban applicant')
            self.assertIn('principal_first',[q['key'] for q in managed.questions(case,staff=True)])
            values,_=managed.pdf_values(case)
            self.assertEqual(values[pdf_field(5,'Pt2Line2_GivenName[0]')['name']],'SAVED PRINCIPAL')

    def test_pdf_caa_alignment_explanations_overflow_and_no_example_data(self):
        self.put({'name_first':'SAMPLE','name_last':'TEST','alien':'123456789','caa_basis':'Cuban native or citizen',
            'has_ssn':'Yes','ssn':'123456789','weight':'150','detained':'Yes','detained_details':'Fictional detention details. '*100,
            'crime':'No','children_count':'3','child3_first':'THIRD','child3_last':'SAMPLE','child3_dob':'01/01/2020',
            'marital_status':'Single, never married','spouse_first':'MUST NOT APPEAR'})
        with self.app.app_context():
            data=managed.render_pdf(db.session.get(Case,21))
        pdf=PdfReader(BytesIO(data))
        self.assertGreater(len(pdf.pages),24)
        fields=pdf.get_fields()
        self.assertNotIn('/XFA',pdf.root_object['/AcroForm'])
        original=PdfReader(managed.ASSETS/'i485-caa-20260918.pdf')
        for before,after in zip(original.pages,pdf.pages):
            expected=[r.get_object()['/AP']['/N'].get_object().get_data() for r in before.get('/Annots',[]) if 'BarCode' in r.get_object().get('/T','')]
            actual=[r.get_object()['/AP']['/N'].get_object().get_data() for r in after.get('/Annots',[]) if 'BarCode' in r.get_object().get('/T','')]
            self.assertEqual(actual,expected)
        self.assertEqual(fields[pdf_field(7,'Pt2Line3f_CB[0]')['name']]['/V'],'/3f0')
        self.assertEqual(fields[pdf_field(4,'Pt1Line19_SSN[0]')['name']]['/V'],'123456789')
        self.assertEqual(fields[pdf_field(14,'Pt8Line22_YesNo[0]')['name']]['/V'],'/Y')
        self.assertIn(fields[pdf_field(10,'Pt6Line4_GivenName[0]')['name']].get('/V'),('',None))
        import fitz
        with fitz.open(stream=data,filetype='pdf') as document:
            text='\n'.join(p.get_text() for p in document)
            self.assertIn('Fictional detention',text)
            self.assertIn('THIRD',text)
            self.assertNotIn('Brayan',text)
            self.assertNotIn('MUST NOT APPEAR',text)
            widget=next(w for w in document[0].widgets() if 'AlienNumber' in w.field_name)
            chars=[c for b in document[0].get_text('rawdict')['blocks'] if b['type']==0 for line in b['lines'] for span in line['spans'] for c in span['chars'] if c['c'].isdigit() and widget.rect.contains(fitz.Point((c['bbox'][0]+c['bbox'][2])/2,(c['bbox'][1]+c['bbox'][3])/2))]
            self.assertEqual(len(chars),9)
            for index,char in enumerate(chars):
                self.assertAlmostEqual((char['bbox'][0]+char['bbox'][2])/2,widget.rect.x0+(index+.5)*widget.rect.width/9,places=2)

    def test_generate_requires_agency_confirmation_and_positive_details(self):
        self.put({'caa_basis':'Cuban native or citizen','detained':'Yes'})
        self.assertEqual(self.web.post('/cases/21/generate').status_code,400)
        self.assertEqual(self.web.post('/cases/21/generate',data={'review_confirmed':'yes'}).status_code,400)
        self.put({'detained_details':'Fictional explanation.'})
        result=self.web.post('/cases/21/generate',data={'review_confirmed':'yes'})
        self.assertEqual(result.status_code,200)
        self.assertEqual(result.mimetype,'application/pdf')
        self.assertEqual(self.web.get('/cases/21/review/filled-page/1.png').status_code,200)


if __name__=='__main__':
    unittest.main()
