from __future__ import annotations
import glob
import os
from pyspark.sql import SparkSession
import boto3
from evallakehouse.config.settings import Settings, get_settings

_IVY_JARS = os.path.expanduser("~/.ivy2/jars")
_PYSPARK_VERSION = __import__("pyspark").__version__[:3]  # e.g. "3.3"
_JAR_PATTERNS = [
    f"org.apache.iceberg_iceberg-spark-runtime-{_PYSPARK_VERSION}_2.12-*.jar",
    "org.apache.hadoop_hadoop-aws-3.3.4.jar",
    "com.amazonaws_aws-java-sdk-bundle-1.12.262.jar",
    "software.amazon.awssdk_bundle-*.jar",
    f"org.apache.spark_spark-sql-kafka-0-10_2.12-{_PYSPARK_VERSION}*.jar",
    f"org.apache.spark_spark-token-provider-kafka-0-10_2.12-{_PYSPARK_VERSION}*.jar",
    "org.apache.kafka_kafka-clients-3.4.1.jar",
    "org.apache.commons_commons-pool2-2.11.1.jar",
]


def _local_jars() -> str | None:
    """JAR paths from ivy cache for host-side SparkSession. Returns None inside Docker."""
    found = [m[0] for p in _JAR_PATTERNS if (m := glob.glob(os.path.join(_IVY_JARS, p)))]
    return ",".join(found) if found else None


class IcebergCatalog:
    def __init__(self, settings: Settings | None = None):
        self.cfg = settings or get_settings()
        self.spark: SparkSession | None = None

    def _aws_credentials(self) -> tuple[str, str]:
        """General AWS credentials for s3a (checkpoints). Uses root/admin key, not polaris-user."""
        if self.cfg.aws.access_key_id and self.cfg.aws.secret_access_key:
            return self.cfg.aws.access_key_id, self.cfg.aws.secret_access_key
        session = boto3.Session(profile_name=self.cfg.aws.profile or None)
        creds = session.get_credentials().resolve()
        return creds.access_key, creds.secret_key

    def _polaris_s3_credentials(self) -> tuple[str, str]:
        """Polaris-user credentials for Iceberg S3FileIO (assumes role via Polaris)."""
        key = os.environ.get("POLARIS_AWS_ACCESS_KEY_ID", "")
        secret = os.environ.get("POLARIS_AWS_SECRET_ACCESS_KEY", "")
        if key and secret:
            return key, secret
        return self._aws_credentials()

    def create_spark_session(self) -> SparkSession:
        access_key, secret_key = self._aws_credentials()
        polaris_key, polaris_secret = self._polaris_s3_credentials()
        p = self.cfg.polaris
        s3 = self.cfg.s3
        sp = self.cfg.spark
        region = s3.region

        builder = SparkSession.builder.appName(sp.app_name).master(sp.master)
        if jars := _local_jars():
            builder = builder.config("spark.jars", jars)

        self.spark = (
            builder
            .config("spark.sql.extensions",
                    "org.apache.iceberg.spark.extensions.IcebergSparkSessionExtensions")
            .config("spark.sql.catalogImplementation", "in-memory")
            .config("spark.sql.warehouse.dir", "/tmp/spark-warehouse")
            .config(f"spark.sql.catalog.{self.cfg.iceberg.catalog}",
                    "org.apache.iceberg.spark.SparkCatalog")
            .config(f"spark.sql.catalog.{self.cfg.iceberg.catalog}.catalog-impl",
                    "org.apache.iceberg.rest.RESTCatalog")
            .config(f"spark.sql.catalog.{self.cfg.iceberg.catalog}.uri",
                    f"{p.uri}/api/catalog")
            .config(f"spark.sql.catalog.{self.cfg.iceberg.catalog}.credential",
                    f"{p.client_id}:{p.client_secret}")
            .config(f"spark.sql.catalog.{self.cfg.iceberg.catalog}.warehouse",
                    p.warehouse)
            .config(f"spark.sql.catalog.{self.cfg.iceberg.catalog}.scope",
                    "PRINCIPAL_ROLE:ALL")
            .config("spark.hadoop.fs.s3.impl", "org.apache.hadoop.fs.s3a.S3AFileSystem")
            .config(f"spark.sql.catalog.{self.cfg.iceberg.catalog}.s3.region", region)
            .config(f"spark.sql.catalog.{self.cfg.iceberg.catalog}.client.region", region)
            .config(f"spark.sql.catalog.{self.cfg.iceberg.catalog}.s3.access-key-id", polaris_key)
            .config(f"spark.sql.catalog.{self.cfg.iceberg.catalog}.s3.secret-access-key", polaris_secret)
            .config("spark.hadoop.fs.s3a.access.key", access_key)
            .config("spark.hadoop.fs.s3a.secret.key", secret_key)
            .config("spark.hadoop.fs.s3a.region", region)
            .config("spark.driver.extraJavaOptions", f"-Daws.region={region}")
            .config("spark.executor.extraJavaOptions", f"-Daws.region={region}")
            .config("spark.sql.adaptive.enabled", "true")
            .config("spark.sql.adaptive.coalescePartitions.enabled", "true")
            .getOrCreate()
        )
        self.spark.sparkContext.setLogLevel("WARN")
        return self.spark

    def get_or_create(self) -> SparkSession:
        if self.spark is None:
            return self.create_spark_session()
        return self.spark

    def stop(self):
        if self.spark:
            self.spark.stop()
            self.spark = None
