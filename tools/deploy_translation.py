"""Back up SQLite and add only translation tables; leave paid translation disabled."""
import os
from pathlib import Path
import runpy
import sqlite3
from datetime import datetime, timezone


def main():
    os.environ["AUTO_INIT_DB"] = "0"
    app = runpy.run_path("/var/www/apexcomputenergy_pythonanywhere_com_wsgi.py")["application"]
    from models import Agency, db
    from managed_translation import TranslationConsent, NarrativeTranslation, TranslationBudget, TranslationRun, TranslationEdit
    with app.app_context():
        if db.engine.dialect.name != "sqlite":
            raise RuntimeError("Back up and migrate this database separately.")
        source = Path(db.engine.url.database)
        if not source.is_file() or source.is_symlink():
            raise RuntimeError("Database path needs review.")
        folder = Path.home() / ".apex-translation-backups"
        if folder.is_symlink():
            raise RuntimeError("Backup directory needs review.")
        folder.mkdir(mode=0o700, exist_ok=True)
        folder.chmod(0o700)
        target = folder / (datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ") + ".sqlite3")
        target.touch(mode=0o600, exist_ok=False)
        with sqlite3.connect(source) as original, sqlite3.connect(target) as backup:
            original.backup(backup)
        db.metadata.create_all(db.engine, tables=[TranslationConsent.__table__, NarrativeTranslation.__table__,
            TranslationBudget.__table__, TranslationRun.__table__, TranslationEdit.__table__])
        print("Translation tables initialized; private database backup saved. No API calls made.")
        for agency in Agency.query.filter(Agency.agency_name.ilike("%odaisa%")):
            print("Odaisa agency ID:", agency.id)
        print("Translation stays disabled until private API configuration is completed.")


if __name__ == "__main__":
    main()
