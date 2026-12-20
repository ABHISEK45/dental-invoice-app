# Backend

FastAPI, SQLAlchemy and Alembic on PostgreSQL. Money is stored in fils (integers).

## Run locally

```bash
cd backend
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env          # point DATABASE_URL at your Postgres
alembic upgrade head          # create the tables
uvicorn app.main:app --reload # http://localhost:8000/health
pytest                        # tests use the same database, and roll back
```

## Changing the database

Edit `app/models.py`, then:

```bash
alembic revision --autogenerate -m "what changed"
alembic upgrade head
```
