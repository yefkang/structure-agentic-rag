from pydantic import BaseModel, Field
from typing import List, Optional, Literal


# Analysis Result for a Single Reference Snippet
class ReferenceAnalysis(BaseModel):
    ref_id: str = Field(description="Reference snippet's corresponding ref_id")
    relevance_score: int = Field(description="Relevance score (0-10)")
    is_relevant: bool = Field(description="Does this Reference snippet contain information directly relevant to the question")
    reasoning: str = Field(description="Reason for judgment, explain why it is relevant or irrelevant")

# Overall Decision Result
class PlanDecision(BaseModel):
    # Step 1: Analyze List
    analyses: List[ReferenceAnalysis] = Field(description="Analysis of each reference snippet individually")
    
    # Step 2: Comprehensive Judgment
    conclusion: str = Field(description="Comprehensive conclusion based on the above analysis")
    final_action: Literal["STOP", "EXPLORE"] = Field(description="Next action: Select STOP if the information is sufficient to answer the question, otherwise select EXPLORE")
    
    # Step 3: If exploration is required, fill in parameters (optional)
    explore_node_id: Optional[str] = Field(description="If EXPLORE is selected, specify which node to explore", default=None)
    explore_patterns: Optional[List[str]] = Field(description="If EXPLORE is selected, specify the list of search keywords", default=None)