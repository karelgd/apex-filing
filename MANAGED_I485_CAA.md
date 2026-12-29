# Managed I-485 CAA

The selectable label is `i485 CAA v.09.18.2026`. The pinned blank PDF is the
user-supplied 09/18/26 edition, not an automatically downloaded edition. No data
from the example completed application is included in this feature or assets.

## Client intake

- English/Spanish labels follow the existing client language preference.
- Vertical section navigation, percentage progress, saved answers and resume.
- Related names, address components, entry documents, parents and contact data
  are collected in grouped screens.
- Other addresses, employment/education periods, prior marriages, children and
  organizations use count-driven blocks on a single screen per history.
- Current spouse, mailing address, foreign address/work and follow-up explanations
  are conditional. Inactive saved answers are retained but excluded from PDFs.
- The CAA filing basis is explicit; choosing it does not determine eligibility.
- Visa denial, immigration court (including prior/expedited proceedings), relief
  such as asylum, arrest/citation/detention anywhere, and crimes anywhere are
  asked directly. Positive disclosures require details before generation.

## Agency review

Hidden Yes/No questions from PDF page 14 onward are proposed No answers, not
verified client responses. They are visible and editable in agency review. A
positive crime disclosure suppresses default negatives in the criminal section.
Agency confirmation of the category, proposed/omitted answers and disclosures
is required on every final download. Staff can edit individual answers; a new
positive staff answer requires saving, then entering its explanation. Conditional
or inapplicable answers can be left blank by clearing the review selection.

No blanket criminal eligibility inference or CAA eligibility decision is made.
Agency review must address questions not established by the short screen, such
as citations, family-related conduct, future intent and other ineligibility grounds.

Positive explanations go to page 24 with page/part/item references. Additional
records and long explanations continue on attached Part 14 pages. Text is wrapped,
not silently truncated. Comb fields use centered character appearances. PDFs
remain editable. Signatures and signature dates are not fabricated. No new AI
translation or provider data sharing is enabled by this workflow.

## Installation

Run `tools/install_managed_i485.py` with the hosted virtualenv after pulling the
code, then reload the Apex application. It makes a private SQLite backup, installs
the new questions idempotently, and sets all other templates except the managed
I-589 edition inactive. Existing cases, answers and PDFs are not deleted or migrated.
Retired templates disappear from new-case dropdowns and the active catalogue.

For a future edition, build and review a new pinned schema; do not replace this
edition's PDF while existing cases depend on it. The importer rejects nonblank
source form fields and checks the edition and page count.
