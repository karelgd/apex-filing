"""Install the reviewed form catalogue in the hosted application's database."""
import os
import runpy
import sqlite3
from datetime import datetime
from pathlib import Path

if __name__ == '__main__':
    os.environ['AUTO_INIT_DB'] = '0'
    app = runpy.run_path('/var/www/apexcomputenergy_pythonanywhere_com_wsgi.py')['application']
    from managed_forms import install
    from models import db
    with app.app_context():
        if db.engine.dialect.name == 'sqlite':
            folder = Path.home() / '.apex-backups'
            folder.mkdir(mode=0o700, exist_ok=True)
            target = folder / ('before-managed-i589-' + datetime.now().strftime('%Y%m%d%H%M%S%f') + '.sqlite')
            raw = db.engine.raw_connection()
            try:
                with sqlite3.connect(target) as backup:
                    raw.driver_connection.backup(backup)
                target.chmod(0o600)
            finally:
                raw.close()
        install()
    print('Installed I-589 edition 07/28/26. Existing cases and answers were not migrated or deleted.')
