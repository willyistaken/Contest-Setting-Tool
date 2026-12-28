import os
from pathlib import Path
from cms.db import Admin, Contest, Group, SessionGen
from cmscommon.crypto import hash_password

with SessionGen() as db:
    if not db.query(Admin).filter_by(username="admin").first():
        if not os.environ.get("ADMIN_PASSWORD"):
            raise ValueError("Set the environment admin password in system/.env before first startup.")
        db.add(Admin(username="admin", name="admin", permission_all=True,
                     authentication=hash_password(os.environ["ADMIN_PASSWORD"])))
    if os.environ["INSTANCE"] == "testing":
        test = db.query(Contest).filter_by(name="testing").first()
        if not test:
            group = Group(name="Main")
            test = Contest(name="testing", description="Testing",
                           languages=["C++23 / g++", "C11 / gcc", "Python 3 / CPython",
                                      "Rust (2024 edition)", "Java / JDK", "Haskell / ghc"], groups=[group], main_group=group)
            db.add(test)
        db.flush()
        marker = Path("/state/rankings/testing/enabled")
        marker.parent.mkdir(parents=True, exist_ok=True)
        marker.write_text(str(test.id))
    db.commit()
