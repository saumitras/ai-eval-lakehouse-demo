from __future__ import annotations
from dataclasses import dataclass, field
from functools import lru_cache
import os
from dotenv import load_dotenv

load_dotenv(dotenv_path=os.path.join(os.path.dirname(__file__), "../../ops/.env"), override=False)


def _env(key: str, default: str = "") -> str:
    return os.environ.get(key, default)


@dataclass
class AWSConfig:
    region: str = field(default_factory=lambda: _env("AWS_REGION", "us-east-1"))
    profile: str = field(default_factory=lambda: _env("AWS_PROFILE", ""))
    access_key_id: str = field(default_factory=lambda: _env("AWS_ACCESS_KEY_ID", ""))
    secret_access_key: str = field(default_factory=lambda: _env("AWS_SECRET_ACCESS_KEY", ""))


@dataclass
class S3Config:
    bucket: str = field(default_factory=lambda: _env("S3_BUCKET", "<your-s3-bucket>"))
    warehouse_path: str = field(default_factory=lambda: _env("S3_WAREHOUSE_PATH", "iceberg/warehouse"))
    region: str = field(default_factory=lambda: _env("AWS_REGION", "us-east-1"))

    @property
    def warehouse_uri(self) -> str:
        return f"s3://{self.bucket}/{self.warehouse_path}"


@dataclass
class PolarisConfig:
    uri: str = field(default_factory=lambda: _env("POLARIS_URI", "http://localhost:8181"))
    warehouse: str = field(default_factory=lambda: _env("POLARIS_WAREHOUSE", "eval_catalog"))
    client_id: str = field(default_factory=lambda: _env("POLARIS_CLIENT_ID", ""))
    client_secret: str = field(default_factory=lambda: _env("POLARIS_CLIENT_SECRET", ""))
    role_arn: str = field(default_factory=lambda: _env("POLARIS_ROLE_ARN", ""))


@dataclass
class KafkaConfig:
    bootstrap_servers: str = field(default_factory=lambda: _env("KAFKA_BOOTSTRAP_SERVERS", "localhost:9092"))
    topic_traces: str = field(default_factory=lambda: _env("KAFKA_TOPIC_TRACES", "agent-traces"))
    topic_metrics: str = field(default_factory=lambda: _env("KAFKA_TOPIC_METRICS", "agent-metrics"))
    group_id: str = field(default_factory=lambda: _env("KAFKA_GROUP_ID", "eval-lakehouse"))


@dataclass
class SparkConfig:
    master: str = field(default_factory=lambda: _env("SPARK_MASTER", "local[*]"))
    app_name: str = field(default_factory=lambda: _env("SPARK_APP_NAME", "eval-lakehouse"))


@dataclass
class IcebergConfig:
    catalog: str = field(default_factory=lambda: _env("ICEBERG_CATALOG", "polaris"))
    namespace: str = field(default_factory=lambda: _env("ICEBERG_NAMESPACE", "analytics"))

    def full_table(self, table: str) -> str:
        return f"{self.catalog}.{self.namespace}.{table}"


@dataclass
class DeepEvalConfig:
    judge_provider: str = field(default_factory=lambda: _env("JUDGE_PROVIDER", "openai"))
    judge_model: str = field(default_factory=lambda: _env("DEEPEVAL_JUDGE_MODEL", "gpt-5.4-nano"))
    openai_api_key: str = field(default_factory=lambda: _env("OPENAI_API_KEY", ""))
    google_api_key: str = field(default_factory=lambda: _env("GOOGLE_API_KEY", ""))


@dataclass
class AgentConfig:
    cls_path: str = field(default_factory=lambda: _env(
        "DEFAULT_AGENT_CLS", "evallakehouse.agents.openai_agent.OpenAIAgent"
    ))
    inference_provider: str = field(default_factory=lambda: _env("INFERENCE_PROVIDER", "openai"))
    model: str = field(default_factory=lambda: _env("AGENT_MODEL", "gpt-5.4-nano"))
    openai_api_key: str = field(default_factory=lambda: _env("OPENAI_API_KEY", ""))
    adk_model: str = field(default_factory=lambda: _env("ADK_MODEL", "gemini-2.5-flash-lite"))
    google_api_key: str = field(default_factory=lambda: _env("GOOGLE_API_KEY", ""))


@dataclass
class ClusterSummaryConfig:
    enabled: bool = field(default_factory=lambda: _env("CLUSTER_SUMMARY_ENABLED", "false").lower() == "true")


@dataclass
class PostgresConfig:
    host: str = field(default_factory=lambda: _env("POSTGRES_HOST", "localhost"))
    port: int = field(default_factory=lambda: int(_env("POSTGRES_PORT", "5432")))
    user: str = field(default_factory=lambda: _env("POSTGRES_USER", "airflow"))
    password: str = field(default_factory=lambda: _env("POSTGRES_PASSWORD", "airflow"))
    db: str = field(default_factory=lambda: _env("POSTGRES_DB", "airflow"))

    @property
    def dsn(self) -> str:
        return f"host={self.host} port={self.port} dbname={self.db} user={self.user} password={self.password}"


@dataclass
class APIConfig:
    host: str = field(default_factory=lambda: _env("API_HOST", "0.0.0.0"))
    port: int = field(default_factory=lambda: int(_env("API_PORT", "8000")))


@dataclass
class Settings:
    aws: AWSConfig = field(default_factory=AWSConfig)
    s3: S3Config = field(default_factory=S3Config)
    polaris: PolarisConfig = field(default_factory=PolarisConfig)
    kafka: KafkaConfig = field(default_factory=KafkaConfig)
    spark: SparkConfig = field(default_factory=SparkConfig)
    iceberg: IcebergConfig = field(default_factory=IcebergConfig)
    deepeval: DeepEvalConfig = field(default_factory=DeepEvalConfig)
    agent: AgentConfig = field(default_factory=AgentConfig)
    cluster_summary: ClusterSummaryConfig = field(default_factory=ClusterSummaryConfig)
    api: APIConfig = field(default_factory=APIConfig)
    postgres: PostgresConfig = field(default_factory=PostgresConfig)


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
