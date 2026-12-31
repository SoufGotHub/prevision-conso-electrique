FROM python:3.12-slim
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY . .
RUN useradd --create-home conso && mkdir -p donnees modeles && chown -R conso /app
USER conso
EXPOSE 8000
CMD ["uvicorn", "conso.api:app", "--host", "0.0.0.0", "--port", "8000"]
