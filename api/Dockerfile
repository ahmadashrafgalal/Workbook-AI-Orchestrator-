FROM python:3.12-slim AS build
ENV PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
WORKDIR /build
COPY pyproject.toml ./
COPY src ./src
RUN python -m venv /venv && /venv/bin/pip install . \
    && find /venv -type d -name "__pycache__" -prune -exec rm -rf {} + \
    && find /venv -type d \( -name "tests" -o -name "test" \) -path "*site-packages*" -prune -exec rm -rf {} +

# Dev/test image: runtime + pytest/ruff (docker compose run --rm api-test)
FROM build AS test
RUN /venv/bin/pip install ".[dev]"
WORKDIR /app
COPY . .
ENV PATH="/venv/bin:$PATH"
CMD ["pytest", "-q"]

FROM python:3.12-slim AS runtime
ENV PATH="/venv/bin:$PATH" PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
RUN groupadd -r -g 1001 workbook && useradd -r -u 1001 -g workbook -d /app workbook \
    && mkdir -p /data/uploads && chown -R workbook:workbook /data
COPY --from=build /venv /venv
WORKDIR /app
COPY --chown=workbook:workbook alembic.ini ./
COPY --chown=workbook:workbook migrations ./migrations
USER workbook
EXPOSE 8000
HEALTHCHECK --interval=15s --timeout=5s --start-period=20s --retries=5 \
    CMD python -c "import urllib.request,sys; sys.exit(0 if urllib.request.urlopen('http://127.0.0.1:8000/health', timeout=4).status == 200 else 1)"
CMD ["uvicorn", "workbook.main:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--forwarded-allow-ips", "*", "--no-server-header"]
