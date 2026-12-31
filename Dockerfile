FROM python:3.11-slim

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .
RUN chmod +x scripts/entrypoint.sh

ENV COACH_API_BASE=http://127.0.0.1:8000
EXPOSE 8501

CMD ["./scripts/entrypoint.sh"]