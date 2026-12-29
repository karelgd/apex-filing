"""Back up production, install CAA intake and retire other templates from selection."""
from datetime import datetime,timezone
import os
from pathlib import Path
import runpy
import sqlite3


if __name__=='__main__':
    os.environ['AUTO_INIT_DB']='0'
    app=runpy.run_path('/var/www/apexcomputenergy_pythonanywhere_com_wsgi.py')['application']
    from models import Case,CaseAnswer,db
    from managed_i485 import install
    with app.app_context():
        if db.engine.dialect.name!='sqlite':
            raise RuntimeError('Review the database backup procedure before deployment.')
        source=Path(db.engine.url.database)
        folder=Path.home()/'.apex-backups'
        if source.is_symlink() or folder.is_symlink() or not source.is_file():
            raise RuntimeError('Database or backup path needs review.')
        folder.mkdir(mode=0o700,exist_ok=True)
        folder.chmod(0o700)
        target=folder/('before-i485-caa-'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ')+'.sqlite3')
        target.touch(mode=0o600,exist_ok=False)
        with sqlite3.connect(source) as original,sqlite3.connect(target) as backup:
            original.backup(backup)
        before=(Case.query.count(),CaseAnswer.query.count())
        install(retire_others=True)
        assert before==(Case.query.count(),CaseAnswer.query.count())
    print('Installed I-485 CAA edition 09/18/26. Only I-589 and I-485 CAA remain active.')
    print('Private backup saved. Existing cases, answers, templates and generated files retained.')
    print('No client data imported, no emails sent and no external API calls made.')
