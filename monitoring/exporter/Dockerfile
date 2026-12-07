FROM python:3.12-slim

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY exporter.py .

# no need to run as root
RUN useradd --create-home lab
USER lab

CMD ["python", "-u", "exporter.py"]
