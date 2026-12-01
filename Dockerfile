FROM python:3.12-slim
WORKDIR /srv
COPY pyproject.toml .
RUN pip install --no-cache-dir fastapi==0.165.0 uvicorn==0.55.0 sqlalchemy==2.1.9 "psycopg[binary]==3.3.9" pydantic==2.14.4 pytest==9.2.0 httpx==0.29.0
COPY . .
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
