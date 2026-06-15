# Cornerstone real-estate MCP server (STDIO). Build: docker build -t cornerstone-mcp .
# Run (stdio): docker run --rm -i --env-file .env cornerstone-mcp
FROM python:3.12-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# MCP communicates over stdio; keep stdin open when running interactively (-i).
CMD ["python", "main.py"]
