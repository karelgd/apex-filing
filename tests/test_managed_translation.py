from datetime import datetime, timezone
from io import BytesIO
import json
import unittest
from unittest.mock import Mock, patch

from bs4 import BeautifulSoup
from pypdf import PdfReader
import requests

from managed_forms import CODE, questions_and_answers, workflow_question
from managed_translation import (MONTHLY_NANODOLLARS, NOTICE_VERSION, NarrativeTranslation,
    TranslationBudget, TranslationConsent, TranslationEdit, TranslationRun, digest)
from models import Case, CaseAnswer, db
from test_managed_forms import ManagedFormsTest


class TranslationTest(unittest.TestCase):
    def setUp(self):
        ManagedFormsTest.setUp(self)
        self.app.config['MANAGED_TRANSLATION'] = {'enabled': True, 'agency_id': 1, 'api_key': 'sk-test-only'}
        self.client = self.app.test_client()
        self.client.post('/login/client', data={'username': 'legacy', 'password': 'client-test'})
        with self.app.app_context():
            self.specs = {q['key']: q for q in questions_and_answers(db.session.get(Case, 20))}

    def answer(self, values):
        with self.app.app_context():
            for number, text in values.items():
                question = self.specs[f'i589_{number:03}']
                answer = CaseAnswer.query.filter_by(case_id=20, question_id=question['id']).first()
                if answer is None:
                    answer = CaseAnswer(case_id=20, question_id=question['id'])
                    db.session.add(answer)
                answer.answer_text = text
            db.session.commit()

    def choose(self, choice='accept'):
        return self.client.post('/client/cases/20/questionnaire?translation_consent=1', data={
            'translation_choice': choice, 'translation_agree': 'yes' if choice == 'accept' else '',
            'notice_version': NOTICE_VERSION, 'consent_language': 'es'})

    def response(self, **changes):
        data = {'status': 'completed', 'usage': {'input_tokens': 1000, 'output_tokens': 500},
            'output': [{'type': 'message', 'content': [{'type': 'output_text',
                'text': json.dumps({'i589_289': 'I received threats in 2020.'})}]}]}
        data.update(changes)
        return Mock(raise_for_status=Mock(), json=Mock(return_value=data))

    def translate(self, retry=False):
        return self.web.post('/cases/20/review/translate', data={'retry': '1' if retry else '0'})

    def test_consent_gate_bilingual_notice_and_withdrawal(self):
        self.answer({288: 'Yes', 289: 'Recibi amenazas en 2020.'})
        with patch('managed_translation.requests.post') as provider:
            self.assertEqual(self.translate().json['state'], 'consent')
            page = self.client.get('/client/cases/20/questionnaire?q=i589_006')
            self.assertIn(b'Optional English translation', page.data)
            forged = self.client.post('/client/cases/20/questionnaire?q=i589_006', data={f'question_{self.specs["i589_006"]["id"]}': 'BYPASS'})
            self.assertEqual(forged.status_code, 400)
            invalid = self.client.post('/client/cases/20/questionnaire?translation_consent=1', data={'translation_choice': 'accept', 'notice_version': NOTICE_VERSION})
            self.assertEqual(invalid.status_code, 400)
            notice = self.client.get('/client/cases/20/questionnaire?translation_notice=1')
            self.assertIn('tratamiento de datos', notice.get_data(as_text=True))
            self.assertIn(b'30 days', notice.data)
            self.assertNotIn(b'zero-retention service.</p>\n  <p>We guarantee', notice.data)
            self.assertEqual(self.choose().status_code, 302)
            self.assertIn(b'managed-current-question', self.client.get('/client/cases/20/questionnaire?q=i589_006').data)
            with self.app.app_context():
                event = TranslationConsent.query.one()
                self.assertTrue(event.accepted)
                self.assertEqual(event.language, 'es')
                self.assertEqual(event.version, NOTICE_VERSION)
            self.assertEqual(self.choose('decline').status_code, 302)
            self.assertEqual(self.translate().json['state'], 'consent')
            provider.assert_not_called()
        with self.app.app_context():
            self.assertEqual(TranslationConsent.query.count(), 2)

    def test_translation_scope_english_review_pdf_and_reuse(self):
        self.choose()
        self.answer({9: 'DIRECCION PRIVADA', 288: 'Yes', 289: 'Recibi amenazas en 2020.',
                     292: 'No', 293: 'INAPPLICABLE PRIVATE ANSWER', 384: 'PAGE TWELVE'})
        self.assertEqual(self.web.get('/cases/20/review/filled.pdf').status_code, 200)
        with patch('managed_translation.requests.post', return_value=self.response()) as provider:
            result = self.translate()
            self.assertEqual(result.json, {'state': 'complete', 'count': 1})
            payload = provider.call_args.kwargs['json']
            self.assertEqual(set(json.loads(payload['input'])), {'i589_289'})
            self.assertFalse(payload['store'])
            self.assertEqual(payload['service_tier'], 'default')
            self.assertEqual(payload['reasoning']['effort'], 'none')
            self.assertFalse(provider.call_args.kwargs['allow_redirects'])
            self.assertNotIn('DIRECCION PRIVADA', json.dumps(payload))
            self.assertEqual(self.translate().json['count'], 0)
            provider.assert_called_once()
        preview = PdfReader(BytesIO(self.web.get('/cases/20/review/filled.pdf').data))
        self.assertEqual(preview.get_fields()[self.specs['i589_289']['fields'][0]]['/V'], 'I received threats in 2020.')
        review = BeautifulSoup(self.web.get('/cases/20/review').data, 'html.parser')
        q = self.specs['i589_289']
        self.assertEqual(review.select_one(f'[name="translation_{q["id"]}"]').text, 'I received threats in 2020.')
        self.assertIn('Recibi amenazas en 2020.', review.text)
        self.assertIsNone(review.select_one(f'[name="question_{q["id"]}"]'))
        pdf = PdfReader(BytesIO(self.web.post('/cases/20/generate').data))
        self.assertEqual(pdf.get_fields()[q['fields'][0]]['/V'], 'I received threats in 2020.')
        with self.app.app_context():
            self.assertEqual(CaseAnswer.query.filter_by(case_id=20, question_id=q['id']).one().answer_text, 'Recibi amenazas en 2020.')
            self.assertEqual(TranslationBudget.query.one().allocated, 1000 * 750 + 500 * 4500)
        with patch('managed_translation.requests.post') as provider:
            self.assertIn(self.client.post('/cases/20/review/translate').status_code, (302, 403))
            provider.assert_not_called()

    def test_staff_edits_do_not_change_original_and_stale_translations_not_used(self):
        self.choose('decline')
        source = 'Recibi amenazas en 2020.'
        self.answer({288: 'Yes', 289: source})
        q = self.specs['i589_289']
        self.assertEqual(self.web.post('/cases/20/generate').status_code, 302)
        response = self.web.post('/cases/20/review', data={f'translation_{q["id"]}': 'Reviewed English.',
            f'translation_source_{q["id"]}': digest(source), f'question_{q["id"]}': 'FORGED SOURCE'})
        self.assertEqual(response.status_code, 302)
        pdf = PdfReader(BytesIO(self.web.get('/cases/20/review/filled.pdf').data))
        self.assertEqual(pdf.get_fields()[q['fields'][0]]['/V'], 'Reviewed English.')
        with self.app.app_context():
            self.assertEqual(CaseAnswer.query.filter_by(case_id=20, question_id=q['id']).one().answer_text, source)
            self.assertEqual(TranslationEdit.query.one().after, 'Reviewed English.')
        self.answer({289: 'Ahora hay nueva informacion.'})
        stale = self.web.post('/cases/20/review', data={f'translation_{q["id"]}': 'STALE', f'translation_source_{q["id"]}': digest(source)})
        self.assertEqual(stale.status_code, 409)
        self.assertEqual(self.web.post('/cases/20/generate').status_code, 302)
        preview = PdfReader(BytesIO(self.web.get('/cases/20/review/filled.pdf').data))
        self.assertNotEqual(preview.get_fields()[q['fields'][0]]['/V'], 'Reviewed English.')

    def test_budget_blocks_before_network_and_failed_requests_are_not_retried_automatically(self):
        self.choose()
        self.answer({288: 'Yes', 289: 'Recibi amenazas en 2020.'})
        month = datetime.now(timezone.utc).strftime('%Y-%m')
        with self.app.app_context():
            db.session.add(TranslationBudget(month=month, allocated=MONTHLY_NANODOLLARS))
            db.session.commit()
        with patch('managed_translation.requests.post') as provider:
            self.assertEqual(self.translate().json['state'], 'budget')
            self.assertEqual(self.translate().json['state'], 'budget')
            provider.assert_not_called()
        with self.app.app_context():
            self.assertEqual(TranslationRun.query.count(), 0)
            TranslationBudget.query.one().allocated = 0
            db.session.commit()
        with patch('managed_translation.requests.post', side_effect=requests.Timeout('do not log this')) as provider:
            self.assertEqual(self.translate().json['state'], 'failed')
            self.assertEqual(self.translate().json['state'], 'failed')
            provider.assert_called_once()
        with self.app.app_context():
            reserved = TranslationBudget.query.one().allocated
            self.assertGreater(reserved, 0)
        with patch('managed_translation.requests.post', return_value=self.response()):
            self.assertEqual(self.translate(retry=True).json['count'], 1)
        with self.app.app_context():
            self.assertEqual(TranslationBudget.query.one().allocated, reserved + 3000000)
            self.assertEqual(TranslationRun.query.one().attempts, 2)

    def test_refusal_incomplete_or_bad_structure_never_replaces_answers(self):
        self.choose()
        self.answer({288: 'Yes', 289: 'Recibi amenazas en 2020.'})
        with patch('managed_translation.requests.post', return_value=self.response(status='incomplete')):
            self.assertEqual(self.translate().json['state'], 'failed')
        with patch('managed_translation.requests.post', return_value=self.response(output=[{'type': 'message', 'content': [{'type': 'refusal', 'refusal': 'No'}]}])):
            self.assertEqual(self.translate(retry=True).json['state'], 'failed')
        with patch('managed_translation.requests.post', return_value=self.response(output=[{'type': 'message', 'content': [{'type': 'output_text', 'text': '{"wrong_key":"WRONG"}'}]}])):
            self.assertEqual(self.translate(retry=True).json['state'], 'failed')
        with self.app.app_context():
            self.assertEqual(NarrativeTranslation.query.count(), 0)

    def test_changed_answers_retranslate_and_withdrawal_during_request_discards_result(self):
        self.choose()
        self.answer({288: 'Yes', 289: 'Recibi amenazas en 2020.'})
        with patch('managed_translation.requests.post', return_value=self.response()):
            self.assertEqual(self.translate().json['count'], 1)
        self.answer({289: 'Recibi amenazas en 2021.'})
        def withdraw(*args, **kwargs):
            db.session.add(TranslationConsent(case_id=20, client_id=1, version=NOTICE_VERSION, accepted=False, language='es'))
            db.session.commit()
            return self.response()
        with patch('managed_translation.requests.post', side_effect=withdraw):
            result = self.translate().json
            self.assertEqual(result['count'], 0)
            self.assertEqual(result['state'], 'consent')
        with self.app.app_context():
            self.assertEqual(NarrativeTranslation.query.count(), 1)

    def test_other_agency_or_missing_key_never_sends_information(self):
        self.choose()
        self.answer({288: 'Yes', 289: 'Recibi amenazas en 2020.'})
        with patch('managed_translation.requests.post') as provider:
            self.app.config['MANAGED_TRANSLATION']['api_key'] = ''
            self.assertEqual(self.translate().json['state'], 'configuration')
            self.app.config['MANAGED_TRANSLATION']['agency_id'] = 999
            self.assertEqual(self.translate().json['state'], 'disabled')
            provider.assert_not_called()

    def test_oversized_answers_and_pending_batches_never_duplicate_api_calls(self):
        self.choose()
        self.answer({288: 'Yes', 289: 'á' * 30000, 290: 'Yes', 291: 'á' * 30000})
        with patch('managed_translation.requests.post') as provider:
            self.assertEqual(self.translate().json['state'], 'too_large')
            provider.assert_not_called()
        self.answer({289: 'Recibi amenazas en 2020.', 290: 'No'})
        def pending(*args, **kwargs):
            # A second worker sees the persisted pending row, not a second paid request.
            from managed_translation import translate
            self.assertEqual(translate(db.session.get(Case, 20))['state'], 'pending')
            return self.response()
        with patch('managed_translation.requests.post', side_effect=pending) as provider:
            self.assertEqual(self.translate().json['count'], 1)
            provider.assert_called_once()
