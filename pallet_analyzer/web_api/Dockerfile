FROM python:3.11-slim
WORKDIR /app
COPY . /app
RUN pip install -e ".[api,billing]"
EXPOSE 8000
CMD ["uvicorn", "web_api.main:app", "--host", "0.0.0.0", "--port", "8000"]
