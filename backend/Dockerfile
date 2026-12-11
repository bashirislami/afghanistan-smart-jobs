FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY main.py sync_once.py .
RUN mkdir -p /data
ENV PORT=8000
ENV DATABASE_PATH=/data/smart_jobs.db
CMD ["sh", "-c", "uvicorn main:app --host 0.0.0.0 --port ${PORT}"]
