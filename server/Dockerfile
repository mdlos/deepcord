FROM python:3.12-slim

WORKDIR /app

COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

RUN useradd --create-home --shell /bin/bash deepcord \
    && chown -R deepcord:deepcord /app

USER deepcord

EXPOSE 8081

CMD ["python", "server_admin.py"]
