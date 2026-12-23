# Managed Form Editions

Agency previews reuse a worker-local PDF for up to five minutes, keyed by agency,
case, all saved answers (including workflow data), client identity and source
asset versions. The cache holds at most eight PDFs / 16 MiB; concurrent requests
for the same draft share generation. Authorization runs before cache access.
HTTP responses remain no-store. The review tab retains loaded page images in
memory, preloads the next page, and discards them when leaving; saving review
edits loads a new tab state and changed answers force a fresh server draft.

Client narrative questions keep their yes/no controls and conditional explanations
on one page. The shared travel/foreign-status explanation appears when either
control is yes; ongoing organization participation also depends on the original
membership answer. Hidden explanations retain saved values but are omitted from
the PDF when inapplicable. Family-assistance and third-party-preparer questions
and their dependent details are agency-only, not client questionnaire steps.
The third-party-preparer answer is always Yes for agency-assisted applications.
The preparer decision and applicant signature-date inputs are not editable review
questions. Agency PDF generation stamps and saves the current America/New_York
date in the applicant date box (and applicable supplement date boxes); previews
retain the last generated date. This does not apply an applicant signature.

I-589 edition 07/28/26 is packaged as `I-589-20260728`. The supplied blank PDF
and its explicit field catalogue live in `assets/managed_forms/`. The catalogue
is built during development, reviewed and checked in. No field detection runs
when a case is created, reviewed or generated.

The Apex Form Library is read-only. Former upload/builder endpoints return 410.
Other existing form editions continue through their existing questionnaire flow.
The managed edition is selected during CRM case creation. It supports client
single-question saving, agency review, rendered filled-page preview, editing and
download. Preview responses are private and uncached. Generation is restricted
by existing case access and Form Filler download permissions.

Installation is additive: it does not relabel, delete or migrate existing cases,
answers, uploaded source PDFs or generated documents. New CRM assignments prefer
the managed edition over the legacy I-589. Existing I-589 cases retain their
original questionnaire and mappings. Do not rename catalogue keys once deployed.

All source widgets are accounted for by either a question or an exclusion.
Barcodes are preserved. Signature widgets and interview/hearing fields stay
blank; generating a PDF is not signing or filing an application. Agency preparer
fields are not sent to the client. Long answers are retained in referenced
continuation sheets rather than truncated. The generated PDF remains fillable.

Client presentation uses one question at a time with a vertical sidebar, saved
answer markers and a filled percentage bar. The current session remembers where
to resume; without it, reopening defaults to the first unanswered question.
The existing view-language selector switches prompts, choices and buttons between
English and Spanish without translating or changing the stored answer values.
`managed_i589_content.py` provides explicit bilingual wording for all client
questions. It sends no client information to an external translation service.
Government-only fields are hidden and kept blank. Separate yes/no PDF widgets
are presented as one question while preserving their old keys and saved values.

## Deployment

Client address steps group the current U.S. residence, mailing address and each
address-history row into a single mini-form. Component IDs, stored answers and
PDF mappings are unchanged. Old component links/resume positions resolve to their
address step. Apartment and in-care-of fields are optional for progress tracking;
incomplete addresses can be saved and resumed. History rows retain country and
province inputs for non-U.S. addresses.

Question wording is maintained in English and Spanish independently from PDF
field labels. Client prompts use direct questions rather than form-section
prefixes. A phone step accepts one U.S. number and stores its area code and local
number separately in the original answer records. Existing split values and old
component links remain supported. Invalid phone input is shown with a bilingual
inline error without overwriting saved answers.

`managed_i589_workflow.py` controls conditional follow-ups and repeated rows.
Marital status, child count/location, mailing address, U.S. entry count,
residence/school/job/sibling counts, deceased relatives, yes/no explanations,
family assistance, preparer details and optional additional information determine
which questions are presented. Progress and save/resume use the active steps.
The redundant unmarried checkbox and repeated supplement identity headers are
derived automatically. Navigation counts are whole numbers up to 100; invalid
counts are rejected explicitly, never silently truncated on submission.

Helper answers and overflow rows use a private JSON `CaseAnswer` attached to
`i589_workflow`. Installation adds this question without a schema change. No
existing answer IDs or PDF field names change. Old cases infer used rows until
the corresponding new helper is answered. Inapplicable saved answers remain
dormant so they can be restored if a parent answer changes back, but they are
excluded from agency review and PDF output while inapplicable. Extra children,
entries, addresses, schools, jobs, siblings and helpers are included on labeled
continuation pages after the PDF's built-in rows run out. The first six children
and first three entries keep their existing official PDF mappings.

The five-year residence history is one client step containing the requested
number of address blocks, with the current address first. Every block retains
its original individual answer IDs or overflow keys. Old address-row links and
partially completed forms resolve to this combined step without clearing fields.
The pre-U.S. address includes an inline persecution-country Yes/No question. Yes
leaves the second PDF address row blank; No shows the separate
address question. Previously saved separate-address answers remain dormant when
Yes is selected, and return if the decision changes to No.
Identical saved addresses (ignoring case and whitespace) are also printed only
once, without deleting the saved second address or its dates.

School history also uses one client step with one block per school, ordered most
recent first. Each block saves its name, type, address and attendance dates in
the original answer/PDF fields. Schools beyond the four built-in rows use the
existing continuation mechanism. Old school-field links resolve to this page;
reducing the count preserves hidden answers and zero schools skips the page.

Work history follows the same layout: one page with one workplace block per job
reported for the last five years, current/most recent first. Employer/address,
occupation and dates retain their original mappings; jobs beyond the three PDF
rows use continuation pages. Zero jobs skips the page and old field links reopen
the grouped page without clearing saved data.

Siblings are collected on one page with one block per sibling, including deceased
siblings. Location appears inline when No is selected for deceased, without an
extra navigation step. Full names, birthplaces and deceased flags retain their
individual mappings; locations for deceased siblings stay out of the PDF. Extra
siblings use continuation pages, and zero siblings skips the grouped page.

```bash
cd ~/apex-filing
git pull --ff-only
~/.virtualenvs/apex-filing/bin/python tools/install_managed_forms.py
```

Then reload the Apex web application. No schema migration is required. Run the
installer again safely to restore the managed catalogue without deleting answers.
Keep database backups as part of the normal deployment procedure.

## Future editions

USCIS publishes official PDFs and edition announcements at:
- https://www.uscis.gov/i-589
- https://www.uscis.gov/forms/forms-updates
- https://developer.uscis.gov/get-started/introduction

No supported public form-question/mapping API was established during this work.
The developer portal has a separate API onboarding process; do not assume it
provides downloadable form mappings. An edition notification can prompt a new
reviewed code release. Never automatically replace a live PDF solely because its
download URL changed: names, options, signatures and answer placement must be
verified and old cases must remain reproducible.

## Verification

`tests/test_managed_forms.py` covers field coverage, repeatable installation,
CRM assignment, legacy-answer preservation, client saving, agency edits,
canonical PDF values, checkbox state, continuations, private preview, access
isolation, CSRF, and removal of builder endpoints. Browser fixtures use fictional
data only. The local preview helper is not part of the production release.
