FROM python:3.11-slim

WORKDIR /app

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    LLAMDROP_DISABLE_FILE_LOG=1

COPY pyproject.toml requirements.txt requirements-dev.txt ./
COPY llamdrop.py models.json ./
COPY modules ./modules
COPY tests ./tests
COPY README.md LICENSE ./

RUN pip install --no-cache-dir -e .

CMD ["python3", "llamdrop.py", "specs"]
