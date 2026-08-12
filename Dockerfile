FROM python:3.12-slim
WORKDIR /app
COPY webapp/requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY webapp/ .
ENV PORT=10000
CMD gunicorn app:app --bind 0.0.0.0:$PORT
