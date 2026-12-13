FROM python:3.12-slim
COPY --from=ghcr.io/astral-sh/uv:0.13.15 /uv /bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=0
WORKDIR /app
RUN --mount=type=cache,target=/root/.cache/uv \
    --mount=type=bind,source=pyproject.toml,target=pyproject.toml \
    --mount=type=bind,source=uv.lock,target=uv.lock \
    --mount=type=bind,source=.python-version,target=.python-version \
    uv sync --frozen --no-dev --no-install-workspace --package tube
COPY . .
RUN --mount=type=cache,target=/root/.cache/uv uv sync --frozen --no-dev --package tube
RUN useradd --system --no-create-home app

# last, so a new commit rebuilds only these layers
ARG GIT_COMMIT
ARG HAS_UNCOMMITTED_CHANGES
RUN test -n "$GIT_COMMIT" && test -n "$HAS_UNCOMMITTED_CHANGES" \
    || { echo "Build with deploy/compose/tube/build.sh: every result stores the commit it came from." >&2; exit 1; }
ENV TUBE_GIT_COMMIT=$GIT_COMMIT TUBE_HAS_UNCOMMITTED_CHANGES=$HAS_UNCOMMITTED_CHANGES

USER app
CMD [".venv/bin/uvicorn", "tube.main:app", "--host", "0.0.0.0", "--port", "8000"]
