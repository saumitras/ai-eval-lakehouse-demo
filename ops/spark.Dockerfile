FROM apache/spark:3.5.0-python3

USER root

RUN apt-get update && apt-get install -y --no-install-recommends gettext-base && rm -rf /var/lib/apt/lists/*
RUN pip install --no-cache-dir boto3 python-dotenv

# Download JARs directly into Spark's jars dir — no classpath config needed
RUN curl -fL -o /opt/spark/jars/iceberg-spark-runtime.jar \
      https://repo1.maven.org/maven2/org/apache/iceberg/iceberg-spark-runtime-3.5_2.12/1.5.0/iceberg-spark-runtime-3.5_2.12-1.5.0.jar && \
    curl -fL -o /opt/spark/jars/hadoop-aws.jar \
      https://repo1.maven.org/maven2/org/apache/hadoop/hadoop-aws/3.3.4/hadoop-aws-3.3.4.jar && \
    curl -fL -o /opt/spark/jars/aws-java-sdk-bundle.jar \
      https://repo1.maven.org/maven2/com/amazonaws/aws-java-sdk-bundle/1.12.262/aws-java-sdk-bundle-1.12.262.jar && \
    curl -fL -o /opt/spark/jars/awssdk-bundle.jar \
      https://repo1.maven.org/maven2/software/amazon/awssdk/bundle/2.20.18/bundle-2.20.18.jar && \
    curl -fL -o /opt/spark/jars/spark-sql-kafka.jar \
      https://repo1.maven.org/maven2/org/apache/spark/spark-sql-kafka-0-10_2.12/3.5.0/spark-sql-kafka-0-10_2.12-3.5.0.jar && \
    curl -fL -o /opt/spark/jars/spark-token-provider-kafka.jar \
      https://repo1.maven.org/maven2/org/apache/spark/spark-token-provider-kafka-0-10_2.12/3.5.0/spark-token-provider-kafka-0-10_2.12-3.5.0.jar && \
    curl -fL -o /opt/spark/jars/kafka-clients.jar \
      https://repo1.maven.org/maven2/org/apache/kafka/kafka-clients/3.4.1/kafka-clients-3.4.1.jar && \
    curl -fL -o /opt/spark/jars/commons-pool2.jar \
      https://repo1.maven.org/maven2/org/apache/commons/commons-pool2/2.11.1/commons-pool2-2.11.1.jar

# Bake in config template + entrypoint that runs envsubst at startup
COPY ops/spark-defaults.conf.template /opt/spark/conf/spark-defaults.conf.template
COPY ops/spark-entrypoint.sh /spark-entrypoint.sh
RUN chmod +x /spark-entrypoint.sh

WORKDIR /app
ENV PYTHONPATH=/app
ENTRYPOINT ["/spark-entrypoint.sh"]
