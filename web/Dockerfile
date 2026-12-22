FROM python:3.12-slim-trixie
RUN apt-get update && apt-get install -y --no-install-recommends postgresql-client && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
RUN chmod -R a+rX /app
USER 10001
CMD ["sh","-c","python manage.py migrate --noinput && exec gunicorn --no-control-socket --workers 2 --bind 0.0.0.0:8000 office.wsgi:application"]
