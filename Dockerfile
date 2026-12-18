FROM python:3.12-slim AS build
RUN apt-get update && apt-get install -y --no-install-recommends gcc libc6-dev
COPY engine/search.c /tmp/search.c
RUN gcc -O3 -std=c11 /tmp/search.c -o /tmp/solver
FROM python:3.12-slim
WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 EDGE_STATE=/app/state
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && mkdir state && chown 10001:10001 state
COPY --from=build /tmp/solver ./solver
COPY app.py auth.py verify.py hunt.py enrollment.pem ./
COPY data/eternity2/eternity2_256.csv data/eternity2/
COPY archive/original/solutions_double_set_search/ archive/original/solutions_double_set_search/
COPY records/ records/
COPY web/ web/
USER 10001:10001
EXPOSE 8050
CMD ["gunicorn","--bind","0.0.0.0:8050","--workers","1","--threads","4","app:server"]
