# ---- build stage: install deps & train model ----
FROM python:3.12.0-slim AS build
WORKDIR /src
COPY requirements.txt .
RUN pip install --no-cache-dir --prefix=/install -r requirements.txt
COPY app ./app
RUN PYTHONPATH=/install/lib/python3.12/site-packages python -m app.model

# ---- runtime stage: small, non-root ----
FROM python:3.12.0-slim
ARG MODEL_VERSION=v1
ENV MODEL_VERSION=${MODEL_VERSION} PYTHONUNBUFFERED=1
WORKDIR /srv
COPY --from=build /install /usr/local
COPY --from=build /src/app ./app
RUN useradd -u 10001 -m appuser
USER 10001
EXPOSE 8000
HEALTHCHECK CMD python -c "import urllib.request;urllib.request.urlopen('http://localhost:8000/healthz')"
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
