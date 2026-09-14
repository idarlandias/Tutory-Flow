FROM python:3.12-slim

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app
COPY seeds ./seeds

# O Cloud Run injeta a porta em $PORT (8080 por padrao). Forma shell para a
# variavel ser expandida; 0.0.0.0 porque o trafego chega de fora do container.
ENV PORT=8080
CMD exec uvicorn app.main:app --host 0.0.0.0 --port ${PORT}
