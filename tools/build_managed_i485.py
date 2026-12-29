"""Build a pinned blank I-485 catalogue from the user-provided 09/18/26 edition."""
import argparse
import json
from pathlib import Path
from pypdf import PdfReader, PdfWriter
from pypdf.generic import NameObject


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('source', type=Path)
    args = parser.parse_args()
    reader = PdfReader(args.source)
    assert len(reader.pages) == 24
    assert '09/18/26' in reader.pages[0].extract_text()
    fields = []
    for number, page in enumerate(reader.pages, 1):
        for ref in page.get('/Annots', []):
            obj = ref.get_object()
            if obj.get('/Subtype') != '/Widget':
                continue
            names, parent = [], obj
            while parent:
                if parent.get('/T'):
                    names.insert(0, str(parent['/T']))
                parent = parent.get('/Parent')
                parent = parent.get_object() if parent else None
            kind = str(obj.get('/FT', ''))
            assert not obj.get('/V') or 'BarCode' in str(obj.get('/T')), 'Source must be blank'
            fields.append(dict(name='.'.join(names), leaf=str(obj.get('/T')), page=number,
                kind=kind, tooltip=str(obj.get('/TU', '')), rect=[float(x) for x in obj['/Rect']],
                states=list(obj.get('/AP', {}).get('/N', {}).keys()) if kind == '/Btn' else [],
                options=[str(x) for x in obj.get('/Opt', [])], maxlen=int(obj.get('/MaxLen', 0)),
                flags=int(obj.get('/Ff', 0))))
    folder = Path(__file__).resolve().parents[1] / 'assets' / 'managed_forms'
    folder.mkdir(exist_ok=True)
    writer = PdfWriter()
    writer.clone_document_from_reader(reader)
    writer.root_object['/AcroForm'].pop(NameObject('/XFA'), None)
    with (folder/'i485-caa-20260918.pdf').open('wb') as stream:
        writer.write(stream)
    (folder/'i485-caa-20260918.json').write_text(json.dumps(dict(edition='09/18/26', fields=fields),
        ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    print('Pinned blank 09/18/26 edition:', len(fields), 'fields. No client data imported.')


if __name__ == '__main__':
    main()
