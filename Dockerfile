# Image for the mfg-agent HTTP API.
# Build:  docker build -t mfg-agent .
# Run:    docker run --rm -p 8000:8000 -e DASHSCOPE_API_KEY=$DASHSCOPE_API_KEY mfg-agent
FROM python:3.12-slim

WORKDIR /app

# Install dependencies first: this layer is cached and only rebuilt when requirements.txt changes
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Then copy the code and the prebuilt index (chunks.jsonl + chunk_vectors.npy)
COPY . .

EXPOSE 8000

# 0.0.0.0 = listen on every network interface, so requests from outside the container reach it
CMD ["uvicorn", "api:app", "--host", "0.0.0.0", "--port", "8000"]
