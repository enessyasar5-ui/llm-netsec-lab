FROM python:3.12-slim

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY budget.py line.py app.py ./

# uid 1000 so it can write its log into ./logs on my machine
RUN useradd --uid 1000 --create-home lab
USER lab

EXPOSE 8000
# one worker on purpose: the budgets live in this process's memory
CMD ["uvicorn", "app:app", "--host", "0.0.0.0", "--port", "8000", "--no-access-log"]
