FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && useradd --uid 10001 --create-home itr
COPY . .
RUN mkdir -p /app/data && chown -R itr:itr /app/data
USER itr
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 ITR_VAULT_PATH=/app/data/local.vault
EXPOSE 8765
CMD ["python", "-m", "uvicorn", "api.app:app", "--host", "0.0.0.0", "--port", "8765", "--no-access-log", "--log-level", "warning"]

