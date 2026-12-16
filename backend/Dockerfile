FROM python:3.12-slim AS builder
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1

WORKDIR /build
COPY pyproject.toml ./
RUN pip install --no-cache-dir build && \
    python -m venv /venv && \
    /venv/bin/pip install --no-cache-dir . && \
    /venv/bin/pip install --no-cache-dir gunicorn

FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
RUN useradd --system --uid 1001 --create-home cdap

WORKDIR /app
COPY --from=builder /venv /venv
COPY app ./app
COPY alembic.ini ./
COPY migrations ./migrations

USER cdap
ENV PATH="/venv/bin:$PATH"
EXPOSE 8080

# Gunicorn with uvicorn workers per Cloud Run best-practice (stateless, single-process per container)
CMD ["gunicorn", "app.main:app", \
     "--bind", "0.0.0.0:8080", \
     "--workers", "2", \
     "--worker-class", "uvicorn.workers.UvicornWorker", \
     "--timeout", "60", \
     "--graceful-timeout", "25", \
     "--access-logfile", "-", \
     "--error-logfile", "-"]