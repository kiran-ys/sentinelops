FROM python:3.12-slim
RUN pip install --no-cache-dir kubernetes==31.0.0 && useradd -u 10001 -m healer
WORKDIR /srv
COPY healer.py .
USER 10001
CMD ["python", "healer.py"]
