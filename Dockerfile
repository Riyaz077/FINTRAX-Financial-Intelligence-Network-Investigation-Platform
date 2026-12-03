FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
ENV FCIP_HOST=0.0.0.0 FCIP_DEMO_MODE=1
CMD ["python", "app.py"]
