FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY main.py ask.py demo_ui.py ./
COPY src ./src
COPY state ./state
RUN mkdir -p /app/data/articles /app/state

# Supports both `docker run -e API_KEY=... <image>` and `docker run -e API_KEY=... <image> main.py`
ENTRYPOINT ["python"]
CMD ["main.py"]
