FROM python:3.12-slim

WORKDIR /work
# matplotlib wants a writable folder for its font cache
ENV MPLCONFIGDIR=/tmp/matplotlib
COPY requirements.txt /tmp/requirements.txt
RUN pip install --no-cache-dir -r /tmp/requirements.txt

# no need to run as root
RUN useradd --create-home lab
USER lab

CMD ["python", "analysis/analyze.py"]
