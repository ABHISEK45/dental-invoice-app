FROM python:3.12-slim

# WeasyPrint needs Pango. fonts-noto-core includes Noto Sans Arabic; without it
# the Arabic headings on invoices show as boxes or broken letters.
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        libpango-1.0-0 libpangoft2-1.0-0 libharfbuzz-subset0 fonts-noto-core \
    && rm -rf /var/lib/apt/lists/*

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

RUN useradd --create-home app
USER app

# Render sets PORT; 8000 locally.
# exec lets uvicorn get the stop signal, so requests in progress finish before a redeploy.
CMD alembic upgrade head && exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}
