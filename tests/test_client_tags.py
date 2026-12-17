import os
import unittest
from unittest.mock import patch

from bs4 import BeautifulSoup

with patch.dict(os.environ, AUTO_INIT_DB="0", DATABASE_URL="sqlite://"):
    from app import create_app
from models import Agency, AgencyUser, Client, CrmCase, CrmCaseTag, CrmClientActivityLog, SubscriptionTool, db


class ClientTagsTest(unittest.TestCase):
    DETAILS = {
        "first_name": "Ana", "last_name": "Tagged", "phone": "3055550100", "email": "test@example.com",
        "street_address": "1 Example St", "city": "Miami", "state": "FL", "zip_code": "33101",
        "agency_id": "1", "client_tags_present": "1",
    }

    def setUp(self):
        with patch.dict(os.environ, AUTO_INIT_DB="0", DATABASE_URL="sqlite://", SECRET_KEY="test-tags"):
            self.app = create_app()
        self.app.config.update(TESTING=True, WTF_CSRF_ENABLED=False)
        with self.app.app_context():
            db.create_all()
            crm = SubscriptionTool(name="CRM")
            for ident in (1, 2):
                agency = Agency(id=ident, agency_name=f"Agency {ident}", tax_id="test", street_address="1 Main St",
                                city="Miami", state="FL", zip_code="33101", ceo_email="test@example.com",
                                ceo_phone="3055550100", registered_owners="Test")
                agency.subscriptions.append(crm)
                db.session.add(agency)
                owner = AgencyUser(id=ident, agency_id=ident, username=f"owner{ident}", is_active=True)
                owner.set_password("test-password")
                db.session.add(owner)
            db.session.add_all([
                CrmCaseTag(id=1, agency_id=1, name="Priority"),
                CrmCaseTag(id=2, agency_id=1, name="Referral"),
                CrmCaseTag(id=3, agency_id=2, name="Other agency"),
            ])
            values = {key: value for key, value in self.DETAILS.items() if key not in ("client_tags_present", "agency_id")}
            db.session.add(Client(id=1, agency_id=1, username="legacy", **dict(values, first_name="Legacy", last_name="Client")))
            db.session.commit()
        self.web = self.app.test_client()
        self.assertEqual(self.web.post("/login/agency", data={"username": "owner1", "password": "test-password"}).status_code, 302)
        mail = patch("app.notify_client_welcome")
        self.welcome = mail.start()
        self.addCleanup(mail.stop)
        self.addCleanup(self.dispose)

    def dispose(self):
        with self.app.app_context():
            db.session.remove()
            db.engine.dispose()

    def test_create_multiple_existing_and_new_tag(self):
        page = self.web.get("/clients/new")
        self.assertIn(b"Priority", page.data)
        self.assertNotIn(b"Other agency", page.data)
        form = BeautifulSoup(page.data, "html.parser")
        self.assertEqual(form.select_one('#client-tag-picker [data-create-client-tag]').get_text(strip=True), '+ Create tag')
        self.assertIsNotNone(form.select_one('#client-tag-picker input[name="new_tag_name"]'))
        self.assertTrue(form.select_one('#client-tag-editor').has_attr('hidden'))
        response = self.web.post("/clients/new", data=dict(self.DETAILS, tag_ids=["1", "2"], new_tag_name="VIP"))
        self.assertEqual(response.status_code, 302)
        with self.app.app_context():
            client = Client.query.filter_by(first_name="Ana").one()
            self.assertEqual({tag.name for tag in client.crm_tags}, {"Priority", "Referral", "VIP"})
            self.assertEqual(db.session.get(Client, 1).crm_tags, [])
        self.welcome.assert_called_once()

    def test_edit_add_remove_and_clear_without_changing_case_tag(self):
        with self.app.app_context():
            db.session.add(CrmCase(id=1, agency_id=1, client_id=1, title="Case", tag_id=2))
            db.session.commit()
        self.assertEqual(self.web.post("/clients/1/edit", data=dict(self.DETAILS, tag_ids=["1", "2"],
                                                                  new_tag_name="priority")).status_code, 302)
        page = BeautifulSoup(self.web.get("/clients/1/edit").data, "html.parser")
        self.assertIsNotNone(page.select_one('#client-tag-picker [data-create-client-tag]'))
        self.assertEqual(len(page.select('input[name="tag_ids"][checked]')), 2)
        self.assertIn(b"Priority", self.web.get("/agency/crm/clients/1").data)
        self.assertEqual(self.web.post("/clients/1/edit", data=dict(self.DETAILS, tag_ids=["2"])).status_code, 302)
        with self.app.app_context():
            self.assertEqual([tag.id for tag in db.session.get(Client, 1).crm_tags], [2])
            self.assertEqual(CrmCaseTag.query.filter_by(agency_id=1).count(), 2)
        self.assertEqual(self.web.post("/clients/1/edit", data=self.DETAILS).status_code, 302)
        with self.app.app_context():
            self.assertEqual(db.session.get(Client, 1).crm_tags, [])
            self.assertEqual(db.session.get(CrmCase, 1).tag_id, 2)
            self.assertTrue(any("Tags changed" in (row.details or "") for row in CrmClientActivityLog.query.all()))

    def test_edit_creates_and_assigns_new_tag(self):
        response = self.web.post("/clients/1/edit", data=dict(self.DETAILS, tag_ids=["1"], new_tag_name="New referral"))
        self.assertEqual(response.status_code, 302)
        with self.app.app_context():
            self.assertEqual({tag.name for tag in db.session.get(Client, 1).crm_tags}, {"Priority", "New referral"})

    def test_search_creates_standalone_tag_without_assigning_clients(self):
        page = BeautifulSoup(self.web.get("/agency/crm").data, "html.parser")
        self.assertEqual(page.select_one('#client-tag-filter option[value="create"]').get_text(strip=True), '+ Create tag')
        response = self.web.post("/agency/crm/client-tags", data={"name": "  Campaign  ", "agency_id": "2"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json["name"], "Campaign")
        tag_id = response.json["id"]
        duplicate = self.web.post("/agency/crm/client-tags", data={"name": "campaign"})
        self.assertEqual(duplicate.json["id"], tag_id)
        with self.app.app_context():
            self.assertEqual(db.session.get(CrmCaseTag, tag_id).agency_id, 1)
            self.assertEqual(CrmCaseTag.query.filter_by(agency_id=1).count(), 3)
            self.assertEqual(db.session.get(Client, 1).crm_tags, [])
            self.assertEqual(Client.query.count(), 1)
        page = BeautifulSoup(self.web.get("/agency/crm").data, "html.parser")
        self.assertEqual(page.select_one(f'#client-tag-filter option[value="{tag_id}"]').get_text(), "Campaign")
        self.assertNotIn(b"Legacy Client", self.web.get(f"/agency/crm?searched=1&client_tag_id={tag_id}").data)
        self.welcome.assert_not_called()

    def test_standalone_tag_validation_and_access(self):
        for name in ("", "   ", "x" * 81):
            response = self.web.post("/agency/crm/client-tags", data={"name": name})
            self.assertEqual(response.status_code, 400)
            self.assertIn("error", response.json)
        with patch.dict(self.app.config, WTF_CSRF_ENABLED=True):
            self.assertEqual(self.web.post("/agency/crm/client-tags", data={"name": "Blocked"}).status_code, 400)
        self.assertIn(self.app.test_client().post("/agency/crm/client-tags", data={"name": "Blocked"}).status_code, (302, 401))
        self.web.post("/login/agency", data={"username": "owner2", "password": "test-password"})
        response = self.web.post("/agency/crm/client-tags", data={"name": "Priority"})
        self.assertEqual(response.status_code, 200)
        self.assertNotEqual(response.json["id"], 1)
        with self.app.app_context():
            self.assertEqual(db.session.get(CrmCaseTag, response.json["id"]).agency_id, 2)
            agency = db.session.get(Agency, 2)
            agency.subscriptions.clear()
            db.session.commit()
        self.assertEqual(self.web.post("/agency/crm/client-tags", data={"name": "Blocked"}).status_code, 403)

    def test_search_by_tag_and_untagged(self):
        self.web.post("/clients/new", data=dict(self.DETAILS, tag_ids=["1", "2"]))
        def names(query):
            page = BeautifulSoup(self.web.get("/agency/crm?searched=1&" + query).data, "html.parser")
            return [node.get_text(strip=True) for node in page.select(".crm-client-result > div:first-child > strong")]
        self.assertEqual(names("client_tag_id=1"), ["Ana Tagged"])
        self.assertEqual(names("client_tag_id=2"), ["Ana Tagged"])
        self.assertEqual(names("client_tag_id=none"), ["Legacy Client"])
        self.assertEqual(names("client_tag_id=3"), [])
        self.assertEqual(names("client_tag_id=1&q=Absent"), [])
        self.assertEqual(self.web.get("/agency/crm?searched=1&client_tag_id=invalid").status_code, 400)

    def test_foreign_invalid_and_long_tags_are_rejected(self):
        for fields in ({"tag_ids": ["3"]}, {"tag_ids": ["bad"]}, {"new_tag_name": "x" * 81}):
            self.assertEqual(self.web.post("/clients/new", data=dict(self.DETAILS, **fields)).status_code, 400)
        self.assertEqual(self.web.post("/clients/new", data=dict(self.DETAILS, agency_id="2", tag_ids=["3"])).status_code, 403)
        self.welcome.assert_not_called()
        with self.app.app_context():
            self.assertEqual(Client.query.count(), 1)
            self.assertEqual(CrmCaseTag.query.count(), 3)
        with patch.dict(self.app.config, WTF_CSRF_ENABLED=True):
            self.assertEqual(self.web.post("/clients/1/edit", data=dict(self.DETAILS, tag_ids=["1"])).status_code, 400)

    def test_no_tags_is_valid_and_existing_assignments_survive_legacy_posts(self):
        self.assertEqual(self.web.post("/clients/new", data=self.DETAILS).status_code, 302)
        self.web.post("/clients/1/edit", data=dict(self.DETAILS, tag_ids=["1"]))
        legacy = dict(self.DETAILS)
        legacy.pop("client_tags_present")
        self.web.post("/clients/1/edit", data=legacy)
        with self.app.app_context():
            self.assertEqual([tag.id for tag in db.session.get(Client, 1).crm_tags], [1])
            self.assertEqual(Client.query.filter_by(first_name="Ana").count(), 2)


if __name__ == "__main__":
    unittest.main()
