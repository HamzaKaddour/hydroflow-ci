# Small CPU-only reference runtime. Research data remains outside the image.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

COPY pyproject.toml README.md ./
COPY src/ ./src/
RUN python -m pip install --no-cache-dir . \
    && useradd --create-home --uid 10001 hydroflow

COPY examples/ /examples/

USER hydroflow
WORKDIR /home/hydroflow
ENTRYPOINT ["hydroflow"]
CMD ["--help"]
