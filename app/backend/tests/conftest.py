import os
import shutil
import sys
import tempfile
from pathlib import Path

import pytest

_TMP = tempfile.mkdtemp(prefix="orbit-test-")
os.environ["ORBIT_DATA_DIR"] = _TMP
os.environ["ORBIT_SCHEDULER"] = "0"
os.environ.pop("ORBIT_DEMO", None)
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from orbit import demo_data  # noqa: E402
from orbit.db import Base, SessionLocal, engine, init_db  # noqa: E402
from orbit.models import Department  # noqa: E402
from orbit.settings_store import cache  # noqa: E402


@pytest.fixture()
def db():
    init_db()
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    cache.invalidate()
    s = SessionLocal()
    for d in demo_data.DEPARTMENTS:
        s.add(Department(**d))
    s.commit()
    yield s
    s.close()


def pytest_sessionfinish(session, exitstatus):
    engine.dispose()
    shutil.rmtree(_TMP, ignore_errors=True)
