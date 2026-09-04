FROM python:3.12-slim
WORKDIR /app
COPY apps/api/pyproject.toml /app/pyproject.toml
COPY apps/api/app /app/app
COPY scripts/pattern_discovery.py /app/scripts/pattern_discovery.py
RUN pip install \
    --no-cache-dir \
    --default-timeout=300 \
    --retries=10 \
    .
ENV PYTHONUNBUFFERED=1
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
