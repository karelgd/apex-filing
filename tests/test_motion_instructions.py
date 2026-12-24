from io import BytesIO
import json
from pathlib import Path
import tempfile
import unittest

from bs4 import BeautifulSoup
from pypdf import PdfReader

from test_client_tags import ClientTagsTest
from models import Agency, AgencyPreparer, MotionDraft, MotionRespondent, MotionTemplate, SubscriptionTool, db
from motion_instructions import (InstructionDefault, InstructionRevision, InstructionSelection, InstructionTemplate,
                                 install, instruction_judge_name, render_pdf, snapshot)


class MotionInstructionsTest(unittest.TestCase):
    PAYLOAD = {'template_id': '1', 'respondent_first_name[]': 'Alex', 'respondent_last_name[]': 'Sample',
        'respondent_middle_name[]': '', 'respondent_alien_number[]': '123456789',
        'immigration_court': 'Example Immigration Court', 'immigration_court_address': '10 Court Road\nMiami, FL 33101',
        'immigration_judge': 'Hon. Test Judge', 'opla_office': 'Example OPLA Office',
        'opla_address': '20 Government Avenue, Suite 200\nMiami, FL 33102',
        'detention_status': 'Non-Detained', 'next_hearing_date': '2027-04-05', 'next_hearing_type': 'Master'}

    def setUp(self):
        fixture = ClientTagsTest()
        fixture.setUp()
        self.addCleanup(fixture.doCleanups)
        self.app, self.web = fixture.app, fixture.web
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.folder = Path(folder.name)
        self.app.config['UPLOAD_FOLDER'] = str(self.folder)
        with self.app.app_context():
            tool = SubscriptionTool(name='Motion Creation')
            db.session.add(tool)
            agency = db.session.get(Agency, 1)
            agency.subscriptions.append(tool)
            other_agency = db.session.get(Agency, 2)
            other_agency.subscriptions.append(tool)
            install(1)
            install(2)
            db.session.add(MotionTemplate(id=1, agency_id=1, name='Example motion', motion_title='EXAMPLE MOTION', content='Test motion body.'))
            db.session.add(MotionTemplate(id=2, agency_id=2, name='Other agency motion', motion_title='OTHER MOTION', content='Other agency.'))
            staff = AgencyPreparer(agency_id=1, full_name='Test Preparer', username='instruction-staff', is_active=True)
            staff.set_password('test-password')
            db.session.add(staff)
            db.session.commit()
            self.instruction_id = InstructionTemplate.query.filter_by(agency_id=1, code='general').one().id
            self.other_id = InstructionTemplate.query.filter_by(agency_id=2, code='general').one().id

    def create(self, **changes):
        payload = dict(self.PAYLOAD, instruction_template_id=str(self.instruction_id))
        payload.update(changes)
        result = self.web.post('/agency/tools/motions/new', data=payload)
        self.assertEqual(result.status_code, 302)
        return result.location

    def test_create_preview_separate_pdf_and_saved_destinations(self):
        location = self.create()
        detail = self.web.get(location)
        self.assertIn(b'Download Instructions', detail.data)
        self.assertIn(b'instructions-tab', detail.data)
        pdf = self.web.get(location + '/instructions.pdf?download=1')
        self.assertEqual(pdf.status_code, 200)
        self.assertIn('Instructions-', pdf.headers['Content-Disposition'])
        self.assertIn('no-store', pdf.headers['Cache-Control'])
        reader = PdfReader(BytesIO(pdf.data))
        text = '\n'.join(p.extract_text() for p in reader.pages)
        for expected in ('IJ Test Judge', '10 Court Road', '20 Government Avenue', 'Example OPLA Office', 'NO ENVIAR ESTAS INSTRUCCIONES'):
            self.assertIn(expected, text)
        self.assertNotIn('Estas instrucciones solo tienen 1 hoja', text)
        self.assertIn(f'Página 1 de {len(reader.pages)}', text)
        image = self.web.get(location + '/instructions/page/1.png')
        self.assertEqual(image.status_code, 200)
        self.assertTrue(image.data.startswith(b'\x89PNG'))
        self.assertEqual(self.web.get(location + '/instructions/page/999.png').status_code, 404)
        with self.app.app_context():
            row = InstructionRevision.query.one()
            self.assertEqual(json.loads(row.snapshot_json)['court_address'], self.PAYLOAD['immigration_court_address'])
        motion = self.web.get(location + '/pdf')
        self.assertEqual(motion.status_code, 200)
        self.assertNotIn('NO ENVIAR ESTAS INSTRUCCIONES', '\n'.join(p.extract_text() for p in PdfReader(BytesIO(motion.data)).pages))

    def test_motion_edits_regenerate_instructions_and_keep_earlier_pdf(self):
        location = self.create()
        first = self.web.get(location + '/instructions.pdf').data
        self.web.post(location + '/edit', data=dict(self.PAYLOAD, instruction_template_id=str(self.instruction_id),
            immigration_judge='Hon. Updated Judge', opla_address='99 New Office Street\nOrlando, FL 32801'))
        updated = self.web.get(location + '/instructions.pdf').data
        text = '\n'.join(p.extract_text() for p in PdfReader(BytesIO(updated)).pages)
        self.assertIn('IJ Updated Judge', text)
        self.assertIn('99 New Office Street', text)
        self.assertNotIn('Hon. Test Judge', text)
        with self.app.app_context():
            revisions = InstructionRevision.query.order_by(InstructionRevision.id).all()
            self.assertEqual(len(revisions), 2)
            self.assertEqual((self.folder / revisions[0].stored_filename).read_bytes(), first)
        self.web.post(location + '/edit', data=dict(self.PAYLOAD, instruction_template_id=''))
        self.assertEqual(self.web.get(location + '/instructions.pdf').status_code, 404)

    def test_defaults_apply_only_when_configured_and_existing_motions_can_opt_in(self):
        self.assertEqual(self.web.post('/agency/tools/motions/templates/1/edit', data={'name':'Example motion',
            'motion_title':'EXAMPLE MOTION', 'content':'Test motion body.', 'default_instruction_id':str(self.instruction_id)}).status_code, 302)
        page = BeautifulSoup(self.web.get('/agency/tools/motions/new').data, 'html.parser')
        self.assertEqual(page.select_one('#instruction-template option[selected]')['value'], str(self.instruction_id))
        result = self.web.post('/agency/tools/motions/new', data=self.PAYLOAD)
        self.assertEqual(result.status_code, 302)
        self.assertEqual(self.web.get(result.location + '/instructions.pdf').status_code, 200)
        with self.app.app_context():
            motion = MotionDraft(agency_id=1, template_id=1, immigration_court='Old Court', immigration_judge='Old Judge',
                immigration_court_address='1 Old Court Road', opla_office='OPLA', opla_address='2 Old Office Road', rendered_content='Legacy')
            db.session.add(motion)
            db.session.commit()
            identifier = motion.id
        legacy = f'/agency/tools/motions/{identifier}'
        self.assertIn(b'Select Instruction Template', self.web.get(legacy).data)
        self.web.post(legacy + '/edit', data=dict(self.PAYLOAD, instruction_template_id=str(self.instruction_id)))
        self.assertEqual(self.web.get(legacy + '/instructions.pdf').status_code, 200)

    def test_changed_template_requires_explicit_refresh_and_old_pdf_is_retained(self):
        location = self.create()
        before = self.web.get(location + '/instructions.pdf').data
        with self.app.app_context():
            item = db.session.get(InstructionTemplate, self.instruction_id)
            form = dict(name=item.name, title=item.title, disclaimer=item.disclaimer, steps='A new approved instruction.', closing=item.closing, warning=item.warning)
        self.web.post(f'/agency/tools/motions/instruction-templates/{self.instruction_id}/edit', data=form)
        self.assertEqual(self.web.get(location + '/instructions.pdf').status_code, 409)
        self.assertIn(b'Update Instructions', self.web.get(location).data)
        self.assertEqual(self.web.post(location + '/instructions/regenerate').status_code, 302)
        pdf = self.web.get(location + '/instructions.pdf')
        self.assertIn('A new approved instruction.', '\n'.join(p.extract_text() for p in PdfReader(BytesIO(pdf.data)).pages))
        with self.app.app_context():
            old = InstructionRevision.query.order_by(InstructionRevision.id).first()
            self.assertEqual((self.folder / old.stored_filename).read_bytes(), before)

    def test_agency_and_subscription_boundaries_and_preparer_permissions(self):
        forged = self.web.post('/agency/tools/motions/new', data=dict(self.PAYLOAD, instruction_template_id=str(self.other_id)))
        self.assertEqual(forged.status_code, 404)
        with self.app.app_context():
            self.assertEqual(MotionDraft.query.count(), 0)
        location = self.create()
        other = self.app.test_client()
        other.post('/login/agency', data={'username':'owner2','password':'test-password'})
        self.assertEqual(other.get(location + '/instructions.pdf').status_code, 404)
        self.assertEqual(other.get(f'/agency/tools/motions/instruction-templates/{self.instruction_id}/edit').status_code, 404)
        with self.app.app_context():
            stored = InstructionRevision.query.one().stored_filename
        self.assertEqual(other.get('/uploads/' + stored).status_code, 403)
        staff = self.app.test_client()
        self.assertEqual(staff.post('/login/agency', data={'username':'instruction-staff','password':'test-password'}).status_code, 302)
        self.assertEqual(staff.get(location + '/instructions.pdf').status_code, 200)
        self.assertEqual(staff.get('/agency/tools/motions/instruction-templates').status_code, 403)
        self.assertEqual(staff.post('/agency/tools/motions/templates/1/edit', data={'name':'Example','motion_title':'Example', 'content':'Example', 'default_instruction_id':str(self.instruction_id)}).status_code, 403)
        with self.app.app_context():
            agency = db.session.get(Agency, 1)
            agency.subscriptions = [t for t in agency.subscriptions if t.name != 'Motion Creation']
            db.session.commit()
        self.assertEqual(self.web.get(location + '/instructions.pdf').status_code, 403)

    def test_all_eight_templates_render_and_long_addresses_paginate(self):
        with self.app.app_context():
            install(1)
            self.assertEqual(InstructionTemplate.query.filter_by(agency_id=1).count(), 8)
            motion = MotionDraft(immigration_judge='Madeline Garcia - Miami Immigration Court', immigration_court='Miami Immigration Court - Miami, FL',
                immigration_court_address='10 Court Road\nMiami, FL 33101', opla_office='Example OPLA',
                opla_address='20 Office Road\nMiami, FL 33102')
            for item in InstructionTemplate.query.filter_by(agency_id=1):
                content, count = render_pdf(snapshot(motion, item))
                pdf = PdfReader(BytesIO(content))
                self.assertEqual(count, len(pdf.pages))
                text = '\n'.join(p.extract_text() for p in pdf.pages)
                self.assertIn('10 Court Road', text)
                self.assertIn('20 Office Road', text)
                self.assertIn('IJ Madeline Garcia', text)
                self.assertNotIn('Miami Immigration Court', text)
                self.assertNotIn('CORTE / JUEZ', text)
                self.assertNotIn('\nOPLA\n', text)
                self.assertIn('NO ENVIAR ESTAS INSTRUCCIONES', text)
                self.assertIn(f'Página {count} de {count}', text)
            item = db.session.get(InstructionTemplate, self.instruction_id)
            data = snapshot(motion, item)
            data['court_address'] = '\n'.join(f'{n} Long Department Address Line' for n in range(18)) + '\nFINAL COURT LINE'
            data['opla_address'] = '\n'.join(f'{n} Long OPLA Address Line' for n in range(18)) + '\nFINAL OPLA LINE'
            content, count = render_pdf(data)
            self.assertGreater(count, 1)
            text = '\n'.join(p.extract_text() for p in PdfReader(BytesIO(content)).pages)
            self.assertIn('FINAL COURT LINE', text)
            self.assertIn('FINAL OPLA LINE', text)

    def test_judge_prefix_and_old_layout_require_refresh(self):
        for name in ('Madeline Garcia', 'IJ Madeline Garcia', 'Hon. Madeline Garcia',
                     'Madeline Garcia - Miami Immigration Court'):
            self.assertEqual(instruction_judge_name(name), 'IJ Madeline Garcia')
        location = self.create()
        with self.app.app_context():
            from motion_instructions import fingerprint
            revision = InstructionRevision.query.one()
            old_snapshot = json.loads(revision.snapshot_json)
            old_snapshot.pop('layout_version')
            revision.snapshot_json = json.dumps(old_snapshot)
            revision.fingerprint = fingerprint(old_snapshot)
            db.session.commit()
        self.assertIn(b'Update Instructions', self.web.get(location).data)
        self.assertEqual(self.web.get(location + '/instructions.pdf').status_code, 409)
        self.assertEqual(self.web.post(location + '/instructions/regenerate').status_code, 302)
        self.assertEqual(self.web.get(location + '/instructions.pdf').status_code, 200)

    def test_missing_preview_file_can_be_regenerated_and_motion_delete_cleans_rows(self):
        location = self.create()
        with self.app.app_context():
            row = InstructionRevision.query.one()
            (self.folder / row.stored_filename).unlink()
        self.assertEqual(self.web.get(location + '/instructions.pdf').status_code, 409)
        self.assertEqual(self.web.post(location + '/instructions/regenerate').status_code, 302)
        self.assertEqual(self.web.get(location + '/instructions.pdf').status_code, 200)
        self.web.post(location + '/delete')
        with self.app.app_context():
            self.assertEqual(InstructionSelection.query.count(), 0)
            self.assertEqual(InstructionRevision.query.count(), 0)
