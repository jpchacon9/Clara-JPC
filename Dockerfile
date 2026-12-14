# Prod image for EasyPanel. Standard library only: nothing to pip install.
FROM python:3.9-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PORT=8000

RUN useradd --create-home --uid 10001 app
WORKDIR /app
COPY --chown=root:root billpay/ billpay/
COPY --chown=root:root data/ data/
# Code and data are owned by root and read-only for the app user.
RUN chmod -R a-w /app

USER app
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=30s \
  CMD python -c "import urllib.request,os;urllib.request.urlopen('http://127.0.0.1:%s/healthz'%os.environ.get('PORT','8000'),timeout=4)"
CMD ["sh", "-c", "python -m billpay serve --data data --host 0.0.0.0 --port ${PORT}"]
