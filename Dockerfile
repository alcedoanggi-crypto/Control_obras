FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    FLASK_APP=app \
    UPLOAD_DIR=/app/uploads

WORKDIR /app
COPY requirements.txt .
RUN pip install -r requirements.txt

COPY . .
# La carpeta de archivos se crea con dueño "obras" para que el volumen la herede
RUN useradd --create-home --uid 1000 obras \
    && mkdir -p /app/uploads/logos /app/uploads/fotos \
    && chown -R obras:obras /app
USER obras

EXPOSE 8000
# Crea las tablas (y la demo si SEED_DEMO=true) y arranca gunicorn
CMD ["sh", "-c", "flask init-db && exec gunicorn -w 2 --threads 2 -b 0.0.0.0:8000 --access-logfile - 'app:create_app()'"]
