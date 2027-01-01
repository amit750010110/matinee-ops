# One image for every machine. Nothing here changes between a laptop and the server.
FROM python:3.12-slim

WORKDIR /app
# The list of packages first: this layer is rebuilt only when the list changes.
COPY deploy/requirements-serve.txt .
RUN pip install --no-cache-dir -r requirements-serve.txt

# The code and the model last: they change most often.
COPY params.yaml ./
COPY src ./src
COPY models ./models
COPY reports/predictions ./reports/predictions

RUN useradd --create-home booth
USER booth
EXPOSE 8000
HEALTHCHECK CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/health')"
CMD ["python", "-m", "uvicorn", "src.booth.serve:app", "--host", "0.0.0.0", "--port", "8000"]
