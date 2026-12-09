FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
EXPOSE 5000
# --preload : app.py (création de la table et du compte admin) est chargé une seule fois, avant les workers.
CMD ["gunicorn", "-b", "0.0.0.0:5000", "-w", "2", "--timeout", "180", "--preload", "app:app"]
