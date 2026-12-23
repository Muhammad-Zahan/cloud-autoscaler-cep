FROM python:3.11-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install -r requirements.txt
COPY app.py .
CMD ["gunicorn", "-w", "1", "--threads", "16", "-b", "0.0.0.0:5000", "app:app"]
