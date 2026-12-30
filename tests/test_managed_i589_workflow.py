import unittest
from io import BytesIO

from bs4 import BeautifulSoup
from pypdf import PdfReader

import test_managed_forms as managed_fixtures
from managed_forms import (CODE, client_steps, pdf_questions, questions_and_answers,
                           render_pdf, workflow_question, workflow_values)
from models import Case, CaseAnswer, CaseQuestion, db


class WorkflowTest(unittest.TestCase):
    def setUp(self):
        fixture = managed_fixtures.ManagedFormsTest()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        self.app, self.agency = fixture.app, fixture.web
        self.client = self.app.test_client()
        self.client.post('/login/client', data={'username': 'legacy', 'password': 'client-test'})

    def set_answers(self, values, workflow=None):
        import json
        with self.app.app_context():
            for number, value in values.items():
                q = CaseQuestion.query.filter_by(case_type=CODE, field_key=f'i589_{number:03}').one()
                answer = CaseAnswer.query.filter_by(case_id=20, question_id=q.id).first() or CaseAnswer(case_id=20, question_id=q.id)
                answer.answer_text = value
                db.session.add(answer)
            if workflow is not None:
                q = workflow_question(create=True)
                answer = CaseAnswer.query.filter_by(case_id=20, question_id=q.id).first() or CaseAnswer(case_id=20, question_id=q.id)
                answer.answer_text = json.dumps(workflow)
                db.session.add(answer)
            db.session.commit()

    def steps(self):
        with self.app.app_context():
            case = db.session.get(Case, 20)
            return client_steps(questions_and_answers(case, client=True), workflow_values(case))

    def test_marital_status_changes_visibility_and_masks_but_preserves_spouse(self):
        self.set_answers({25: 'Married', 64: 'SPOUSE', 73: 'No (Specify location)', 74: 'Cuba', 75: 'STALE ENTRY'})
        keys = {q['key'] for q in self.steps()}
        self.assertIn('i589_064', keys)
        self.assertIn('i589_074', keys)
        self.assertNotIn('i589_075', keys)
        with self.app.app_context():
            q = next(q for q in questions_and_answers(db.session.get(Case, 20)) if q['key'] == 'i589_025')
        response = self.client.post('/client/cases/20/questionnaire?q=i589_025', data={f'question_{q["id"]}': 'Single', 'action': 'next'})
        self.assertEqual(response.status_code, 302)
        self.assertFalse(any(q['key'] == 'i589_064' for q in self.steps()))
        with self.app.app_context():
            case = db.session.get(Case, 20)
            spec = next(q for q in questions_and_answers(case) if q['key'] == 'i589_064')
            self.assertEqual(spec['value'], 'SPOUSE')
            self.assertEqual(PdfReader(BytesIO(render_pdf(case))).get_fields()[spec['fields'][0]].get('/V', ''), '')
        stale = self.client.post('/client/cases/20/questionnaire?q=i589_064', data={f'question_{spec["id"]}': 'FORGED', 'action': 'next'})
        self.assertEqual(stale.status_code, 302)
        self.set_answers({25: 'Married'})
        self.assertEqual(next(q['value'] for q in self.steps() if q['key'] == 'i589_064'), 'SPOUSE')

    def test_three_children_have_exact_rows_and_location_branches(self):
        self.set_answers({86: 'I have children', 87: '3', 93: 'CHILDONE', 117: 'CHILDTWO', 141: 'CHILDTHREE',
                          100: 'No (Specify location)', 124: 'Yes (Complete Blocks 14 to 21)', 148: 'No (Specify location)'})
        steps = self.steps()
        group = next(q for q in steps if q['kind'] == 'children')
        self.assertEqual(len(group['blocks']),3)
        keys = {q['key'] for step in steps for q in step.get('components',[step]) if q.get('visible',True)}
        self.assertTrue({'i589_093', 'i589_117', 'i589_141', 'i589_101', 'i589_126'} <= keys)
        self.assertFalse({'i589_165', 'i589_342', 'i589_364', 'i589_102', 'i589_125'} & keys)
        with self.app.app_context():
            case = db.session.get(Case, 20)
            fields = PdfReader(BytesIO(render_pdf(case))).get_fields()
            for number, value in ((93, 'CHILDONE'), (117, 'CHILDTWO'), (141, 'CHILDTHREE')):
                spec = next(q for q in questions_and_answers(case) if q['key'] == f'i589_{number:03}')
                self.assertEqual(fields[spec['fields'][0]]['/V'], value)
        self.set_answers({86: 'I do not have any children. (Skip to Part. A. 3., Information about your background.)'})
        self.assertFalse(any(q['key'] in {'i589_087', 'i589_093', 'i589_117'} for q in self.steps()))
        with self.app.app_context():
            case = db.session.get(Case, 20)
            values = {q['key']: q['value'] for q in pdf_questions(case)}
            self.assertEqual(values['i589_087'], '0')
            self.assertEqual(values['i589_093'], '')

    def test_child_seven_is_saved_reviewable_and_in_pdf_continuation(self):
        self.set_answers({2: '123456789', 86: 'I have children', 87: '7', 165: 'FOURTHCHILD', 342: 'FIFTHCHILD', 364: 'SIXTHCHILD'})
        group = next(q for q in self.steps() if q['kind'] == 'children')
        self.assertEqual(len(group['blocks']),7)
        target = next(q for q in group['components'] if q['key'] == 'flow_extra_child_7_5')
        response = self.client.post('/client/cases/20/questionnaire?q='+target['key'], data={f'question_{target["id"]}': 'SEVENTHCHILD', 'action': 'exit'})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(next(q['value'] for q in next(q for q in self.steps() if q['kind']=='children')['components'] if q['key']==target['key']), 'SEVENTHCHILD')
        review = self.agency.get('/cases/20/review')
        self.assertIn(b'SEVENTHCHILD', review.data)
        import json
        self.assertGreater(len(json.loads(BeautifulSoup(review.data,'html.parser').select_one('#pdf-editor-data').string)['pages']),12)
        with self.app.app_context():
            case = db.session.get(Case, 20)
            pdf = PdfReader(BytesIO(render_pdf(case)))
            self.assertGreater(len(pdf.pages), 12)
            self.assertIn('SEVENTHCHILD', ''.join(p.extract_text() for p in pdf.pages[12:]))
            raw = {q['key']: q for q in questions_and_answers(case)}
            for number, value in ((165, 'FOURTHCHILD'), (342, 'FIFTHCHILD'), (364, 'SIXTHCHILD')):
                self.assertEqual(pdf.get_fields()[raw[f'i589_{number:03}']['fields'][0]]['/V'], value)
            self.assertEqual(pdf.get_fields()[raw['i589_334']['fields'][0]]['/V'], '123456789')
        self.set_answers({87: '3'})
        self.assertFalse(any(q['key'] == target['key'] for q in self.steps()))
        with self.app.app_context():
            case = db.session.get(Case, 20)
            self.assertEqual(workflow_values(case)['extra_child_7_5'], 'SEVENTHCHILD')
            data = render_pdf(case)
            pdf = PdfReader(BytesIO(data))
            self.assertEqual(len(pdf.pages), 12)
            self.assertNotIn('FOURTHCHILD', ''.join(p.extract_text() for p in pdf.pages))

    def test_entry_count_rebuilds_next_step_and_supports_overflow(self):
        response = self.client.post('/client/cases/20/questionnaire?q=flow_entries', data={'question_flow_entries': '1', 'action': 'next'})
        self.assertIn('q=i589_035', response.location)
        keys = {q['key'] for q in self.steps()}
        self.assertIn('i589_035', keys)
        self.assertNotIn('i589_039', keys)
        self.client.post('/client/cases/20/questionnaire?q=flow_entries', data={'question_flow_entries': '3', 'action': 'exit'})
        self.assertTrue({'i589_035', 'i589_039', 'i589_042'} <= {q['key'] for q in self.steps()})
        invalid = self.client.post('/client/cases/20/questionnaire?q=flow_entries', data={'question_flow_entries': '0', 'action': 'next'})
        self.assertEqual(invalid.status_code, 400)
        self.assertIn(b'data-question-es', invalid.data)
        self.client.post('/client/cases/20/questionnaire?q=flow_entries', data={'question_flow_entries': '4', 'action': 'exit'})
        self.assertIn('flow_extra_entry_4_0', {q['key'] for q in self.steps()})
        self.client.post('/client/cases/20/questionnaire?q=flow_extra_entry_4_1', data={'question_flow_extra_entry_4_1': 'FOURTHPORT', 'action': 'exit'})
        with self.app.app_context():
            pdf = PdfReader(BytesIO(render_pdf(db.session.get(Case, 20))))
            self.assertIn('FOURTHPORT', ''.join(p.extract_text() for p in pdf.pages[12:]))

    def test_yes_no_followups_history_counts_and_deceased_locations(self):
        self.set_answers({288: 'No', 289: 'DORMANT', 290: 'Yes', 291: 'VISIBLE', 294: 'No', 296: 'Yes',
                          297: 'DORMANT TOO', 302: 'No', 303: 'Yes', 315: 'No', 260: 'Yes'},
                         {'schools': '0', 'jobs': '0', 'siblings': '0', 'residences': '1', 'mailing': 'No', 'additional': 'No'})
        keys = {q['key'] for q in self.steps()}
        self.assertTrue({'i589_290', 'i589_302', 'i589_196'} <= keys)
        self.assertFalse({'i589_289', 'i589_296', 'i589_297', 'i589_261', 'i589_226', 'i589_246',
                          'i589_266', 'i589_202', 'i589_016', 'i589_316', 'flow_helpers', 'i589_386'} & keys)
        with self.app.app_context():
            values = {q['key']: q['value'] for q in pdf_questions(db.session.get(Case, 20))}
            self.assertEqual(values['i589_289'], '')
            self.assertEqual(values['i589_291'], 'VISIBLE')
            self.assertEqual(values['i589_297'], '')

    def test_overflow_history_group_and_reduced_progress(self):
        self.set_answers({}, {'residences': '6', 'schools': '5', 'jobs': '4', 'siblings': '5'})
        steps = self.steps()
        self.assertEqual(next(q['prompt_es'] for q in steps if q['key'] == 'flow_residences'),
                         '¿En cuántas direcciones ha vivido durante los últimos 5 años? Incluyendo la actual.')
        history = next(q for q in steps if q['key'] == 'i589_196')
        self.assertEqual(len(history['blocks']), 6)
        address = history['blocks'][5]
        self.assertEqual(len(address['components']), 6)
        schools = next(q for q in steps if q['key'] == 'i589_226')
        self.assertEqual(len(schools['blocks']), 5)
        self.assertEqual(schools['blocks'][4]['components'][0]['key'], 'flow_extra_school_5_0')
        jobs = next(q for q in steps if q['key'] == 'i589_246')
        self.assertEqual(len(jobs['blocks']), 4)
        self.assertEqual(jobs['blocks'][3]['components'][0]['key'], 'flow_extra_job_4_0')
        siblings = next(q for q in steps if q['key'] == 'i589_266')
        self.assertEqual(len(siblings['blocks']), 5)
        self.assertEqual(siblings['blocks'][4]['components'][0]['key'], 'flow_extra_sibling_5_0')
        payload = {f'question_{q["id"]}': value for q, value in zip(address['components'], ['OVERFLOW STREET', 'CITY', 'STATE', 'USA', '01/20', '01/21'])}
        self.assertEqual(self.client.post('/client/cases/20/questionnaire?q='+address['key'], data={**payload, 'action': 'exit'}).status_code, 302)
        page = BeautifulSoup(self.client.get('/client/cases/20/questionnaire?q='+address['key']).data, 'html.parser')
        self.assertEqual(len(page.select('.managed-history-block')), 6)
        self.assertEqual(page.select('.managed-history-block')[-1].select_one('input')['value'], 'OVERFLOW STREET')
        self.set_answers({}, {'residences': '1', 'schools': '0', 'jobs': '0', 'siblings': '0'})
        self.assertLess(len(self.steps()), len(steps))

    def test_agency_helpers_validate_and_hidden_notes_do_not_reappear(self):
        self.set_answers({315: 'Yes (If Yes, list the name and relationship.)'}, {'helpers': '3', 'additional': 'Yes'})
        self.assertIn('i589_386', {q['key'] for q in self.steps()})
        self.assertNotIn('flow_extra_helper_3_0', {q['key'] for q in self.steps()})
        bad = self.agency.post('/cases/20/review', data={'question_flow_entries': '1.5'})
        self.assertEqual(bad.status_code, 400)
        self.assertIn(b'Enter a whole number', bad.data)
        bad = self.client.post('/client/cases/20/questionnaire?q=flow_entries', data={'question_flow_entries': '9' * 5000, 'action': 'next'})
        self.assertEqual(bad.status_code, 400)
        with self.app.app_context():
            self.assertNotIn('entries', workflow_values(db.session.get(Case, 20)))

    def test_conditional_groups_save_hidden_answers_and_alias_old_links(self):
        from managed_i589_workflow import NARRATIVE_GROUPS
        for numbers in NARRATIVE_GROUPS:
            group = next(q for q in self.steps() if q['key'] == f'i589_{numbers[0]:03}')
            self.assertEqual(group['kind'], 'conditional')
            self.assertEqual([q['key'] for q in group['components']], [f'i589_{n:03}' for n in numbers])
            self.assertFalse(group['value'])
        group = next(q for q in self.steps() if q['key'] == 'i589_292')
        parent, detail = group['components']
        self.assertFalse(detail['visible'])
        for decision in ('Yes', 'No', 'Yes'):
            response = self.client.post('/client/cases/20/questionnaire?q=i589_293', data={
                f'question_{parent["id"]}': decision, f'question_{detail["id"]}': 'SAVED EXPLANATION', 'action': 'next'})
            self.assertEqual(response.status_code, 302)
            self.assertIn('q=i589_294', response.location)
            group = next(q for q in self.steps() if q['key'] == 'i589_292')
            self.assertEqual(group['components'][1]['visible'], decision == 'Yes')
            self.assertEqual(group['components'][1]['value'], 'SAVED EXPLANATION')
            self.assertTrue(group['value'])
            with self.app.app_context():
                values = {q['key']: q for q in pdf_questions(db.session.get(Case, 20))}
                self.assertEqual(values['i589_293']['value'], 'SAVED EXPLANATION' if decision == 'Yes' else '')
        page = BeautifulSoup(self.client.get('/client/cases/20/questionnaire?q=i589_293').data, 'html.parser')
        self.assertEqual(len(page.select('.managed-conditional textarea')), 1)
        self.assertIn('Explique las circunstancias', str(page))
        self.set_answers({294: 'No', 296: 'Yes', 302: 'No', 303: 'Yes'})
        groups = {q['key']: q for q in self.steps()}
        self.assertEqual([q['visible'] for q in groups['i589_294']['components']], [True, False, False, False])
        self.assertTrue(groups['i589_302']['components'][-1]['visible'])
        self.set_answers({303: 'No'})
        self.assertFalse(next(q for q in self.steps() if q['key'] == 'i589_302')['components'][-1]['visible'])

    def test_preparation_questions_are_agency_only_even_with_saved_helpers(self):
        self.set_answers({315: 'Yes (If Yes, list the name and relationship.)', 316: 'RELATIVE', 320: 'Yes'}, {'helpers': '3'})
        with self.app.app_context():
            case = db.session.get(Case, 20)
            self.assertFalse(any(315 <= int(q['key'].split('_')[1]) <= 320 for q in questions_and_answers(case, client=True)))
            self.assertEqual(next(q for q in questions_and_answers(case) if q['key'] == 'i589_316')['value'], 'RELATIVE')
        self.assertFalse(any(q.get('workflow_key') == 'helpers' or q.get('repeat_name') == 'helper' for q in self.steps()))

    def test_three_residences_share_one_page_and_keep_separate_pdf_fields(self):
        self.set_answers({}, {'residences': '3'})
        steps = self.steps()
        history = next(q for q in steps if q['key'] == 'i589_196')
        self.assertEqual(history['kind'], 'address_history')
        self.assertEqual(len(history['blocks']), 3)
        self.assertEqual(len(history['components']), 18)
        self.assertFalse({'i589_202', 'i589_208'} & {q['key'] for q in steps})
        page = BeautifulSoup(self.client.get('/client/cases/20/questionnaire?q=i589_202').data, 'html.parser')
        self.assertEqual(len(page.select('.managed-history-block')), 3)
        self.assertIn('nuevamente su dirección actual', page.select_one('.managed-history-block legend')['data-question-es'])
        payload = {}
        for index, block in enumerate(history['blocks'], 1):
            for field, value in zip(block['components'], [f'STREET {index}', f'CITY{index}', 'FL', 'USA', '01/20', '01/21']):
                payload[f'question_{field["id"]}'] = value
        self.assertEqual(self.client.post('/client/cases/20/questionnaire?q=i589_196', data={**payload, 'action': 'exit'}).status_code, 302)
        with self.app.app_context():
            case = db.session.get(Case, 20)
            fields = PdfReader(BytesIO(render_pdf(case))).get_fields()
            for index, block in enumerate(history['blocks'], 1):
                self.assertEqual(fields[block['components'][0]['fields'][0]]['/V'], f'STREET {index}')
            shown = client_steps(questions_and_answers(case, client=True), workflow_values(case))
            self.assertTrue(next(q['value'] for q in shown if q['key'] == 'i589_196'))
        self.client.post('/client/cases/20/questionnaire?q=flow_residences', data={'question_flow_residences': '1', 'action': 'next'})
        page = BeautifulSoup(self.client.get('/client/cases/20/questionnaire?q=i589_196').data, 'html.parser')
        self.assertEqual(len(page.select('.managed-history-block')), 1)
        self.assertEqual(page.select_one('.managed-history-block input')['value'], 'STREET 1')
        with self.app.app_context():
            case = db.session.get(Case, 20)
            raw = next(q for q in questions_and_answers(case) if q['key'] == 'i589_202')
            self.assertEqual(raw['value'], 'STREET 2')
            self.assertEqual(PdfReader(BytesIO(render_pdf(case))).get_fields()[raw['fields'][0]].get('/V', ''), '')

    def test_school_history_uses_one_page_and_preserves_individual_pdf_mappings(self):
        self.set_answers({}, {'schools': '3'})
        schools = next(q for q in self.steps() if q['key'] == 'i589_226')
        self.assertEqual(schools['kind'], 'school_history')
        self.assertEqual(len(schools['blocks']), 3)
        self.assertEqual(len(schools['components']), 15)
        self.assertFalse({'i589_231', 'i589_236'} & {q['key'] for q in self.steps()})
        page = BeautifulSoup(self.client.get('/client/cases/20/questionnaire?q=i589_236').data, 'html.parser')
        self.assertEqual(len(page.select('.managed-school-block')), 3)
        self.assertIn('comenzando por la más reciente', page.select_one('.managed-school-history h2')['data-question-es'])
        payload = {}
        for index, block in enumerate(schools['blocks'], 1):
            for field, value in zip(block['components'], [f'SCHOOL{index}', 'HS', f'{index} Main Street', '01/10', '12/12']):
                payload[f'question_{field["id"]}'] = value
        self.assertEqual(self.client.post('/client/cases/20/questionnaire?q=i589_226', data={**payload, 'action': 'exit'}).status_code, 302)
        with self.app.app_context():
            case = db.session.get(Case, 20)
            fields = PdfReader(BytesIO(render_pdf(case))).get_fields()
            for index, block in enumerate(schools['blocks'], 1):
                self.assertEqual(fields[block['components'][0]['fields'][0]]['/V'], f'SCHOOL{index}')
        self.client.post('/client/cases/20/questionnaire?q=flow_schools', data={'question_flow_schools': '1', 'action': 'next'})
        page = BeautifulSoup(self.client.get('/client/cases/20/questionnaire?q=i589_226').data, 'html.parser')
        self.assertEqual(len(page.select('.managed-school-block')), 1)
        self.assertEqual(page.select_one('.managed-school-block input')['value'], 'SCHOOL1')
        with self.app.app_context():
            case = db.session.get(Case, 20)
            raw = next(q for q in questions_and_answers(case) if q['key'] == 'i589_231')
            self.assertEqual(raw['value'], 'SCHOOL2')
            self.assertEqual(PdfReader(BytesIO(render_pdf(case))).get_fields()[raw['fields'][0]].get('/V', ''), '')

    def test_overflow_schools_share_page_and_zero_schools_skip_it(self):
        self.set_answers({}, {'schools': '5'})
        schools = next(q for q in self.steps() if q['key'] == 'i589_226')
        field = schools['blocks'][4]['components'][0]
        response = self.client.post('/client/cases/20/questionnaire?q='+field['key'], data={f'question_{field["id"]}': 'EXTRASCHOOL', 'action': 'exit'})
        self.assertEqual(response.status_code, 302)
        page = BeautifulSoup(self.client.get('/client/cases/20/questionnaire?q='+field['key']).data, 'html.parser')
        self.assertEqual(len(page.select('.managed-school-block')), 5)
        self.assertEqual(page.select('.managed-school-block')[-1].select_one('input')['value'], 'EXTRASCHOOL')
        with self.app.app_context():
            pdf = PdfReader(BytesIO(render_pdf(db.session.get(Case, 20))))
            self.assertIn('EXTRASCHOOL', ''.join(p.extract_text() for p in pdf.pages[12:]))
        response = self.client.post('/client/cases/20/questionnaire?q=flow_schools', data={'question_flow_schools': '0', 'action': 'next'})
        self.assertIn('q=flow_jobs', response.location)
        self.assertFalse(any(q['kind'] == 'school_history' for q in self.steps()))
        with self.app.app_context():
            case = db.session.get(Case, 20)
            self.assertEqual(workflow_values(case)['extra_school_5_0'], 'EXTRASCHOOL')
            self.assertEqual(len(PdfReader(BytesIO(render_pdf(case))).pages), 12)

    def test_work_history_is_one_page_with_separate_pdf_fields_and_saved_answers(self):
        self.set_answers({}, {'jobs': '3'})
        work = next(q for q in self.steps() if q['key'] == 'i589_246')
        self.assertEqual(work['kind'], 'work_history')
        self.assertEqual(len(work['blocks']), 3)
        self.assertEqual(len(work['components']), 12)
        self.assertFalse({'i589_250', 'i589_254'} & {q['key'] for q in self.steps()})
        page = BeautifulSoup(self.client.get('/client/cases/20/questionnaire?q=i589_254').data, 'html.parser')
        self.assertEqual(len(page.select('.managed-work-block')), 3)
        self.assertIn('actual o más reciente', page.select_one('.managed-work-history h2')['data-question-es'])
        payload = {}
        for index, block in enumerate(work['blocks'], 1):
            for field, value in zip(block['components'], [f'EMPLOYER{index}', 'Clerk', '01/20', '12/20']):
                payload[f'question_{field["id"]}'] = value
        self.assertEqual(self.client.post('/client/cases/20/questionnaire?q=i589_246', data={**payload, 'action': 'exit'}).status_code, 302)
        with self.app.app_context():
            case = db.session.get(Case, 20)
            fields = PdfReader(BytesIO(render_pdf(case))).get_fields()
            for index, block in enumerate(work['blocks'], 1):
                self.assertEqual(fields[block['components'][0]['fields'][0]]['/V'], f'EMPLOYER{index}')
        self.client.post('/client/cases/20/questionnaire?q=flow_jobs', data={'question_flow_jobs': '1', 'action': 'next'})
        page = BeautifulSoup(self.client.get('/client/cases/20/questionnaire?q=i589_246').data, 'html.parser')
        self.assertEqual(len(page.select('.managed-work-block')), 1)
        self.assertEqual(page.select_one('.managed-work-block input')['value'], 'EMPLOYER1')
        with self.app.app_context():
            case = db.session.get(Case, 20)
            raw = next(q for q in questions_and_answers(case) if q['key'] == 'i589_250')
            self.assertEqual(raw['value'], 'EMPLOYER2')
            self.assertEqual(PdfReader(BytesIO(render_pdf(case))).get_fields()[raw['fields'][0]].get('/V', ''), '')

    def test_fourth_workplace_uses_same_page_and_continuation_zero_skips_page(self):
        self.set_answers({}, {'jobs': '4'})
        work = next(q for q in self.steps() if q['key'] == 'i589_246')
        field = work['blocks'][3]['components'][0]
        self.assertEqual(self.client.post('/client/cases/20/questionnaire?q='+field['key'], data={f'question_{field["id"]}': 'EXTRAEMPLOYER', 'action': 'exit'}).status_code, 302)
        page = BeautifulSoup(self.client.get('/client/cases/20/questionnaire?q='+field['key']).data, 'html.parser')
        self.assertEqual(len(page.select('.managed-work-block')), 4)
        self.assertEqual(page.select('.managed-work-block')[-1].select_one('input')['value'], 'EXTRAEMPLOYER')
        with self.app.app_context():
            pdf = PdfReader(BytesIO(render_pdf(db.session.get(Case, 20))))
            self.assertIn('EXTRAEMPLOYER', ''.join(p.extract_text() for p in pdf.pages[12:]))
        response = self.client.post('/client/cases/20/questionnaire?q=flow_jobs', data={'question_flow_jobs': '0', 'action': 'next'})
        self.assertIn('q=i589_258', response.location)
        self.assertFalse(any(q['kind'] == 'work_history' for q in self.steps()))
        with self.app.app_context():
            case = db.session.get(Case, 20)
            self.assertEqual(workflow_values(case)['extra_job_4_0'], 'EXTRAEMPLOYER')
            self.assertEqual(len(PdfReader(BytesIO(render_pdf(case))).pages), 12)

    def test_siblings_share_page_and_keep_deceased_location_out_of_pdf(self):
        self.set_answers({}, {'siblings': '3'})
        siblings = next(q for q in self.steps() if q['key'] == 'i589_266')
        self.assertEqual(siblings['kind'], 'siblings')
        self.assertEqual(len(siblings['blocks']), 3)
        self.assertEqual(len(siblings['components']), 12)
        self.assertFalse({'i589_270', 'i589_274'} & {q['key'] for q in self.steps()})
        payload = {}
        for index, block in enumerate(siblings['blocks'], 1):
            values = [f'SIBLING{index}', 'CUBA', 'Yes' if index == 2 else 'No', 'DORMANT' if index == 2 else 'MIAMI']
            payload.update({f'question_{q["id"]}': value for q, value in zip(block['components'], values)})
        self.assertEqual(self.client.post('/client/cases/20/questionnaire?q=i589_266', data={**payload, 'action': 'exit'}).status_code, 302)
        page = BeautifulSoup(self.client.get('/client/cases/20/questionnaire?q=i589_274').data, 'html.parser')
        self.assertEqual(len(page.select('.managed-sibling-block')), 3)
        self.assertEqual(page.select('.managed-sibling-block')[1].select_one('option[selected]')['value'], 'Yes')
        with self.app.app_context():
            case = db.session.get(Case, 20)
            fields = PdfReader(BytesIO(render_pdf(case))).get_fields()
            for index, block in enumerate(siblings['blocks'], 1):
                self.assertEqual(fields[block['components'][0]['fields'][0]]['/V'], f'SIBLING{index}')
            self.assertEqual(fields[siblings['blocks'][1]['components'][3]['fields'][0]].get('/V', ''), '')
            self.assertEqual(fields[siblings['blocks'][0]['components'][3]['fields'][0]]['/V'], 'MIAMI')
            self.assertEqual(fields[siblings['blocks'][2]['components'][3]['fields'][0]]['/V'], 'MIAMI')
            self.assertTrue(next(q['value'] for q in client_steps(questions_and_answers(case, client=True), workflow_values(case)) if q['key'] == 'i589_266'))
        deceased = siblings['blocks'][2]['components'][2]
        self.assertEqual(deceased['key'], 'i589_277')
        self.client.post('/client/cases/20/questionnaire?q=i589_266', data={f'question_{deceased["id"]}': 'Yes', 'action': 'exit'})
        with self.app.app_context():
            case = db.session.get(Case, 20)
            fields = PdfReader(BytesIO(render_pdf(case))).get_fields()
            self.assertEqual(fields[siblings['blocks'][2]['components'][3]['fields'][0]].get('/V', ''), '')
            self.assertNotEqual(str(fields[next(c['field'] for c in deceased['choices'] if c['label'] == 'Yes')]['/V']), '/Off')
        self.client.post('/client/cases/20/questionnaire?q=flow_siblings', data={'question_flow_siblings': '1', 'action': 'next'})
        page = BeautifulSoup(self.client.get('/client/cases/20/questionnaire?q=i589_266').data, 'html.parser')
        self.assertEqual(len(page.select('.managed-sibling-block')), 1)
        self.assertEqual(page.select_one('.managed-sibling-block input')['value'], 'SIBLING1')
        with self.app.app_context():
            case = db.session.get(Case, 20)
            raw = next(q for q in questions_and_answers(case) if q['key'] == 'i589_270')
            self.assertEqual(raw['value'], 'SIBLING2')
            self.assertEqual(PdfReader(BytesIO(render_pdf(case))).get_fields()[raw['fields'][0]].get('/V', ''), '')

    def test_fifth_sibling_is_in_same_page_and_continuation_zero_skips_page(self):
        self.set_answers({}, {'siblings': '5'})
        siblings = next(q for q in self.steps() if q['key'] == 'i589_266')
        fields = siblings['blocks'][4]['components']
        payload = {f'question_{q["id"]}': value for q, value in zip(fields, ['EXTRASIBLING', 'CUBA', 'No', 'MIAMI'])}
        self.assertEqual(self.client.post('/client/cases/20/questionnaire?q='+fields[0]['key'], data={**payload, 'action': 'exit'}).status_code, 302)
        page = BeautifulSoup(self.client.get('/client/cases/20/questionnaire?q='+fields[0]['key']).data, 'html.parser')
        self.assertEqual(len(page.select('.managed-sibling-block')), 5)
        with self.app.app_context():
            pdf = PdfReader(BytesIO(render_pdf(db.session.get(Case, 20))))
            self.assertIn('EXTRASIBLING', ''.join(p.extract_text() for p in pdf.pages[12:]))
        response = self.client.post('/client/cases/20/questionnaire?q=flow_siblings', data={'question_flow_siblings': '0', 'action': 'next'})
        self.assertIn('q=i589_282', response.location)
        self.assertFalse(any(q['kind'] == 'siblings' for q in self.steps()))
        with self.app.app_context():
            case = db.session.get(Case, 20)
            self.assertEqual(workflow_values(case)['extra_sibling_5_0'], 'EXTRASIBLING')
            self.assertEqual(len(PdfReader(BytesIO(render_pdf(case))).pages), 12)

    def test_persecution_country_decision_keeps_second_pdf_row_blank_unless_different(self):
        before = ['FIRST STREET', 'HAVANA', 'HAVANA', 'CUBA', '01/20', '02/21']
        self.set_answers({**dict(zip(range(184, 190), before)), 190: 'SAVED OTHER STREET'}, {'residences': '1'})
        page = BeautifulSoup(self.client.get('/client/cases/20/questionnaire?q=i589_184').data, 'html.parser')
        self.assertEqual(len(page.select('.managed-address-grid input')), 6)
        self.assertIsNotNone(page.select_one('.managed-address-followup select[name="question_flow_persecution_country"]'))
        response = self.client.post('/client/cases/20/questionnaire?q=i589_184', data={'question_flow_persecution_country': 'Yes', 'action': 'next'})
        self.assertIn('q=flow_residences', response.location)
        self.assertFalse(any(q['key'] == 'i589_190' for q in self.steps()))
        with self.app.app_context():
            case = db.session.get(Case, 20)
            specs = {q['key']: q for q in questions_and_answers(case)}
            fields = PdfReader(BytesIO(render_pdf(case))).get_fields()
            for number, value in zip(range(184, 190), before):
                self.assertEqual(fields[specs[f'i589_{number:03}']['fields'][0]]['/V'], value)
            for number in range(190, 196):
                self.assertIn(fields[specs[f'i589_{number:03}']['fields'][0]].get('/V'), ('', None))
            self.assertEqual(specs['i589_190']['value'], 'SAVED OTHER STREET')
        response = self.client.post('/client/cases/20/questionnaire?q=i589_184', data={'question_flow_persecution_country': 'No', 'action': 'next'})
        self.assertIn('q=i589_190', response.location)
        page = BeautifulSoup(self.client.get(response.location).data, 'html.parser')
        self.assertEqual(page.select_one('legend')['data-question-es'], '¿Cuál es la dirección en el país donde teme persecución?')
        self.assertEqual(page.select_one('.managed-address input')['value'], 'SAVED OTHER STREET')
        with self.app.app_context():
            case = db.session.get(Case, 20)
            fields = PdfReader(BytesIO(render_pdf(case))).get_fields()
            self.assertEqual(fields[specs['i589_190']['fields'][0]]['/V'], 'SAVED OTHER STREET')
            self.assertEqual(fields[specs['i589_184']['fields'][0]]['/V'], 'FIRST STREET')
        self.set_answers(dict(zip(range(190, 196), ['  first   street ', 'havana', 'HAVANA', 'cuba', '12/19', '02/21'])))
        with self.app.app_context():
            case = db.session.get(Case, 20)
            fields = PdfReader(BytesIO(render_pdf(case))).get_fields()
            for number in range(190, 196):
                self.assertIn(fields[specs[f'i589_{number:03}']['fields'][0]].get('/V'), ('', None))
            self.assertEqual(next(q['value'] for q in questions_and_answers(case) if q['key'] == 'i589_190'), '  first   street ')


if __name__ == '__main__':
    unittest.main()
