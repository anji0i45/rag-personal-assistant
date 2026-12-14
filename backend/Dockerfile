FROM python:3.14-slim-bookworm
LABEL org.opencontainers.image.source="https://github.com/anji0i45/rag-personal-assistant"
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1
WORKDIR /opt/petal/backend
RUN apt-get update && apt-get install -y --no-install-recommends curl libgl1 libglib2.0-0 libgomp1 \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --create-home --uid 10001 petal \
    && mkdir -p /opt/petal/data/uploads /opt/petal/data/minilm \
    && chown -R petal:petal /opt/petal/data
COPY requirements.lock .
RUN pip install --no-cache-dir -r requirements.lock && pip check
COPY download_model.py start.py ./
COPY app ./app
USER petal
EXPOSE 8000
CMD ["python", "start.py"]
