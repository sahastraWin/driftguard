FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends default-jre-headless procps \
    && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
# Download the Delta Lake jars at build time so runs work offline.
RUN python -c "from pyspark.sql import SparkSession; from delta import configure_spark_with_delta_pip as c; c(SparkSession.builder.master('local[1]')).getOrCreate().stop()"
ENV PYTHONPATH=/app/src PYTHONDONTWRITEBYTECODE=1
ENTRYPOINT ["python", "-m", "driftguard.cli"]
