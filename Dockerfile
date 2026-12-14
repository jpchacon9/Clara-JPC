# Prod image for EasyPanel. The app itself is standard library only (and runs on 3.9+).
# The one optional package is the Anthropic SDK for the portfolio copilot; without
# ANTHROPIC_API_KEY the copilot answers deterministically and nothing calls out.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PORT=8000

RUN pip install --no-cache-dir "anthropic==2.20.0" \
 && useradd --create-home --uid 10001 app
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
