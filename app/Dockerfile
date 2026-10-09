# TwentyOne app image. No CUDA and no llama.cpp here: the GPU belongs to the `ollama` service,
# so this is a plain Python image that builds in seconds and is identical on NVIDIA, AMD and CPU machines.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    HOME=/tmp

WORKDIR /app
COPY requirements.txt .
RUN pip install -r requirements.txt

COPY pytest.ini ./
COPY src/ ./src/
COPY tests/ ./tests/

EXPOSE 7000
CMD ["uvicorn", "src.main:app", "--host", "0.0.0.0", "--port", "7000"]
