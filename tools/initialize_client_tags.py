"""Create the additive client/tag association table in the hosted Apex database."""

import os
import runpy
from pathlib import Path


if __name__ == "__main__":
    wsgi = Path("/var/www/apexcomputenergy_pythonanywhere_com_wsgi.py")
    if not wsgi.is_file() or wsgi.is_symlink():
        raise SystemExit("Run this command in the existing Apex PythonAnywhere console.")
    os.environ["AUTO_INIT_DB"] = "0"
    app = runpy.run_path(str(wsgi))["application"]
    from models import client_tag_assignments, db
    with app.app_context():
        db.metadata.create_all(db.engine, tables=[client_tag_assignments])
    print("Client tag assignments initialized. No tags were assigned or changed.")
