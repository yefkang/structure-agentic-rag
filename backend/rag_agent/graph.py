from langgraph.graph import StateGraph, START, END
from rag_agent.state import AgentState

from rag_agent.nodes import (
    retrieve_node,
    plan_node,
    execute_tools_node,
    generate_node,
    router,
    router_retrieve
)

workflow = StateGraph(AgentState)

# add node
workflow.add_node("retrieve", retrieve_node)
workflow.add_node("plan_and_decide", plan_node)
workflow.add_node("execute_tools", execute_tools_node)
workflow.add_node("generate", generate_node)

# conditional edges: Retrieve -> (Generate OR Plan)
workflow.add_edge(START, "retrieve")
workflow.add_conditional_edges(
    "retrieve",
    router_retrieve,
    {
        "generate": "generate",
        "plan_and_decide": "plan_and_decide"
    }
    )

# conditional edges: Plan -> (Generate OR Tools)
workflow.add_conditional_edges(
    "plan_and_decide",
    router,
    {
        "generate": "generate",
        "execute_tools": "execute_tools"
    }
)

# Tools -> Generate
workflow.add_edge("execute_tools", "generate")
workflow.add_edge("generate", END)

# compile graph
graph = workflow.compile()