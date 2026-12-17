# One image, two process types (ADR-001 §3.3): `api` (default CMD) and `worker`.
FROM python:3.12-slim AS deps
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /app
COPY pyproject.toml .
# Install only the dependencies (cached layer); the code is run from /app via PYTHONPATH.
RUN mkdir app services workers scripts && pip install . && pip uninstall -y unireserve

# Test / CI image: dependencies + dev tools + the whole repository
FROM deps AS dev
RUN pip install ".[dev]" && pip uninstall -y unireserve
COPY . .
ENV PYTHONPATH=/app

FROM deps AS runtime
COPY alembic.ini .
COPY migrations ./migrations
COPY app ./app
COPY services ./services
COPY workers ./workers
COPY scripts ./scripts
ENV PYTHONPATH=/app
RUN useradd --system --uid 10001 unireserve
USER unireserve
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
