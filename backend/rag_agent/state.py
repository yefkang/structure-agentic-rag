
from typing import TypedDict, Annotated, Dict, List
from langgraph.graph import add_messages


class AgentState(TypedDict):
    messages: Annotated[list, add_messages]
    query: str                          
    formatted_references: List[str]           
    grep_info: List[str]            
    node_data_map: Dict                 
    doc_data_map: Dict                  
    final_answer: str 