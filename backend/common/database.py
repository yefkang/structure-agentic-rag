from pymilvus import MilvusClient
from pymongo import MongoClient
from langchain_ollama import OllamaEmbeddings

from common.configuration import Configuration

config = Configuration()

# --- Environment and global resource initialization ---
embedding_url = config.embedding_url
embedding_model_name = config.embedding_model

print("🔄 Initializing database connection pool...")
mongo_client = MongoClient(config.mongo_url)
mongo_db = mongo_client[config.mongo_db]
knowledge_col = mongo_db[config.mongo_collection_name]

milvus_client = MilvusClient(config.db_url)
try:
    milvus_client.using_database(config.vector_db_name)
except:
    pass

embeddings = OllamaEmbeddings(model=embedding_model_name, base_url=embedding_url)
print("✅ Resource initialization complete")

__all__ = ["mongo_client", "knowledge_col","milvus_client", "embeddings"]