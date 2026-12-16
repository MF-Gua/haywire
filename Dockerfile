# syntax=docker/dockerfile:1
ARG PYTHON_VERSION=3.14

# ---- build stage: install haywire into an isolated virtualenv ----
FROM python:${PYTHON_VERSION}-slim AS builder
WORKDIR /build
COPY pyproject.toml README.md ./
COPY src ./src
RUN python -m venv /opt/venv \
 && /opt/venv/bin/pip install --no-cache-dir .

# ---- runtime stage ----
FROM python:${PYTHON_VERSION}-slim
RUN apt-get update \
 && apt-get install -y --no-install-recommends git \
 && rm -rf /var/lib/apt/lists/* \
 && git config --system --add safe.directory /project \
 && useradd --create-home --uid 10001 haywire
COPY --from=builder /opt/venv /opt/venv
ENV PATH="/opt/venv/bin:$PATH" PYTHONUNBUFFERED=1
USER haywire
WORKDIR /project
ENTRYPOINT ["haywire"]
CMD ["check", "."]