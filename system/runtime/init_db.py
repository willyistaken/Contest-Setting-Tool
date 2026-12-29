"""Create the CMS schema in a blank database, then exit."""
import subprocess
import time

from sqlalchemy import text
from sqlalchemy.exc import OperationalError

from cms.db import SessionGen

# The database may be on another machine that is still starting.
for attempt in range(30):
    try:
        with SessionGen() as db:
            blank = db.execute(text("SELECT to_regclass('public.contests')")).scalar() is None
        break
    except OperationalError:
        if attempt == 29:
            raise
        time.sleep(2)
# CMS creates custom domains without IF NOT EXISTS. Only initialize a blank DB.
if blank:
    subprocess.run(["cmsInitDB"], check=True)
