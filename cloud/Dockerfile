# The renderer and what draws a day with it in the cloud (cloud/render_day.py). Public, like this repository:
# no shore, no keys. Built by .github/workflows/cloud-image.yml.
FROM python:3.9-slim
LABEL org.opencontainers.image.source="https://github.com/edd426/listening_point"
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY renderers renderers
COPY shorekit shorekit
COPY tools/azblob.py tools/shore_sync.py tools/listener.py tools/
COPY cloud/render_day.py cloud/
RUN python -m compileall -q renderers shorekit tools cloud
USER nobody
CMD ["python", "cloud/render_day.py"]
