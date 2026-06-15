# Real-estate MCP server (STDIO). Build: docker build -t realestate-mcp .
# Run (stdio): docker run --rm -i --env-file .env realestate-mcp
FROM python:3.12-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# MCP communicates over stdio; keep stdin open when running interactively (-i).
CMD ["python", "main.py"]
