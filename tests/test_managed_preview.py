import unittest
from io import BytesIO
from types import SimpleNamespace as S
from unittest.mock import patch

from pypdf import PdfReader

from managed_forms import questions_and_answers, render_pdf
from managed_preview import preview_pdf
from models import Case, db
from test_managed_forms import ManagedFormsTest


class PreviewTest(unittest.TestCase):
    setUp = ManagedFormsTest.setUp

    def test_review_pages_and_pdf_share_draft_and_saved_edits_refresh_it(self):
        with patch('managed_forms.render_pdf', wraps=render_pdf) as renderer:
            self.assertEqual(self.web.get('/cases/20/review').status_code, 200)
            for page in (1, 2, 3, 2):
                response = self.web.get(f'/cases/20/review/filled-page/{page}.png')
                self.assertEqual(response.status_code, 200)
                self.assertTrue(response.data.startswith(b'\x89PNG'))
                self.assertIn('no-store', response.headers['Cache-Control'])
            self.assertEqual(self.web.get('/cases/20/review/filled.pdf').status_code, 200)
            self.assertEqual(renderer.call_count, 1)
            with self.app.app_context():
                name = next(q for q in questions_and_answers(db.session.get(Case, 20)) if q['key'] == 'i589_006')
            self.web.post('/cases/20/review', data={f'question_{name["id"]}': 'UPDATED PREVIEW'})
            pdf = PdfReader(BytesIO(self.web.get('/cases/20/review/filled.pdf').data))
            self.assertEqual(pdf.get_fields()[name['fields'][0]]['/V'], 'UPDATED PREVIEW')
            self.assertEqual(renderer.call_count, 2)
            with self.app.app_context():
                db.session.get(Case, 20).client.a_number = '999999999'
                db.session.commit()
            self.web.get('/cases/20/review/filled-page/1.png')
            self.assertEqual(renderer.call_count, 3)
        client = self.app.test_client()
        client.post('/login/client', data={'username': 'legacy', 'password': 'client-test'})
        with patch('managed_preview.preview_pdf') as cached:
            self.assertIn(client.get('/cases/20/review/filled-page/1.png').status_code, (302, 403))
            self.assertIn(client.get('/cases/20/review/filled.pdf').status_code, (302, 403))
            cached.assert_not_called()

    def test_cache_is_scoped_bounded_expires_and_retries_failures(self):
        def case(agency=1, number=20, answers=None):
            return S(agency_id=agency, id=number, client_id=1, case_type='I-589-20260728',
                     client=S(full_name='SAMPLE', a_number=''), answers=answers or [])
        with self.app.app_context(), patch('managed_forms.render_pdf', return_value=b'123456') as renderer, \
                patch('managed_preview.MAX_BYTES', 10), patch('managed_preview.monotonic', return_value=0) as clock:
            self.assertEqual(preview_pdf(case()), b'123456')
            preview_pdf(case())
            self.assertEqual(renderer.call_count, 1)
            preview_pdf(case(agency=2))
            state = self.app.extensions['managed_preview']
            self.assertEqual(len(state['items']), 1)
            self.assertEqual(state['bytes'], 6)
            preview_pdf(case())
            self.assertEqual(renderer.call_count, 3)
            clock.return_value = 301
            preview_pdf(case())
            self.assertEqual(renderer.call_count, 4)
            preview_pdf(case(answers=[S(question_id=1, answer_text='CHANGED')]))
            self.assertEqual(renderer.call_count, 5)
            renderer.side_effect = ValueError('Rendering failed')
            with self.assertRaises(ValueError):
                preview_pdf(case(number=21))
            self.assertFalse(state['pending'])
            renderer.side_effect = None
            preview_pdf(case(number=21))
            self.assertEqual(renderer.call_count, 7)

    def test_concurrent_requests_for_same_draft_share_generation(self):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Event
        from time import sleep
        started, release = Event(), Event()
        def render(case, review_edits=True):
            started.set()
            self.assertTrue(release.wait(10))
            return b'SHARED PDF'
        def load():
            with self.app.app_context():
                case = S(agency_id=1, id=20, client_id=1, case_type='I-589-20260728',
                         client=S(full_name='SAMPLE', a_number=''), answers=[])
                return preview_pdf(case)
        with patch('managed_forms.render_pdf', side_effect=render) as renderer, ThreadPoolExecutor(2) as pool:
            first = pool.submit(load)
            self.assertTrue(started.wait(10))
            second = pool.submit(load)
            sleep(0.1)
            release.set()
            self.assertEqual(first.result(10), b'SHARED PDF')
            self.assertEqual(second.result(10), b'SHARED PDF')
            self.assertEqual(renderer.call_count, 1)
