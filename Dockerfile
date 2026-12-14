FROM python:3.11-slim
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 YOLO_OFFLINE=true TRAFFIC_DEVICE=cpu
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends libgl1 libglib2.0-0 libgomp1 ca-certificates \
    && rm -rf /var/lib/apt/lists/*
COPY requirements.txt .
RUN pip install --no-cache-dir --index-url https://download.pytorch.org/whl/cpu torch torchvision \
    && pip install --no-cache-dir -r requirements.txt
COPY scripts/install_road_models.py scripts/
RUN python scripts/install_road_models.py
COPY assets/models/idd-road-vehicles-yolo26n.pt assets/models/
COPY data/india_rto_codes.csv data/
COPY reports/ reports/
COPY src/ src/
COPY README.md .
RUN useradd --create-home --uid 10001 traffic && mkdir -p uploads evidence \
    && chown -R traffic:traffic data uploads evidence
USER traffic
HEALTHCHECK --interval=30s --timeout=10s --start-period=120s CMD python -c "from urllib.request import urlopen; urlopen('http://127.0.0.1:8000/api/health',timeout=5)"
CMD ["python", "-m", "src.main", "--host", "0.0.0.0", "--source", "synthetic_sim"]
