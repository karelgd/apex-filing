# Optional Narrative Translation

For managed I-589, applies only to nonempty, applicable textarea answers on PDF
pages 5-9. Managed I-485 CAA uses an explicit allowlist for active narratives,
job occupations, and descriptions of organization activities/participation.
It excludes separate names, company names, addresses, places, dates, identifiers
and all other fields. I-485 client consent uses its own notice version,
`i485-translation-1`; an I-589 consent cannot authorize the new scope.

Client answers are never overwritten. English is stored against
the exact source hash; changed source answers require a fresh translation.
Originals, source versions, manual edit events and consent choices are kept in
the agency's case records. Staff edits are attributed by role and user ID.

## Activation

1. Deploy code, then run `tools/deploy_translation.py` with the production virtualenv.
   It saves a private SQLite backup and adds only the five translation tables.
2. Have counsel review the bilingual notice in `managed_translation_notice.html`
   against the agency's actual retention practices, services and applicable law.
   It is an implementation draft, not a legal opinion or compliance guarantee.
3. Create a dedicated OpenAI API project with billing enabled. Do not opt in to
   training/data sharing. The agency must verify provider settings and contractual
   terms; the application's `store:false` does not establish zero data retention.
4. Run `python tools/configure_translation.py --agency-id ID` interactively on
   PythonAnywhere. Enter the API key into its hidden prompt, never in chat, Git,
   a URL or shell arguments. The helper creates `~/.apex-translation.json` with
   mode 0600. No WSGI edits or reload are required to read this configuration.
5. Clients, including those with existing cases, see an explicit translation
   choice before questionnaire questions. Agreement is not preselected. Declining
   keeps the questionnaire available and disables external translation. Preferences
   can be changed from the questionnaire; a version change requires a new choice.

Paid translation remains disabled without this private configuration. Existing
forms and other agencies retain their previous workflow. To stop new API calls
without hiding existing English drafts, remove `api_key` from the private config
while retaining enabled/agency_id. Never log or print that configuration.

## Processing and Review

An authenticated agency-only POST endpoint translates missing eligible answers after
checking current client permission, agency access and budget. Staff review pages
load first, then request translation asynchronously; they do not wait for an API
call while rendering the form. Drafts are not automatically loaded over unsaved
staff edits. No GET preview or PDF-generation request sends data to OpenAI.

Only answer text and the public question prompts are sent. Names and identifiers
embedded in those answers are necessarily included; separate profile fields,
passwords, full PDFs, inapplicable questions and other pages are excluded.
The pinned model is `gpt-5.4-mini-2026-03-17`, standard service, reasoning disabled,
structured output, `store:false`, no tools or automatic HTTP retries/redirects.
The prompt requests faithful translation, not improvement, legal advice or new
facts. Refusals, incomplete/invalid responses and oversized input fail safely.

Staff see English draft text with the original available underneath. English
edits go into separate translation records. Saving/generating rejects a stale
source hash. Generation requires English for every applicable nonempty narrative
or occupation when the feature is enabled; previews may still show an untranslated original
while clearly marked review inputs indicate missing translations. Translations
are drafts, not certifications. Human review is required before submission.

## Cost Controls

The limit is USD 5 per UTC calendar month across this Apex integration, shared
by workers through SQLite. An atomic conditional update reserves input's byte
upper bound plus a protocol margin and the full 32,000-output-token allowance
before each API call. Concurrent duplicate batches cannot make repeated calls.
Successful, validated usage releases unused reservations using published model
prices ($0.75/M input, $4.50/M output). Cached input is conservatively billed at
the regular input rate in this ledger. Failed/uncertain calls retain reservations
and require an explicit retry; this can stop requests before $5 is actually spent.
Crashes leave a pending run blocked for manual investigation, not auto-retry.

The allowance does not cover other programs/project-key usage or provider price
changes, taxes or billing adjustments. Recheck rates before changing models or
pricing. Never change the pinned model without updating the reservation logic.

## References

- [OpenAI model pricing and snapshot](https://developers.openai.com/api/docs/models/gpt-5.4-mini)
- [OpenAI data controls](https://developers.openai.com/api/docs/guides/your-data)
- [OpenAI structured output](https://developers.openai.com/api/docs/guides/structured-outputs)
- [Florida section 501.171](https://www.flsenate.gov/Laws/Statutes/2026/501.171)
- [FTC business data protection guidance](https://www.ftc.gov/business-guidance/resources/protecting-personal-information-guide-business)
