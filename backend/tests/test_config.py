from app.config import Settings

POOLER = "postgresql://postgres.ref@aws-0-ap-south-1.pooler.supabase.com:5432/postgres"


def test_password_is_filled_into_the_address():
    s = Settings(database_url=POOLER, db_password="  abc123\n")
    assert s.database_url == "postgresql+psycopg://postgres.ref:abc123@aws-0-ap-south-1.pooler.supabase.com:5432/postgres"


def test_password_with_special_characters_is_escaped_and_replaces_an_old_one():
    s = Settings(database_url="postgresql://postgres.ref:old@host:5432/postgres", db_password="p@ss/w:rd")
    assert s.database_url == "postgresql+psycopg://postgres.ref:p%40ss%2Fw%3Ard@host:5432/postgres"


def test_address_without_separate_password_is_unchanged():
    s = Settings(database_url=" postgresql://u:pw@host:5432/db ", db_password="")
    assert s.database_url == "postgresql+psycopg://u:pw@host:5432/db"
