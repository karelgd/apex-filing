import re
import unittest
from pathlib import Path
from types import SimpleNamespace
from xml.etree import ElementTree as ET

from bs4 import BeautifulSoup
from flask import Flask, render_template


ROOT = Path(__file__).resolve().parents[1]


def sidebar_app():
    app = Flask(__name__, template_folder=str(ROOT / "templates"), static_folder=str(ROOT / "static"))
    app.secret_key = "sidebar-test"
    real_url_for = app.url_for
    app.jinja_env.globals.update(
        url_for=lambda endpoint, **kwargs: real_url_for(endpoint, **kwargs) if endpoint == "static" else "/" + endpoint,
        is_agency_owner=lambda: True,
        can_manage_client_users_for_current_user=lambda: True,
        can_view_odaisa_leads=lambda: True,
        can_use_form_filler_for_current_user=lambda: True,
        can_use_motion_creation_for_current_user=lambda: True,
        can_use_joinder_for_current_user=lambda: True,
    )
    return app


def render_sidebar(app, role="agency", manager=False):
    agency = SimpleNamespace(agency_name="Sidebar preview", has_tool=lambda name: True)
    user = SimpleNamespace(is_authenticated=True, role=role, agency=agency,
                           staff_role="case_manager" if manager else "owner")
    app.jinja_env.globals["is_agency_owner"] = lambda: not manager
    return render_template("base.html", current_user=user, show_zelle_inbox=True,
                           unread_notification_count=2, unread_message_count=1, unread_zelle_count=52)


class SidebarIconsTest(unittest.TestCase):
    def setUp(self):
        self.app = sidebar_app()

    def test_every_navigation_option_has_a_decorative_local_icon(self):
        symbols = {symbol.attrib["id"] for symbol in ET.parse(ROOT / "static/vendor/lucide/sidebar-icons.svg").getroot()}
        for role, manager in (("agency", False), ("agency", True), ("apex", False)):
            with self.app.test_request_context("/"):
                page = BeautifulSoup(render_sidebar(self.app, role, manager), "html.parser")
            options = page.select(".app-sidebar .tool-link")
            self.assertGreater(len(options), 5)
            for option in options:
                icon = option.select_one("svg.sidebar-icon")
                self.assertIsNotNone(icon, option.get_text())
                self.assertEqual(icon.get("aria-hidden"), "true")
                self.assertEqual(icon.get("focusable"), "false")
                href = icon.find("use")["href"]
                self.assertTrue(href.startswith("/static/vendor/lucide/sidebar-icons.svg"))
                self.assertIn(href.split("#")[1], symbols)
                self.assertTrue(option.select_one(".sidebar-link-label").get_text(strip=True))
            if role == "agency":
                self.assertEqual([badge.get_text(strip=True) for badge in page.select(".sidebar-notification-count")],
                                 ["2", "1", "52"])
            if manager:
                self.assertNotIn("Statistics", [item.get_text(strip=True) for item in options])
                self.assertIsNone(page.select_one("summary .sidebar-link-label:-soup-contains('Staff')"))

    def test_sprite_is_available_and_contains_no_active_content(self):
        response = self.app.test_client().get("/static/vendor/lucide/sidebar-icons.svg")
        self.assertEqual(response.status_code, 200)
        svg = ET.fromstring(response.data)
        for element in svg.iter():
            self.assertNotIn(element.tag.rsplit("}", 1)[-1], ("script", "foreignObject"))
            self.assertFalse(any(re.match(r"on", name, re.I) for name in element.attrib))
        response.close()


if __name__ == "__main__":
    unittest.main()
