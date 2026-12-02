# Bring-your-own container for SageMaker real-time inference; the same image serves the FastAPI app outside SageMaker.
FROM python:3.12-slim
WORKDIR /opt/program
COPY pyproject.toml README.md ./
COPY src ./src
COPY config ./config
COPY serving ./serving
RUN pip install --no-cache-dir torch --index-url https://download.pytorch.org/whl/cpu && pip install --no-cache-dir -e .
ENV BAE_ROOT=/opt/program PYTHONPATH=/opt/program/serving
EXPOSE 8080
CMD ["bae", "serve", "--port", "8080"]
