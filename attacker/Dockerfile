FROM python:3.15-slim

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY attacker.py common.py ./
COPY attacks ./attacks

# no need to run as root
RUN useradd --create-home lab
USER lab

# -u so the output shows up in docker logs right away
CMD ["python", "-u", "attacker.py"]
