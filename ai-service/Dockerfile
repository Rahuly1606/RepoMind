FROM python:3.12.10-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt && mkdir /data && chown 10001 /data
COPY ranking.txt .
RUN pip install --no-cache-dir -r ranking.txt
COPY *.py ./
COPY migrations migrations
USER 10001
CMD ["python","-m","uvicorn","main:app","--host","0.0.0.0","--no-access-log"]
