FROM python:3.12-slim
WORKDIR /service
COPY beta_backend/requirements.txt /service/requirements.txt
RUN pip install --no-cache-dir -r requirements.txt && useradd --create-home shweta && mkdir /data && chown shweta:shweta /data
COPY beta_backend /service/beta_backend
USER shweta
ENV SHWETA_BETA_DATABASE=/data/quota.sqlite3
EXPOSE 8787
CMD ["uvicorn", "beta_backend.app:create_app", "--factory", "--host", "0.0.0.0", "--port", "8787", "--workers", "1", "--no-access-log"]
