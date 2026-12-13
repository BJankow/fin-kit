# writes down which commit this is, for the results to record; here, so any way of building does it
FROM alpine:3.25 AS build-info
RUN apk add --no-cache git
WORKDIR /repo
COPY . .
RUN set -eu; \
    git config --global --add safe.directory /repo; \
    # what goes into the image, so a commit or an edit elsewhere changes nothing here
    set -- services/tube packages pyproject.toml uv.lock .python-version ':!services/tube/tests' ':!services/tube/data'; \
    commit="$(git log -1 --format=%H -- "$@")"; \
    test -n "$commit"; \
    changes="$(git status --porcelain -- "$@")"; \
    mkdir /build-info; \
    printf %s "$commit" > /build-info/tube_git_commit; \
    if [ -n "$changes" ]; then echo true; else echo false; fi > /build-info/tube_has_uncommitted_changes; \
    echo "Tube from $commit, uncommitted changes: ${changes:-none}"

FROM python:3.12-slim
COPY --from=ghcr.io/astral-sh/uv:0.13.15 /uv /bin/uv
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=0
WORKDIR /app
RUN --mount=type=cache,target=/root/.cache/uv \
    --mount=type=bind,source=pyproject.toml,target=pyproject.toml \
    --mount=type=bind,source=uv.lock,target=uv.lock \
    --mount=type=bind,source=.python-version,target=.python-version \
    uv sync --frozen --no-dev --no-install-workspace --package tube
COPY --exclude=.git . .
RUN --mount=type=cache,target=/root/.cache/uv uv sync --frozen --no-dev --package tube
RUN useradd --system --no-create-home app
# last, so a new commit rebuilds only this layer
COPY --from=build-info /build-info /run/build-info

USER app
CMD [".venv/bin/uvicorn", "tube.main:app", "--host", "0.0.0.0", "--port", "8000"]
