from typing import TypedDict, Annotated
from langgraph.graph import add_messages

from data_agent.schemas import (
    ChunkProperty,
    StructKnowledgePoint
)

class OverallState(TypedDict):
    messages: Annotated[list, add_messages]
    doc_info: dict
    doc_structure: dict
    meta_data: dict
    doc_node: dict
    chunks : list[ChunkProperty]
    points : list[StructKnowledgePoint]