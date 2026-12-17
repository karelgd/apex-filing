# Client Tags

Client tags reuse the agency's existing case tag catalogue. Client assignments
are separate from case assignments and support zero, one, or multiple tags.
Creating a tag in a client form makes its name available to that agency's other
clients and case forms; it does not assign it to any case.

Create Client and Edit Client provide checkboxes for existing tags and an
optional new tag name. Duplicate names reuse an existing tag case-insensitively.
Client tag edits appear in the existing client activity log.

CRM client search offers Any tag, No tags, and individual tags. It combines with
the existing client/date/staff filters. Tag badges appear in search results and
the client profile.
The search filter also includes + Create tag. This opens a tag-name dialog and
saves the tag to the current agency's catalogue without assigning any client or
case. The new tag is selected in the filter, ready for the next search; all other
search criteria stay unchanged. Empty names and names over 80 characters are
rejected. Creation requires agency CRM access and CSRF validation.

## Deployment

After pulling the code, run the additive initializer before reloading:

```bash
cd ~/apex-filing
git pull --ff-only
~/.virtualenvs/apex-filing/bin/python tools/initialize_client_tags.py
```

Then reload apexcomputenergy.pythonanywhere.com in the PythonAnywhere Web panel.
The initializer creates only the client_tag_assignments association table and
index if absent. It does not assign, remove, or backfill any tags. Existing
clients therefore start untagged, and repeat initialization preserves assignments.
Lead conversion does not read client tag form fields or assign client tags.
Converted clients can subsequently be tagged through Edit Client.
