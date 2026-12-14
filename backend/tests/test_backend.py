import compileall
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[1]


def test_backend_source_compiles():
    assert (BACKEND_DIR / "app").is_dir()
    assert compileall.compile_dir(
        str(BACKEND_DIR / "app"), quiet=1
    )


def test_backend_dependencies():
    import fastapi
    import sqlalchemy
    import aiosqlite
    import jwt
    import bcrypt
    import pydantic_settings
    import greenlet
