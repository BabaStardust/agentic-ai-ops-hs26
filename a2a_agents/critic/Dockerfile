# Hugging Face Spaces (Docker SDK) expects the app on port 7860.
FROM python:3.13-slim

RUN useradd --create-home --uid 1000 user
USER user
ENV PATH="/home/user/.local/bin:$PATH" HOST=0.0.0.0 PORT=7860
WORKDIR /home/user/app

COPY --chown=user requirements.txt .
RUN pip install --no-cache-dir --user -r requirements.txt
COPY --chown=user server.py .

EXPOSE 7860
CMD ["python", "server.py"]
