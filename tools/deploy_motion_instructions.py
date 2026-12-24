"""Back up SQLite, create instruction tables and seed only the specified agency."""
import argparse
from datetime import datetime, timezone
import os
from pathlib import Path
import runpy
import sqlite3


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--agency-id', type=int, required=True)
    args = parser.parse_args()
    os.environ['AUTO_INIT_DB'] = '0'
    app = runpy.run_path('/var/www/apexcomputenergy_pythonanywhere_com_wsgi.py')['application']
    from models import Agency, db
    from motion_instructions import InstructionTemplate, InstructionDefault, InstructionSelection, InstructionRevision, install
    with app.app_context():
        if db.session.get(Agency, args.agency_id) is None or db.engine.dialect.name != 'sqlite':
            raise RuntimeError('Verify the agency and database before continuing.')
        source = Path(db.engine.url.database)
        folder = Path.home() / '.apex-motion-instruction-backups'
        if not source.is_file() or source.is_symlink() or folder.is_symlink():
            raise RuntimeError('Database or backup path needs review.')
        folder.mkdir(mode=0o700, exist_ok=True)
        folder.chmod(0o700)
        target = folder / (datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ') + '.sqlite3')
        target.touch(mode=0o600, exist_ok=False)
        with sqlite3.connect(source) as original, sqlite3.connect(target) as backup:
            original.backup(backup)
        db.metadata.create_all(db.engine, tables=[InstructionTemplate.__table__, InstructionDefault.__table__,
            InstructionSelection.__table__, InstructionRevision.__table__])
        install(args.agency_id)
        db.session.commit()
        print('Instruction tables initialized; private database backup saved.')
        print('Eight instruction templates installed for agency', args.agency_id)
        print('No existing motions or motion-template defaults changed. No emails or API calls sent.')


if __name__ == '__main__':
    main()
