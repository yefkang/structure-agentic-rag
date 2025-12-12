from langgraph.graph import StateGraph, START, END
from data_agent.state import OverallState

from data_agent.nodes import (
    parser_document,
    generate_document_structure,
    split_chunks,
    struct_data,
    extract_points,
    save_data
)


builder = StateGraph(OverallState)

builder.add_node('parser_document', parser_document)
builder.add_node('generate_structure', generate_document_structure)
builder.add_node('split_chunks', split_chunks)
builder.add_node('extract_points', extract_points)
builder.add_node('struct_data', struct_data)
builder.add_node('save_data', save_data)


builder.add_edge(START, 'parser_document')
builder.add_edge('parser_document', 'generate_structure')
builder.add_edge('generate_structure', 'split_chunks')
builder.add_edge('split_chunks', 'extract_points')
builder.add_edge('extract_points', 'struct_data')
builder.add_edge('struct_data', 'save_data')
builder.add_edge('save_data', END)

graph = builder.compile()


