import pytest

from app.db.database import init_db


@pytest.fixture(autouse=True, scope="session")
def _init_test_db():
    import asyncio
    asyncio.run(init_db())
