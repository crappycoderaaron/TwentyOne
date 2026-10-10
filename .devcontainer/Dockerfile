# Dev container for editing only (code completion, running pytest). Build context is ../app.
FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends git curl \
    && rm -rf /var/lib/apt/lists/*
ARG USER_UID=1000
RUN useradd --uid ${USER_UID} --create-home --shell /bin/bash dev
COPY requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt
USER dev
