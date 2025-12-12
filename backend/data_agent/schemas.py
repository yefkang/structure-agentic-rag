from typing import List, Optional, Dict, Any
from pydantic import BaseModel, Field


class KnowledgePointProperty(BaseModel):
    """Attributes used to store structured information such as tables and API fields"""
    name: str = Field(description="The name of the attribute or field")
    value: str = Field(description="Value or description of the attribute or field")
    details: Optional[dict] = Field(description="Other more detailed structured information, such as enumeration values, rules, etc")


class ChunkProperty(BaseModel):
    """Define attributes related to text chunks"""
    chunk_id: str = Field(description="The unique identifier for the text chunk")
    content: str = Field(description="The actual content of the text chunk")
    headings: List[str] = Field(description="The complete text of all headings contained within the text chunk")


class ExtractedKnowledgePoint(BaseModel):
    """Define a knowledge point extracted by the LLM that has not yet been fully processed"""
    title: str = Field(description="The most concise and general title or name for this knowledge point")
    summary: str = Field(description="A detailed summary of this knowledge point, capturing all its core information")
    raw_content: str = Field(description="The most relevant and complete original text snippet from the chunk that constitutes this knowledge point")
    keywords: List[str] = Field(description="A set of keywords or tags describing the core concepts of this knowledge point")
    properties: Optional[List[KnowledgePointProperty]] = Field(description="If the knowledge point includes structured data like tables, store it here")
    headings: List[str] = Field(description="A list containing headings directly related to the content of this knowledge point")


class LLM_ExtractionOutput(BaseModel):
    """Define the list of knowledge points that the LLM needs to extract from a complete chunk"""
    knowledge_points: List[ExtractedKnowledgePoint]


class StructKnowledgePoint(BaseModel):
    """Define the final processed knowledge point, to be stored in our knowledge base"""
    knowledge_point_id: str
    title: str
    summary: str
    raw_content: str
    keywords: List[str]
    properties: Optional[List[KnowledgePointProperty]]
    headings: List[str]
    hierarchy: List[Dict[str, Any]] = Field(description="Hierarchy path information of the knowledge point within the document structure")
    meta_data: Optional[Dict[str, Any]] = Field(description="Other metadata related to the knowledge point")


class StructDocNode(BaseModel):
    """Define structural knowledge, to be stored in our knowledge base"""
    node_heading: str
    node_id: str
    title: str
    summary: str
    keywords: List[str]
    knowledge_point_ids: List[str] = Field(description="A list of knowledge point IDs associated with this structural knowledge")
    child_paths: List[str] = Field(description="A list of child node paths for this structural knowledge")
    hierarchy: List[Dict[str, Any]] = Field(description="Hierarchy path information of the structural knowledge within the document structure")
    meta_data: Optional[Dict[str, Any]] = Field(description="Other metadata related to the structural knowledge")



class SemanticUnit:
    """Define a semantic unit, containing context, full content, and original heading line"""
    def __init__(self, heading: str, content: str, raw_heading: str = ""):
        self.heading = heading
        self.content = content
        self.length = len(content)

    def __repr__(self):
        return f"SemanticUnit(heading='{self.heading}', length={self.length})"