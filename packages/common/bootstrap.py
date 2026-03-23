from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from packages.agents.deepagents_runtime import DeepAgentsPlannerRuntime
from packages.common.config import ROOT_DIR, get_settings, load_yaml_config
from packages.common.cache import CacheStore, LocalCacheStore, RedisCacheStore
from packages.common.azure_openai import AzureOpenAIClient
from packages.common.repository import FileRepository, PostgresRepository, Repository
from packages.connectors.dr.service import DRConnector
from packages.connectors.tariff.service import TariffConnector
from packages.connectors.weather.service import WeatherConnector
from packages.domain.services import (
    CriticService,
    EvaluatorService,
    ExecutorService,
    GoalInterpreterService,
    MemoryService,
    PlannerService,
    PolicyEngine,
    StateTranslatorService,
)
from packages.memory.embedding_service import AzureEmbeddingService, DeterministicEmbeddingService
from packages.memory.recall_service import SemanticRecallService
from packages.memory.service import VectorMemoryService
from packages.memory.vector_store import LocalVectorStore, PgvectorVectorStore, QdrantVectorStore
from packages.tools.degradation_tool.service import DegradationEstimator
from packages.tools.optimizer_tool.service import OptimizerTool


@dataclass
class Container:
    repository: Repository
    cache_store: CacheStore
    state_translator: StateTranslatorService
    goal_interpreter: GoalInterpreterService
    planner: PlannerService
    critic: CriticService
    policy_engine: PolicyEngine
    executor: ExecutorService
    evaluator: EvaluatorService
    memory_service: MemoryService
    semantic_recall_service: SemanticRecallService
    tariff_connector: TariffConnector
    weather_connector: WeatherConnector
    dr_connector: DRConnector
    azure_openai_client: AzureOpenAIClient


@lru_cache(maxsize=1)
def get_container() -> Container:
    settings = get_settings()
    policy_config = load_yaml_config(ROOT_DIR / "configs" / "policies" / "default.yaml")
    planner_config = load_yaml_config(ROOT_DIR / "configs" / "prompts" / "planner.yaml")
    repository: Repository
    if settings.storage_backend == "postgres":
        repository = PostgresRepository(settings.postgres_dsn)
    else:
        repository = FileRepository(runtime_dir=Path(settings.runtime_dir))
    cache_store: CacheStore
    if settings.cache_backend == "redis":
        cache_store = RedisCacheStore(settings.redis_url)
    else:
        cache_store = LocalCacheStore()
    degradation_estimator = DegradationEstimator()
    optimizer_tool = OptimizerTool(degradation_estimator)
    azure_openai_client = AzureOpenAIClient(settings)
    fallback_embedding = DeterministicEmbeddingService(settings.vector_dimension)
    embedding_service = (
        AzureEmbeddingService(settings, fallback=fallback_embedding)
        if settings.embedding_provider == "azure"
        else fallback_embedding
    )
    vector_memory_service = _build_vector_memory_service(settings, embedding_service)
    memory_service = MemoryService(repository, cache_store, vector_memory_service=vector_memory_service)
    semantic_recall_service = SemanticRecallService(vector_memory_service)
    deepagents_runtime = DeepAgentsPlannerRuntime(
        settings,
        azure_openai_client,
        semantic_recall_service=semantic_recall_service,
    )
    tariff_connector = TariffConnector(settings.connector_data_dir)
    weather_connector = WeatherConnector(settings)
    dr_connector = DRConnector(settings.connector_data_dir)
    return Container(
        repository=repository,
        cache_store=cache_store,
        state_translator=StateTranslatorService(settings),
        goal_interpreter=GoalInterpreterService(settings),
        planner=PlannerService(
            settings,
            planner_config,
            optimizer_tool,
            azure_openai_client,
            deepagents_runtime=deepagents_runtime,
        ),
        critic=CriticService(azure_openai_client),
        policy_engine=PolicyEngine(policy_config, autonomy_mode=settings.autonomy_mode),
        executor=ExecutorService(),
        evaluator=EvaluatorService(),
        memory_service=memory_service,
        semantic_recall_service=semantic_recall_service,
        tariff_connector=tariff_connector,
        weather_connector=weather_connector,
        dr_connector=dr_connector,
        azure_openai_client=azure_openai_client,
    )


def _build_vector_memory_service(settings, embedding_service) -> VectorMemoryService:
    if settings.vector_backend == "pgvector":
        vector_store = PgvectorVectorStore(
            settings.postgres_dsn,
            dimension=settings.vector_dimension,
            table_name=settings.pgvector_table,
        )
    elif settings.vector_backend == "qdrant":
        vector_store = QdrantVectorStore(
            settings.qdrant_url,
            collection_name=settings.qdrant_collection,
            dimension=settings.vector_dimension,
        )
    else:
        vector_store = LocalVectorStore()
    return VectorMemoryService(
        embedding_service=embedding_service,
        vector_store=vector_store,
        top_k=settings.vector_memory_top_k,
    )
