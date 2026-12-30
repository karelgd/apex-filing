"""Consistent public download names; private stored paths remain unchanged."""
import re

from werkzeug.utils import secure_filename


def final_pdf_filename(case):
    match = re.match(r'([a-z]+)[\s_-]*(\d+[a-z]*)', case.case_type or '', re.IGNORECASE)
    form = ''.join(match.groups()).lower() if match else secure_filename(case.case_type or '').lower() or 'form'
    name = secure_filename(case.client.full_name or '') or 'Client'
    name = re.sub(r'_+', '_', name).strip('_')
    return f'{form}_{name}.pdf'
