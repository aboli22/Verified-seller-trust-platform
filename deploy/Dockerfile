# ساخت تصویر بک‌اند. برای محیط تحریم‌شده، BASE_IMAGE را از رجیستری داخلی (مثلاً Harbor) بدهید.
ARG BASE_IMAGE=python:3.13-slim
FROM ${BASE_IMAGE}
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1
RUN useradd --system --uid 10001 --create-home app
WORKDIR /srv/dcitp
COPY requirements.txt .
RUN pip install -r requirements.txt
COPY . .
RUN chmod +x deploy/entrypoint.sh && mkdir -p /var/lib/dcitp/private && chown -R app:app /var/lib/dcitp
USER app
ENV DOCUMENT_STORAGE_ROOT=/var/lib/dcitp/private
EXPOSE 8000
ENTRYPOINT ["deploy/entrypoint.sh"]
CMD ["gunicorn", "config.wsgi:application", "--bind", "0.0.0.0:8000", "--workers", "3", "--timeout", "60", "--access-logfile", "-"]
