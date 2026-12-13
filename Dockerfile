FROM python:3.11-slim
RUN apt-get update && apt-get install -y --no-install-recommends gcc libc6-dev make && rm -rf /var/lib/apt/lists/*
WORKDIR /workspace
COPY . /opt/axiom0
RUN pip install --no-cache-dir /opt/axiom0
ENTRYPOINT ["axiom"]
CMD ["--help"]
