FROM python:3.15-slim AS base
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 UV_LINK_MODE=copy UV_PROJECT_ENVIRONMENT=/opt/venv
# Compiles the packages now. Without it, each start of a container compiles them again.
ENV UV_COMPILE_BYTECODE=1
ENV PATH=/opt/venv/bin:$PATH
WORKDIR /srv
RUN pip install --no-cache-dir uv && useradd --uid 10001 --create-home app && install -d -o app /data
COPY pyproject.toml uv.lock ./

FROM base AS dev
RUN uv sync --frozen --no-install-project --no-cache
COPY . .
USER app

FROM base AS app
RUN uv sync --frozen --no-install-project --no-cache --no-default-groups
COPY alembic.ini ./
COPY migrations ./migrations
COPY app ./app
USER app
CMD ["python", "-m", "app.cli", "--help"]
