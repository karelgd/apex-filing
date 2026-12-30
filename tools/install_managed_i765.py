"""Private SQLite backup, then add I-765 C9 without retiring existing forms."""
from datetime import datetime,timezone
import os
from pathlib import Path
import runpy
import sqlite3


if __name__=='__main__':
    os.environ['AUTO_INIT_DB']='0'
    app=runpy.run_path('/var/www/apexcomputenergy_pythonanywhere_com_wsgi.py')['application']
    from models import Case,CaseAnswer,db
    from managed_i765 import install
    with app.app_context():
        if db.engine.dialect.name!='sqlite':
            raise RuntimeError('Review the database backup procedure before deployment.')
        source=Path(db.engine.url.database);folder=Path.home()/'.apex-backups'
        if source.is_symlink() or folder.is_symlink() or not source.is_file():
            raise RuntimeError('Database or backup path needs review.')
        folder.mkdir(mode=0o700,exist_ok=True);folder.chmod(0o700)
        target=folder/('before-i765-c9-'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')+'.sqlite3')
        target.touch(mode=0o600,exist_ok=False)
        with sqlite3.connect(source) as original,sqlite3.connect(target) as backup:original.backup(backup)
        before=(Case.query.count(),CaseAnswer.query.count())
        install()
        assert before==(Case.query.count(),CaseAnswer.query.count())
    print('Installed i765 C9-only v.08.21.2025. Existing questionnaires remain available.')
    print('Private backup saved; existing cases, answers and documents retained.')
    print('No client data imported, no emails sent and no external API calls made.')
