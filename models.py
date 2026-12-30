from datetime import date, datetime, timedelta

from flask_login import UserMixin
from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import check_password_hash, generate_password_hash


db = SQLAlchemy()


agency_subscriptions = db.Table(
    "agency_subscriptions",
    db.Column("agency_id", db.Integer, db.ForeignKey("agency.id"), primary_key=True),
    db.Column("tool_id", db.Integer, db.ForeignKey("subscription_tool.id"), primary_key=True),
)

client_tag_assignments = db.Table(
    "client_tag_assignments",
    db.Column("client_id", db.Integer, db.ForeignKey("client.id", ondelete="CASCADE"), primary_key=True),
    db.Column("tag_id", db.Integer, db.ForeignKey("crm_case_tag.id", ondelete="CASCADE"), primary_key=True),
    db.Index("ix_client_tag_assignments_tag", "tag_id"),
)


class PasswordMixin:
    password_hash = db.Column(db.String(255))

    def set_password(self, password):
        self.password_hash = generate_password_hash(password)

    def check_password(self, password):
        if not self.password_hash:
            return False
        return check_password_hash(self.password_hash, password)


class ApexUser(UserMixin, PasswordMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    @property
    def role(self):
        return "apex"

    def get_id(self):
        return f"apex:{self.id}"


class SubscriptionTool(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(80), unique=True, nullable=False)


class FormTemplate(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    code = db.Column(db.String(40), unique=True, nullable=False)
    name = db.Column(db.String(180), nullable=False)
    description = db.Column(db.Text)
    subscription_tool = db.Column(db.String(80), default="Form Filler", nullable=False)
    is_active = db.Column(db.Boolean, default=True, nullable=False)
    pdf_original_filename = db.Column(db.String(255))
    pdf_stored_filename = db.Column(db.String(255))
    pdf_kind = db.Column(db.String(40), default="not_uploaded", nullable=False)
    pdf_field_count = db.Column(db.Integer, default=0, nullable=False)
    pdf_generation_strategy = db.Column(db.String(80), default="summary_pdf", nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    @property
    def label(self):
        if self.code == "I-765-C9-20250821":
            return "i765 C9-only v.08.21.2025"
        if self.code == "I-485-CAA-20260918":
            return "i485 CAA v.09.18.2026"
        if self.code == "I-589-20260728":
            return "i589 v.07.28.2026"
        return f"{self.code} - {self.name}"


class PdfField(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    template_id = db.Column(db.Integer, db.ForeignKey("form_template.id"), nullable=False)
    field_name = db.Column(db.String(255), nullable=False)
    field_type = db.Column(db.String(80))
    page_number = db.Column(db.Integer)
    rect_json = db.Column(db.Text)
    mapped_question_id = db.Column(db.Integer, db.ForeignKey("case_question.id"))
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    template = db.relationship("FormTemplate", backref=db.backref("pdf_fields", cascade="all, delete-orphan"))
    mapped_question = db.relationship("CaseQuestion")

    __table_args__ = (db.UniqueConstraint("template_id", "field_name", name="uq_template_pdf_field"),)


class Agency(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    agency_name = db.Column(db.String(160), nullable=False)
    tax_id = db.Column(db.String(80), nullable=False)
    street_address = db.Column(db.String(180), nullable=False)
    apartment = db.Column(db.String(80))
    city = db.Column(db.String(80), nullable=False)
    state = db.Column(db.String(2), nullable=False)
    zip_code = db.Column(db.String(12), nullable=False)
    ceo_email = db.Column(db.String(160), nullable=False)
    agency_email = db.Column(db.String(160))
    ceo_phone = db.Column(db.String(40), nullable=False)
    agency_phone = db.Column(db.String(40))
    registered_owners = db.Column(db.String(240), nullable=False)
    registered_operator = db.Column(db.String(160))
    membership_plan_cost = db.Column(db.Numeric(10, 2), default=0)
    total_ips_allowed = db.Column(db.Integer, default=1, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    user = db.relationship("AgencyUser", back_populates="agency", uselist=False, cascade="all, delete-orphan")
    clients = db.relationship("Client", back_populates="agency", cascade="all, delete-orphan")
    cases = db.relationship("Case", back_populates="agency", cascade="all, delete-orphan")
    documents = db.relationship("AgencyDocument", back_populates="agency", cascade="all, delete-orphan")
    subscriptions = db.relationship("SubscriptionTool", secondary=agency_subscriptions, lazy="subquery")

    def has_tool(self, name):
        return any(tool.name == name for tool in self.subscriptions)

    @property
    def display_address(self):
        unit = f", {self.apartment}" if self.apartment else ""
        return f"{self.street_address}{unit}, {self.city}, {self.state} {self.zip_code}"


class AgencyUser(UserMixin, PasswordMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    agency_id = db.Column(db.Integer, db.ForeignKey("agency.id"), nullable=False, unique=True)
    username = db.Column(db.String(80), unique=True, nullable=False)
    is_active = db.Column(db.Boolean, default=True, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    agency = db.relationship("Agency", back_populates="user")

    @property
    def role(self):
        return "agency"

    @property
    def staff_role(self):
        return "owner"

    def get_id(self):
        return f"agency:{self.id}"


class AgencyTranslator(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    agency_id = db.Column(db.Integer, db.ForeignKey("agency.id"), nullable=False)
    full_name = db.Column(db.String(160), nullable=False)
    language = db.Column(db.String(80), nullable=False)
    phone = db.Column(db.String(40))
    email = db.Column(db.String(160))
    address = db.Column(db.String(240))
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    agency = db.relationship("Agency", backref=db.backref("translators", cascade="all, delete-orphan"))


class AgencyPreparer(UserMixin, PasswordMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    agency_id = db.Column(db.Integer, db.ForeignKey("agency.id"), nullable=False)
    full_name = db.Column(db.String(160), nullable=False)
    username = db.Column(db.String(80), unique=True)
    title = db.Column(db.String(100))
    phone = db.Column(db.String(40))
    email = db.Column(db.String(160))
    address = db.Column(db.String(240))
    is_active = db.Column(db.Boolean, default=True, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    agency = db.relationship("Agency", backref=db.backref("preparers", cascade="all, delete-orphan"))

    @property
    def role(self):
        return "agency"

    @property
    def staff_role(self):
        return "form_preparer"

    def get_id(self):
        return f"agency_preparer:{self.id}"


class AgencyCaseManager(UserMixin, PasswordMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    agency_id = db.Column(db.Integer, db.ForeignKey("agency.id"), nullable=False)
    full_name = db.Column(db.String(160), nullable=False)
    username = db.Column(db.String(80), unique=True)
    phone = db.Column(db.String(40))
    email = db.Column(db.String(160))
    address = db.Column(db.String(240))
    is_active = db.Column(db.Boolean, default=True, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    agency = db.relationship("Agency", backref=db.backref("case_managers", cascade="all, delete-orphan"))

    @property
    def role(self):
        return "agency"

    @property
    def staff_role(self):
        return "case_manager"

    def get_id(self):
        return f"agency_case_manager:{self.id}"


class AgencyCrmPreparer(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    agency_id = db.Column(db.Integer, db.ForeignKey("agency.id"), nullable=False)
    full_name = db.Column(db.String(160), nullable=False)
    phone = db.Column(db.String(40))
    email = db.Column(db.String(160))
    address = db.Column(db.String(240))
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    agency = db.relationship("Agency", backref=db.backref("crm_preparers", cascade="all, delete-orphan"))


class AgencyLawyer(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    agency_id = db.Column(db.Integer, db.ForeignKey("agency.id"), nullable=False)
    first_name = db.Column(db.String(80), nullable=False)
    middle_name = db.Column(db.String(80))
    last_name = db.Column(db.String(80), nullable=False)
    bar_number = db.Column(db.String(80), nullable=False)
    phone = db.Column(db.String(40))
    email = db.Column(db.String(160))
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    agency = db.relationship("Agency", backref=db.backref("lawyers", cascade="all, delete-orphan"))

    @property
    def full_name(self):
        parts = [self.first_name, self.middle_name, self.last_name]
        return " ".join(part for part in parts if part)


class AgencyLawFirm(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    agency_id = db.Column(db.Integer, db.ForeignKey("agency.id"), nullable=False)
    name = db.Column(db.String(180), nullable=False)
    phone = db.Column(db.String(40))
    address = db.Column(db.String(240), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    agency = db.relationship("Agency", backref=db.backref("law_firms", cascade="all, delete-orphan"))


class MotionTemplate(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    agency_id = db.Column(db.Integer, db.ForeignKey("agency.id"), nullable=False)
    name = db.Column(db.String(180), nullable=False, default="Untitled Motion Template")
    motion_title = db.Column(db.String(220), nullable=False, default="MOTION")
    content = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    agency = db.relationship("Agency", backref=db.backref("motion_templates", cascade="all, delete-orphan"))

    @property
    def display_name(self):
        return self.name or f"Motion Template #{self.id}"


class ImmigrationCourt(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(180), nullable=False)
    address_line1 = db.Column(db.String(180))
    address_line2 = db.Column(db.String(180))
    city = db.Column(db.String(100))
    state = db.Column(db.String(2))
    zip_code = db.Column(db.String(20))
    postal_code = db.Column(db.String(20))
    address = db.Column(db.String(240))
    is_active = db.Column(db.Boolean, default=True, nullable=False)

    @property
    def label(self):
        location = ", ".join(part for part in [self.city, self.state] if part)
        return f"{self.name} - {location}" if location else self.name

    @property
    def address_text(self):
        parts = [self.address_line1, self.address_line2]
        city_line = " ".join(part for part in [", ".join(part for part in [self.city, self.state] if part), self.postal_code or self.zip_code] if part)
        parts.append(city_line)
        return "\n".join(part for part in parts if part) or (self.address or "")


class ImmigrationJudge(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(180), nullable=False)
    court_name = db.Column(db.String(180))
    is_active = db.Column(db.Boolean, default=True, nullable=False)

    @property
    def label(self):
        return f"{self.name} - {self.court_name}" if self.court_name else self.name


class OplaOffice(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(180), nullable=False)
    address_line1 = db.Column(db.String(180))
    address_line2 = db.Column(db.String(180))
    city = db.Column(db.String(100))
    state = db.Column(db.String(2))
    postal_code = db.Column(db.String(20))
    address = db.Column(db.String(240))
    phone = db.Column(db.String(40))
    is_active = db.Column(db.Boolean, default=True, nullable=False)

    @property
    def label(self):
        location = ", ".join(part for part in [self.city, self.state] if part)
        return f"{self.name} - {location}" if location else self.name

    @property
    def address_text(self):
        parts = [self.address_line1, self.address_line2]
        city_line = " ".join(part for part in [", ".join(part for part in [self.city, self.state] if part), self.postal_code] if part)
        parts.append(city_line)
        return "\n".join(part for part in parts if part) or (self.address or "")


class MotionDraft(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    agency_id = db.Column(db.Integer, db.ForeignKey("agency.id"), nullable=False)
    template_id = db.Column(db.Integer, db.ForeignKey("motion_template.id"), nullable=False)
    client_id = db.Column(db.Integer, db.ForeignKey("client.id"))
    is_change_of_venue = db.Column(db.Boolean, default=False, nullable=False)
    former_address_line = db.Column(db.String(240))
    former_city_state_zip_country = db.Column(db.String(240))
    current_address_line = db.Column(db.String(240))
    current_city_state_zip_country = db.Column(db.String(240))
    immigration_court = db.Column(db.String(240), nullable=False)
    immigration_court_address = db.Column(db.Text)
    immigration_judge = db.Column(db.String(240), nullable=False)
    opla_office = db.Column(db.String(240), nullable=False)
    opla_address = db.Column(db.Text)
    lawyer_id = db.Column(db.Integer, db.ForeignKey("agency_lawyer.id"))
    law_firm_id = db.Column(db.Integer, db.ForeignKey("agency_law_firm.id"))
    lawyer_name = db.Column(db.String(160))
    lawyer_bar_number = db.Column(db.String(80))
    law_firm_name = db.Column(db.String(180))
    law_firm_phone = db.Column(db.String(40))
    law_firm_address = db.Column(db.Text)
    motion_title = db.Column(db.String(220))
    detention_status = db.Column(db.String(30))
    next_hearing_date = db.Column(db.String(20))
    next_hearing_type = db.Column(db.String(30))
    exhibits_text = db.Column(db.Text)
    rendered_content = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    agency = db.relationship("Agency", backref=db.backref("motion_drafts", cascade="all, delete-orphan"))
    template = db.relationship("MotionTemplate")
    client = db.relationship("Client", foreign_keys=[client_id])
    lawyer = db.relationship("AgencyLawyer")
    law_firm = db.relationship("AgencyLawFirm")
    respondents = db.relationship("MotionRespondent", back_populates="motion", cascade="all, delete-orphan", order_by="MotionRespondent.sort_order")

    @property
    def title(self):
        if self.motion_title:
            return self.motion_title.upper()
        if self.template and self.template.motion_title:
            return self.template.motion_title.upper()
        return f"Motion #{self.id}"


class MotionRespondent(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    motion_id = db.Column(db.Integer, db.ForeignKey("motion_draft.id"), nullable=False)
    first_name = db.Column(db.String(80), nullable=False)
    middle_name = db.Column(db.String(80))
    last_name = db.Column(db.String(80), nullable=False)
    alien_number = db.Column(db.String(40), nullable=False)
    sort_order = db.Column(db.Integer, default=1, nullable=False)

    motion = db.relationship("MotionDraft", back_populates="respondents")

    @property
    def full_name(self):
        parts = [self.first_name, self.middle_name, self.last_name]
        return " ".join(part for part in parts if part)


class Client(UserMixin, PasswordMixin, db.Model):
    id = db.Column(db.Integer, primary_key=True)
    agency_id = db.Column(db.Integer, db.ForeignKey("agency.id"), nullable=False)
    first_name = db.Column(db.String(80), nullable=False)
    middle_name = db.Column(db.String(80))
    last_name = db.Column(db.String(80), nullable=False)
    a_number = db.Column(db.String(40))
    phone = db.Column(db.String(40), nullable=False)
    email = db.Column(db.String(160), nullable=False)
    street_address = db.Column(db.String(180), nullable=False)
    apartment = db.Column(db.String(80))
    city = db.Column(db.String(80), nullable=False)
    state = db.Column(db.String(2), nullable=False)
    zip_code = db.Column(db.String(12), nullable=False)
    username = db.Column(db.String(80), unique=True, nullable=False)
    portal_password = db.Column(db.String(80))
    created_by_role = db.Column(db.String(40))
    created_by_id = db.Column(db.Integer)
    created_by_label = db.Column(db.String(160))
    assigned_to_role = db.Column(db.String(40))
    assigned_to_id = db.Column(db.Integer)
    assigned_to_label = db.Column(db.String(160))
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    agency = db.relationship("Agency", back_populates="clients")
    crm_tags = db.relationship("CrmCaseTag", secondary=client_tag_assignments, order_by="CrmCaseTag.name")
    cases = db.relationship("Case", back_populates="client", cascade="all, delete-orphan")
    crm_cases = db.relationship("CrmCase", back_populates="client", cascade="all, delete-orphan")
    crm_invoices = db.relationship("CrmInvoice", back_populates="client", cascade="all, delete-orphan")
    crm_appointments = db.relationship("CrmAppointment", back_populates="client", cascade="all, delete-orphan")
    crm_documents = db.relationship("CrmClientDocument", back_populates="client", cascade="all, delete-orphan")
    crm_notes = db.relationship("CrmClientNote", back_populates="client", cascade="all, delete-orphan", order_by="CrmClientNote.created_at.desc()")
    crm_activity_logs = db.relationship("CrmClientActivityLog", back_populates="client", cascade="all, delete-orphan", order_by="CrmClientActivityLog.created_at.desc()")
    message_thread = db.relationship("MessageThread", back_populates="client", uselist=False, cascade="all, delete-orphan")
    message_assignment_logs = db.relationship("MessageAssignmentLog", back_populates="client", cascade="all, delete-orphan", order_by="MessageAssignmentLog.created_at.desc()")

    @property
    def role(self):
        return "client"

    def get_id(self):
        return f"client:{self.id}"

    @property
    def full_name(self):
        parts = [self.first_name, self.middle_name, self.last_name]
        return " ".join(part for part in parts if part)

    @property
    def display_address(self):
        unit = f", {self.apartment}" if self.apartment else ""
        return f"{self.street_address}{unit}, {self.city}, {self.state} {self.zip_code}"


class MessageThread(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    agency_id = db.Column(db.Integer, db.ForeignKey("agency.id"), nullable=False, index=True)
    client_id = db.Column(db.Integer, db.ForeignKey("client.id"), nullable=False, unique=True, index=True)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)
    last_message_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False, index=True)

    agency = db.relationship("Agency")
    client = db.relationship("Client", back_populates="message_thread")
    messages = db.relationship("Message", back_populates="thread", cascade="all, delete-orphan", order_by="Message.created_at.asc()")


class Message(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    thread_id = db.Column(db.Integer, db.ForeignKey("message_thread.id"), nullable=False, index=True)
    agency_id = db.Column(db.Integer, db.ForeignKey("agency.id"), nullable=False, index=True)
    client_id = db.Column(db.Integer, db.ForeignKey("client.id"), nullable=False, index=True)
    sender_role = db.Column(db.String(40), nullable=False)
    sender_id = db.Column(db.Integer, nullable=False)
    sender_label = db.Column(db.String(160), nullable=False)
    body = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False, index=True)
    read_at = db.Column(db.DateTime)

    thread = db.relationship("MessageThread", back_populates="messages")
    agency = db.relationship("Agency")
    client = db.relationship("Client")


class MessageAssignmentLog(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    agency_id = db.Column(db.Integer, db.ForeignKey("agency.id"), nullable=False, index=True)
    client_id = db.Column(db.Integer, db.ForeignKey("client.id"), nullable=False, index=True)
    from_role = db.Column(db.String(40))
    from_id = db.Column(db.Integer)
    from_label = db.Column(db.String(160))
    to_role = db.Column(db.String(40), nullable=False)
    to_id = db.Column(db.Integer, nullable=False)
    to_label = db.Column(db.String(160), nullable=False)
    reason = db.Column(db.String(240), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    agency = db.relationship("Agency")
    client = db.relationship("Client", back_populates="message_assignment_logs")


class Case(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    agency_id = db.Column(db.Integer, db.ForeignKey("agency.id"), nullable=False)
    client_id = db.Column(db.Integer, db.ForeignKey("client.id"), nullable=False)
    case_type = db.Column(db.String(40), nullable=False)
    status = db.Column(db.String(80), default="Created", nullable=False)
    progress_percentage = db.Column(db.Integer, default=0, nullable=False)
    translator_id = db.Column(db.Integer, db.ForeignKey("agency_translator.id"))
    preparer_id = db.Column(db.Integer, db.ForeignKey("agency_preparer.id"))
    notes = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    agency = db.relationship("Agency", back_populates="cases")
    client = db.relationship("Client", back_populates="cases")
    answers = db.relationship("CaseAnswer", back_populates="case", cascade="all, delete-orphan")
    documents = db.relationship("CaseDocument", back_populates="case", cascade="all, delete-orphan")
    generated_forms = db.relationship("GeneratedForm", back_populates="case", cascade="all, delete-orphan")
    translator = db.relationship("AgencyTranslator")
    preparer = db.relationship("AgencyPreparer")


class CaseQuestion(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    case_type = db.Column(db.String(40), nullable=False)
    prompt = db.Column(db.String(255), nullable=False)
    prompt_es = db.Column(db.Text)
    prompt_en = db.Column(db.Text)
    prompt_ht = db.Column(db.Text)
    field_key = db.Column(db.String(80), nullable=False)
    input_type = db.Column(db.String(30), default="text", nullable=False)
    render_mode = db.Column(db.String(30), default="normal", nullable=False)
    render_box_count = db.Column(db.Integer, default=0, nullable=False)
    pdf_page_number = db.Column(db.Integer)
    pdf_x = db.Column(db.Numeric(10, 2))
    pdf_y = db.Column(db.Numeric(10, 2))
    pdf_width = db.Column(db.Numeric(10, 2))
    pdf_height = db.Column(db.Numeric(10, 2))
    sort_order = db.Column(db.Integer, default=0, nullable=False)
    required = db.Column(db.Boolean, default=True, nullable=False)
    client_visible = db.Column(db.Boolean, default=True, nullable=False)
    show_if_question_id = db.Column(db.Integer, db.ForeignKey("case_question.id"))
    show_if_operator = db.Column(db.String(30), default="equals", nullable=False)
    show_if_value = db.Column(db.String(255))

    show_if_question = db.relationship("CaseQuestion", remote_side=[id])
    placements = db.relationship("PdfQuestionPlacement", back_populates="question", cascade="all, delete-orphan")

    __table_args__ = (db.UniqueConstraint("case_type", "field_key", name="uq_case_question_key"),)


class PdfQuestionPlacement(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    question_id = db.Column(db.Integer, db.ForeignKey("case_question.id"), nullable=False)
    page_number = db.Column(db.Integer, nullable=False)
    x = db.Column(db.Numeric(10, 2), nullable=False)
    y = db.Column(db.Numeric(10, 2), nullable=False)
    width = db.Column(db.Numeric(10, 2), nullable=False, default=120)
    height = db.Column(db.Numeric(10, 2), nullable=False, default=18)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    question = db.relationship("CaseQuestion", back_populates="placements")


class PdfManualField(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    template_id = db.Column(db.Integer, db.ForeignKey("form_template.id"), nullable=False)
    label = db.Column(db.String(180), nullable=False)
    render_mode = db.Column(db.String(30), default="normal", nullable=False)
    render_box_count = db.Column(db.Integer, default=0, nullable=False)
    page_number = db.Column(db.Integer, nullable=False)
    x = db.Column(db.Numeric(10, 2), nullable=False)
    y = db.Column(db.Numeric(10, 2), nullable=False)
    width = db.Column(db.Numeric(10, 2), nullable=False, default=120)
    height = db.Column(db.Numeric(10, 2), nullable=False, default=18)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    template = db.relationship("FormTemplate")


class CaseAnswer(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    case_id = db.Column(db.Integer, db.ForeignKey("case.id"), nullable=False)
    question_id = db.Column(db.Integer, db.ForeignKey("case_question.id"), nullable=False)
    answer_text = db.Column(db.Text)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    case = db.relationship("Case", back_populates="answers")
    question = db.relationship("CaseQuestion")

    __table_args__ = (db.UniqueConstraint("case_id", "question_id", name="uq_case_answer_question"),)


class CasePdfManualValue(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    case_id = db.Column(db.Integer, db.ForeignKey("case.id"), nullable=False)
    manual_field_id = db.Column(db.Integer, db.ForeignKey("pdf_manual_field.id"), nullable=False)
    value_text = db.Column(db.Text)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    case = db.relationship("Case")
    manual_field = db.relationship("PdfManualField")

    __table_args__ = (db.UniqueConstraint("case_id", "manual_field_id", name="uq_case_manual_pdf_value"),)


class CasePdfFieldValue(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    case_id = db.Column(db.Integer, db.ForeignKey("case.id"), nullable=False)
    pdf_field_id = db.Column(db.Integer, db.ForeignKey("pdf_field.id"), nullable=False)
    value_text = db.Column(db.Text)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    case = db.relationship("Case")
    pdf_field = db.relationship("PdfField")

    __table_args__ = (db.UniqueConstraint("case_id", "pdf_field_id", name="uq_case_pdf_field_value"),)


class AgencyDocument(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    agency_id = db.Column(db.Integer, db.ForeignKey("agency.id"), nullable=False)
    original_filename = db.Column(db.String(255), nullable=False)
    stored_filename = db.Column(db.String(255), nullable=False)
    uploaded_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    agency = db.relationship("Agency", back_populates="documents")


class CaseDocument(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    case_id = db.Column(db.Integer, db.ForeignKey("case.id"), nullable=False)
    uploaded_by_role = db.Column(db.String(20), nullable=False)
    original_filename = db.Column(db.String(255), nullable=False)
    stored_filename = db.Column(db.String(255), nullable=False)
    document_type = db.Column(db.String(80), default="Upload", nullable=False)
    uploaded_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    case = db.relationship("Case", back_populates="documents")


class GeneratedForm(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    case_id = db.Column(db.Integer, db.ForeignKey("case.id"), nullable=False)
    filename = db.Column(db.String(255), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    case = db.relationship("Case", back_populates="generated_forms")


class CrmCase(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    agency_id = db.Column(db.Integer, db.ForeignKey("agency.id"), nullable=False)
    client_id = db.Column(db.Integer, db.ForeignKey("client.id"), nullable=False)
    title = db.Column(db.String(140), nullable=False)
    status = db.Column(db.String(60), default="Open", nullable=False)
    price = db.Column(db.Numeric(10, 2), default=0, nullable=False)
    case_manager_id = db.Column(db.Integer, db.ForeignKey("agency_case_manager.id"))
    form_preparer_id = db.Column(db.Integer, db.ForeignKey("agency_preparer.id"))
    tag_id = db.Column(db.Integer, db.ForeignKey("crm_case_tag.id"))
    form_filler_case_id = db.Column(db.Integer, db.ForeignKey("case.id"))
    opened_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    completed_at = db.Column(db.DateTime)
    tracking_number = db.Column(db.String(80))
    notes = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    agency = db.relationship("Agency", backref=db.backref("crm_cases", cascade="all, delete-orphan"))
    client = db.relationship("Client", back_populates="crm_cases")
    case_manager = db.relationship("AgencyCaseManager")
    form_preparer = db.relationship("AgencyPreparer")
    tag = db.relationship("CrmCaseTag")
    form_filler_case = db.relationship("Case", foreign_keys=[form_filler_case_id])
    questionnaire_links = db.relationship("CrmCaseQuestionnaire", back_populates="crm_case", cascade="all, delete-orphan")
    invoices = db.relationship("CrmInvoice", back_populates="case", cascade="all, delete-orphan")
    appointments = db.relationship("CrmAppointment", back_populates="case", cascade="all, delete-orphan")
    documents = db.relationship("CrmClientDocument", back_populates="case")
    note_entries = db.relationship("CrmCaseNote", back_populates="case", cascade="all, delete-orphan", order_by="CrmCaseNote.created_at.desc()")
    status_history = db.relationship("CrmCaseStatusHistory", back_populates="case", cascade="all, delete-orphan", order_by="CrmCaseStatusHistory.changed_at.desc()")


class CrmCaseQuestionnaire(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    agency_id = db.Column(db.Integer, db.ForeignKey("agency.id"), nullable=False)
    crm_case_id = db.Column(db.Integer, db.ForeignKey("crm_case.id"), nullable=False)
    form_filler_case_id = db.Column(db.Integer, db.ForeignKey("case.id"), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    agency = db.relationship("Agency")
    crm_case = db.relationship("CrmCase", back_populates="questionnaire_links")
    form_filler_case = db.relationship("Case")

    __table_args__ = (db.UniqueConstraint("crm_case_id", "form_filler_case_id", name="uq_crm_case_questionnaire"),)


class CrmLead(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    agency_id = db.Column(db.Integer, db.ForeignKey("agency.id"), nullable=False, index=True)
    submission_id = db.Column(db.String(32), nullable=False, unique=True)
    name = db.Column(db.String(120), nullable=False)
    email = db.Column(db.String(160))
    phone = db.Column(db.String(32))
    topic = db.Column(db.String(24), nullable=False)
    intake_ciphertext = db.Column(db.Text)
    consent_version = db.Column(db.String(20))
    consented_at = db.Column(db.DateTime)
    tag = db.Column(db.String(20), nullable=False, default="New")
    created_at = db.Column(db.DateTime, nullable=False, default=datetime.utcnow)
    assigned_case_manager_id = db.Column(db.Integer, db.ForeignKey("agency_case_manager.id", ondelete="SET NULL"))
    assigned_at = db.Column(db.DateTime)
    follow_up_from = db.Column(db.Date)
    follow_up_count = db.Column(db.Integer, nullable=False, default=0)
    converted_at = db.Column(db.DateTime)
    converted_client_id = db.Column(db.Integer, db.ForeignKey("client.id", ondelete="SET NULL"))

    agency = db.relationship("Agency", backref=db.backref("crm_leads", cascade="all, delete-orphan"))
    assigned_case_manager = db.relationship("AgencyCaseManager")
    converted_client = db.relationship("Client")
    notes = db.relationship("CrmLeadNote", cascade="all, delete-orphan")
    tasks = db.relationship("CrmLeadTask", cascade="all, delete-orphan")


class CrmLeadNote(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    lead_id = db.Column(db.Integer, db.ForeignKey("crm_lead.id"), nullable=False, index=True)
    case_manager_id = db.Column(db.Integer, db.ForeignKey("agency_case_manager.id", ondelete="SET NULL"))
    author_label = db.Column(db.String(160), nullable=False)
    kind = db.Column(db.String(20), nullable=False)
    body = db.Column(db.Text, nullable=False)
    created_at = db.Column(db.DateTime, nullable=False)


class CrmLeadTask(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    lead_id = db.Column(db.Integer, db.ForeignKey("crm_lead.id"), nullable=False, index=True)
    title = db.Column(db.String(120), nullable=False)
    description = db.Column(db.Text, nullable=False)
    due_on = db.Column(db.Date, nullable=False)
    is_automatic = db.Column(db.Boolean, nullable=False, default=False)
    created_by_label = db.Column(db.String(280))
    created_at = db.Column(db.DateTime, nullable=False)
    alerted_at = db.Column(db.DateTime)
    completed_at = db.Column(db.DateTime)
    cancelled_at = db.Column(db.DateTime)

    @property
    def creator_label(self):
        return "System" if self.is_automatic else (self.created_by_label or "Not recorded")


class CrmCaseTag(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    agency_id = db.Column(db.Integer, db.ForeignKey("agency.id"), nullable=False)
    name = db.Column(db.String(80), nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    agency = db.relationship("Agency", backref=db.backref("crm_case_tags", cascade="all, delete-orphan"))


class AgencyCrmCaseType(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    agency_id = db.Column(db.Integer, db.ForeignKey("agency.id"), nullable=False)
    name = db.Column(db.String(140), nullable=False)
    purpose = db.Column(db.String(220))
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    agency = db.relationship("Agency", backref=db.backref("crm_case_types", cascade="all, delete-orphan"))

    __table_args__ = (db.UniqueConstraint("agency_id", "name", name="uq_agency_crm_case_type_name"),)

    @property
    def label(self):
        if self.purpose and self.purpose.strip() and self.purpose.strip() != self.name:
            return f"{self.name} - {self.purpose}"
        return self.name


class CrmCaseStatusHistory(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    agency_id = db.Column(db.Integer, db.ForeignKey("agency.id"), nullable=False)
    case_id = db.Column(db.Integer, db.ForeignKey("crm_case.id"), nullable=False)
    status = db.Column(db.String(60), nullable=False)
    tracking_number = db.Column(db.String(80))
    changed_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    agency = db.relationship("Agency")
    case = db.relationship("CrmCase", back_populates="status_history")


class Notification(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    agency_id = db.Column(db.Integer, db.ForeignKey("agency.id"), nullable=False, index=True)
    recipient_role = db.Column(db.String(40), nullable=False, index=True)
    recipient_id = db.Column(db.Integer, nullable=False, index=True)
    sender_label = db.Column(db.String(160), default="System", nullable=False)
    notification_type = db.Column(db.String(60), default="system", nullable=False)
    message = db.Column(db.Text, nullable=False)
    case_id = db.Column(db.Integer, db.ForeignKey("crm_case.id", ondelete="SET NULL"))
    client_id = db.Column(db.Integer, db.ForeignKey("client.id", ondelete="SET NULL"))
    survey_id = db.Column(db.Integer, db.ForeignKey("crm_survey.id", ondelete="SET NULL"))
    lead_id = db.Column(db.Integer, db.ForeignKey("crm_lead.id", ondelete="SET NULL"))
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False, index=True)
    read_at = db.Column(db.DateTime)

    agency = db.relationship("Agency")
    case = db.relationship("CrmCase")
    client = db.relationship("Client")
    survey = db.relationship("CrmSurvey")
    lead = db.relationship("CrmLead")

    @property
    def is_unread(self):
        return self.read_at is None


class CrmSurvey(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    agency_id = db.Column(db.Integer, db.ForeignKey("agency.id"), nullable=False, index=True)
    case_id = db.Column(db.Integer, db.ForeignKey("crm_case.id"), nullable=False, unique=True, index=True)
    client_id = db.Column(db.Integer, db.ForeignKey("client.id"), nullable=False, index=True)
    token = db.Column(db.String(96), nullable=False, unique=True, index=True)
    case_manager_name = db.Column(db.String(160))
    invited_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    email_sent_at = db.Column(db.DateTime)
    email_error = db.Column(db.Text)
    submitted_at = db.Column(db.DateTime)
    overall_satisfaction = db.Column(db.Integer)
    communication_rating = db.Column(db.Integer)
    process_clarity_rating = db.Column(db.Integer)
    recommendation_rating = db.Column(db.Integer)
    comments = db.Column(db.Text)

    agency = db.relationship("Agency")
    case = db.relationship("CrmCase")
    client = db.relationship("Client")

    @property
    def is_completed(self):
        return self.submitted_at is not None


class CrmInvoice(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    agency_id = db.Column(db.Integer, db.ForeignKey("agency.id"), nullable=False)
    client_id = db.Column(db.Integer, db.ForeignKey("client.id"), nullable=False)
    case_id = db.Column(db.Integer, db.ForeignKey("crm_case.id"), nullable=False)
    invoice_number = db.Column(db.String(32), nullable=False, index=True)
    issue_date = db.Column(db.Date, default=date.today, nullable=False)
    due_date = db.Column(db.Date)
    description = db.Column(db.Text)
    subtotal = db.Column(db.Numeric(10, 2), default=0, nullable=False)
    discount = db.Column(db.Numeric(10, 2), default=0, nullable=False)
    total = db.Column(db.Numeric(10, 2), default=0, nullable=False)
    paid_amount = db.Column(db.Numeric(10, 2), default=0, nullable=False)
    status = db.Column(db.String(30), default="Unpaid", nullable=False)
    notes = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    agency = db.relationship("Agency", backref=db.backref("crm_invoices", cascade="all, delete-orphan"))
    client = db.relationship("Client", back_populates="crm_invoices")
    case = db.relationship("CrmCase", back_populates="invoices")
    activities = db.relationship("CrmInvoiceActivity", back_populates="invoice", cascade="all, delete-orphan", order_by="CrmInvoiceActivity.activity_date.desc(), CrmInvoiceActivity.created_at.desc()")

    @property
    def balance_due(self):
        return (self.total or 0) - (self.paid_amount or 0)


class CrmAppointment(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    agency_id = db.Column(db.Integer, db.ForeignKey("agency.id"), nullable=False)
    client_id = db.Column(db.Integer, db.ForeignKey("client.id"), nullable=False)
    case_id = db.Column(db.Integer, db.ForeignKey("crm_case.id"), nullable=False)
    title = db.Column(db.String(180), nullable=False)
    appointment_type = db.Column(db.String(80))
    start_at = db.Column(db.DateTime, nullable=False)
    end_at = db.Column(db.DateTime)
    location = db.Column(db.String(240))
    status = db.Column(db.String(40), default="Scheduled", nullable=False)
    notes = db.Column(db.Text)
    author_label = db.Column(db.String(160))
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    agency = db.relationship("Agency", backref=db.backref("crm_appointments", cascade="all, delete-orphan"))
    client = db.relationship("Client", back_populates="crm_appointments")
    case = db.relationship("CrmCase", back_populates="appointments")
    note_entries = db.relationship("CrmAppointmentNote", back_populates="appointment", cascade="all, delete-orphan", order_by="CrmAppointmentNote.created_at.desc()")


class CrmCaseNote(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    agency_id = db.Column(db.Integer, db.ForeignKey("agency.id"), nullable=False)
    case_id = db.Column(db.Integer, db.ForeignKey("crm_case.id"), nullable=False)
    note_text = db.Column(db.Text, nullable=False)
    author_label = db.Column(db.String(160))
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    agency = db.relationship("Agency")
    case = db.relationship("CrmCase", back_populates="note_entries")


class CrmAppointmentNote(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    agency_id = db.Column(db.Integer, db.ForeignKey("agency.id"), nullable=False)
    appointment_id = db.Column(db.Integer, db.ForeignKey("crm_appointment.id"), nullable=False)
    note_text = db.Column(db.Text, nullable=False)
    author_label = db.Column(db.String(160))
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    agency = db.relationship("Agency")
    appointment = db.relationship("CrmAppointment", back_populates="note_entries")


class CrmClientNote(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    agency_id = db.Column(db.Integer, db.ForeignKey("agency.id"), nullable=False)
    client_id = db.Column(db.Integer, db.ForeignKey("client.id"), nullable=False)
    note_text = db.Column(db.Text, nullable=False)
    author_label = db.Column(db.String(160))
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    agency = db.relationship("Agency")
    client = db.relationship("Client", back_populates="crm_notes")


class CrmClientActivityLog(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    agency_id = db.Column(db.Integer, db.ForeignKey("agency.id"), nullable=False)
    client_id = db.Column(db.Integer, db.ForeignKey("client.id"), nullable=False)
    user_label = db.Column(db.String(160), nullable=False)
    action = db.Column(db.String(120), nullable=False)
    details = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    agency = db.relationship("Agency")
    client = db.relationship("Client", back_populates="crm_activity_logs")


class CrmInvoiceActivity(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    agency_id = db.Column(db.Integer, db.ForeignKey("agency.id"), nullable=False)
    invoice_id = db.Column(db.Integer, db.ForeignKey("crm_invoice.id"), nullable=False)
    activity_type = db.Column(db.String(30), nullable=False)
    payment_method = db.Column(db.String(20))
    recorded_by_id = db.Column(db.String(80))
    recorded_by_label = db.Column(db.String(255))
    amount = db.Column(db.Numeric(10, 2), default=0, nullable=False)
    activity_date = db.Column(db.Date, default=date.today, nullable=False)
    description = db.Column(db.String(240))
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    agency = db.relationship("Agency")
    invoice = db.relationship("CrmInvoice", back_populates="activities")


class CrmClientDocument(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    agency_id = db.Column(db.Integer, db.ForeignKey("agency.id"), nullable=False)
    client_id = db.Column(db.Integer, db.ForeignKey("client.id"), nullable=False)
    case_id = db.Column(db.Integer, db.ForeignKey("crm_case.id"))
    original_filename = db.Column(db.String(255), nullable=False)
    stored_filename = db.Column(db.String(255), nullable=False)
    document_type = db.Column(db.String(80), default="Client document", nullable=False)
    description = db.Column(db.String(240))
    uploaded_by_role = db.Column(db.String(40), default="agency", nullable=False)
    uploaded_by_label = db.Column(db.String(160))
    client_visible = db.Column(db.Boolean, default=False, nullable=False)
    uploaded_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    agency = db.relationship("Agency", backref=db.backref("crm_documents", cascade="all, delete-orphan"))
    client = db.relationship("Client", back_populates="crm_documents")
    case = db.relationship("CrmCase", back_populates="documents")


class JoinderClient(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    agency_id = db.Column(db.Integer, db.ForeignKey("agency.id"), nullable=False)
    primary_client_id = db.Column(db.Integer, db.ForeignKey("joinder_client.id"))
    case_manager_id = db.Column(db.Integer, db.ForeignKey("agency_case_manager.id"))
    alien_number = db.Column(db.String(40), nullable=False)
    first_name = db.Column(db.String(80), nullable=False)
    last_name = db.Column(db.String(80), nullable=False)
    phone = db.Column(db.String(40))
    email = db.Column(db.String(160))
    address = db.Column(db.String(180))
    city = db.Column(db.String(80))
    state = db.Column(db.String(2))
    contract_value = db.Column(db.Numeric(10, 2), default=0, nullable=False)
    status = db.Column(db.String(40), default="New", nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    agency = db.relationship("Agency", backref=db.backref("joinder_clients", cascade="all, delete-orphan"))
    case_manager = db.relationship("AgencyCaseManager")
    primary_client = db.relationship("JoinderClient", remote_side=[id], backref=db.backref("dependents", cascade="all"))
    documents = db.relationship("JoinderDocument", back_populates="client", cascade="all, delete-orphan", order_by="JoinderDocument.uploaded_at.desc()")
    notes = db.relationship("JoinderNote", back_populates="client", cascade="all, delete-orphan", order_by="JoinderNote.created_at.desc()")
    activity_logs = db.relationship("JoinderActivityLog", back_populates="client", cascade="all, delete-orphan", order_by="JoinderActivityLog.created_at.desc()")

    @property
    def full_name(self):
        return " ".join(part for part in [self.first_name, self.last_name] if part)

    @property
    def display_address(self):
        return ", ".join(part for part in [self.address, self.city, self.state] if part)

    @property
    def root_client(self):
        return self.primary_client or self


class JoinderDocument(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    agency_id = db.Column(db.Integer, db.ForeignKey("agency.id"), nullable=False)
    client_id = db.Column(db.Integer, db.ForeignKey("joinder_client.id"), nullable=False)
    original_filename = db.Column(db.String(255), nullable=False)
    stored_filename = db.Column(db.String(255), nullable=False)
    description = db.Column(db.String(240))
    uploaded_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    agency = db.relationship("Agency")
    client = db.relationship("JoinderClient", back_populates="documents")


class JoinderNote(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    agency_id = db.Column(db.Integer, db.ForeignKey("agency.id"), nullable=False)
    client_id = db.Column(db.Integer, db.ForeignKey("joinder_client.id"), nullable=False)
    note_text = db.Column(db.Text, nullable=False)
    created_by = db.Column(db.String(160))
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    agency = db.relationship("Agency")
    client = db.relationship("JoinderClient", back_populates="notes")


class JoinderActivityLog(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    agency_id = db.Column(db.Integer, db.ForeignKey("agency.id"), nullable=False)
    client_id = db.Column(db.Integer, db.ForeignKey("joinder_client.id"), nullable=False)
    user_label = db.Column(db.String(160), nullable=False)
    action = db.Column(db.String(80), nullable=False)
    detail = db.Column(db.Text)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    agency = db.relationship("Agency")
    client = db.relationship("JoinderClient", back_populates="activity_logs")


class KnowledgeBaseModule(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(140), nullable=False)
    description = db.Column(db.Text)
    sort_order = db.Column(db.Integer, default=0, nullable=False)
    is_active = db.Column(db.Boolean, default=True, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    topics = db.relationship(
        "KnowledgeBaseTopic",
        back_populates="module",
        cascade="all, delete-orphan",
        order_by="KnowledgeBaseTopic.sort_order",
    )


class KnowledgeBaseTopic(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    module_id = db.Column(db.Integer, db.ForeignKey("knowledge_base_module.id"), nullable=False)
    title = db.Column(db.String(180), nullable=False)
    description = db.Column(db.Text)
    sort_order = db.Column(db.Integer, default=0, nullable=False)
    pdf_original_filename = db.Column(db.String(255))
    pdf_stored_filename = db.Column(db.String(255))
    is_active = db.Column(db.Boolean, default=True, nullable=False)
    created_at = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    updated_at = db.Column(db.DateTime, default=datetime.utcnow, onupdate=datetime.utcnow, nullable=False)

    module = db.relationship("KnowledgeBaseModule", back_populates="topics")


class ActiveSession(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, nullable=False)
    role = db.Column(db.String(20), nullable=False)
    agency_id = db.Column(db.Integer, db.ForeignKey("agency.id"))
    ip_address = db.Column(db.String(80), nullable=False)
    login_time = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)
    last_activity = db.Column(db.DateTime, default=datetime.utcnow, nullable=False)

    @classmethod
    def active_window(cls):
        return datetime.utcnow() - timedelta(hours=8)
