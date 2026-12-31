FROM python:3.13-slim AS base
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /srv
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

FROM base AS test
COPY requirements-dev.txt .
RUN pip install --no-cache-dir -r requirements-dev.txt
COPY . .
CMD ["pytest", "-q", "-p", "no:cacheprovider"]

FROM base AS production
RUN useradd --system --uid 10001 --no-create-home app
# pip hanya dipakai saat build. Pustaka bawaannya ikut discan Trivy, jadi dibuang dari sini.
RUN pip uninstall --yes --root-user-action=ignore pip
COPY alembic.ini .
COPY migrations migrations
COPY app app
# Izin file ikut tersalin dari laptop. Pastikan pengguna 10001 bisa membacanya.
RUN chmod -R a+rX /srv
USER 10001
EXPOSE 8000
HEALTHCHECK --interval=10s --timeout=3s --start-period=10s \
  CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/ready', timeout=2)"]
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--no-server-header"]
