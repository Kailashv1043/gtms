import subprocess
import sys


def test_app_registers_every_model_on_its_own():
    """The running app must not depend on the test suite importing gtms.models:
    a fresh interpreter that imports only gtms.main must see every table."""
    code = (
        "import gtms.main\n"
        "from gtms.db import Base\n"
        "assert 'documents' in Base.metadata.tables, sorted(Base.metadata.tables)\n"
        "from sqlalchemy.orm import configure_mappers\n"
        "configure_mappers()\n"
        "Base.metadata.sorted_tables\n"
    )
    result = subprocess.run(
        [sys.executable, "-c", code],
        capture_output=True,
        text=True,
        env={**__import__("os").environ, "SECRET_KEY": "x"},
    )
    assert result.returncode == 0, result.stderr


def test_a_plain_session_registers_every_model():
    """Scripts and CLI commands open sessions without importing gtms.main."""
    code = (
        "from gtms.db import Base, get_engine\n"
        "get_engine()\n"
        "assert 'documents' in Base.metadata.tables, sorted(Base.metadata.tables)\n"
    )
    result = subprocess.run(
        [sys.executable, "-c", code],
        capture_output=True,
        text=True,
        env={**__import__("os").environ, "SECRET_KEY": "x"},
    )
    assert result.returncode == 0, result.stderr
