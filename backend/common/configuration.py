import os
from pydantic import BaseModel, Field
from typing import Any, Optional

from langchain_core.runnables import RunnableConfig


class Configuration(BaseModel):
    """The configuration for the agent."""

    base_url: str = Field(
        default="https://api.deepseek.com",
        metadata={
            "description": "The url of the language model"
        },
    )

    base_model: str = Field(
        default="deepseek-chat",
        metadata={
            "description": "The name of the language model"
        },
    )

    chunk_size: int = Field(default=4000)
    overlap_for_long_chunks: int = Field(default=200)
    concurrency_limit: int = Field(default = 10)

    # Embedding configuration
    embedding_url: str=Field(
        default="http://localhost:11434",
    )
    embedding_model: str = Field(
        default="qwen3-embedding:0.6b",
        metadata={
            "description": "The name of the embedding model to use."
        },
    )

    # Milvus configuration
    db_url: str = Field(default='http://localhost:19530')
    vector_db_name: str = Field(default="rag")
    vector_collection_name: str = Field(default="kps")
    embedding_dimension: int = Field(default=1024)
    max_content_length: int = Field(default=32768)

    embedding_max_length : int = Field(default=8192)
    limit: int = Field(default=10)

    FINAL_TOP_K: int = Field(default=5) # Maximum number of knowledge retrieval selections
    DISTANCE_THRESHOLD: float = Field(default=0.45)  # Vector retrieval score must be greater than 0.45


    # Mongodb Configuration
    mongo_url: str = Field(default="mongodb://localhost:27017/")
    mongo_db: str = Field(default="rag")
    mongo_collection_name: str = Field(default="kps")


    @classmethod
    def from_runnable_config(
        cls, config: Optional[RunnableConfig] = None
    ) -> "Configuration":
        """Create a Configuration instance from a RunnableConfig."""
        configurable = (
            config["configurable"] if config and "configurable" in config else {}
        )

        # Get raw values from environment or config
        raw_values: dict[str, Any] = {
            name: os.environ.get(name.upper(), configurable.get(name))
            for name in cls.model_fields.keys()
        }

        # Filter out None values
        values = {k: v for k, v in raw_values.items() if v is not None}

        return cls(**values)