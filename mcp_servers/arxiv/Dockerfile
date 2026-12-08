FROM python:3.13-slim

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY server.py .

# Listen on all interfaces inside the container
ENV HOST=0.0.0.0 PORT=8080
EXPOSE 8080

RUN useradd --create-home mcp
USER mcp

CMD ["python", "server.py"]
