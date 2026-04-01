import os
import hashlib
import json
import time
from typing import Dict
from dotenv import load_dotenv
from crewai import Agent, Task, Crew, LLM
from cachetools import TTLCache

load_dotenv()

audit_cache = TTLCache(maxsize=200, ttl=86400)

# Increased max_tokens for better summary output
# Token budget: 400 output + 400 input = 800 total per audit
# Well within Groq 6000 TPM limit
llm = LLM(
    model="groq/llama-3.3-70b-versatile",
    api_key=os.getenv("GROQ_API_KEY"),
    temperature=0.2,
    max_tokens=400  # increased from 150 for better summaries
)


def _generate_cache_key(score: int, research_data: Dict) -> str:
    ingredient_names = sorted(research_data.keys())
    payload = json.dumps({
        "score": score,
        "ingredients": ingredient_names
    }, sort_keys=True)
    return hashlib.md5(payload.encode()).hexdigest()


def _compress_research_for_llm(research_data: Dict) -> str:
    """
    Compress research into structured format the LLM can use.
    Each ingredient gets: name, paper title, year, key finding.
    """
    lines = []

    for ingredient, data in research_data.items():
        if not isinstance(data, dict):
            continue

        status = data.get("status", "")

        if status == "skipped":
            continue

        if status in ["rate_limited", "error", "not_found"]:
            lines.append(f"- {ingredient}: no research data found")
            continue

        papers = data.get("papers", [])

        if not papers:
            lines.append(f"- {ingredient}: in database but no summary available")
            continue

        # Use first paper (most relevant since we now sort by relevance)
        paper = papers[0]
        year = paper.get("year", "")
        citations = paper.get("citations", 0)
        finding = paper.get("finding", "No abstract available")

        # Build informative line
        parts = [f"- {ingredient}"]

        meta_parts = []
        if year:
            meta_parts.append(str(year))
        if citations and citations > 50:
            meta_parts.append(f"{citations} citations")

        if meta_parts:
            parts.append(f"({', '.join(meta_parts)})")

        parts.append(f": {finding}")

        lines.append(" ".join(parts))

        # Add second paper if available (for broader perspective)
        if len(papers) > 1:
            paper2 = papers[1]
            finding2 = paper2.get("finding", "")
            year2 = paper2.get("year", "")
            if finding2 and finding2 != "No abstract available":
                lines.append(f"  Also ({year2}): {finding2[:120]}")

    if not lines:
        return "No research data available for the analyzed ingredients."

    return "\n".join(lines)


def _get_score_context(score: int) -> str:
    """Convert numeric score into meaningful context for the LLM."""
    if score >= 75:
        return f"GOOD ({score}/100) - Product is relatively healthy"
    elif score >= 50:
        return f"MODERATE ({score}/100) - Some health concerns"
    elif score >= 25:
        return f"POOR ({score}/100) - Significant health concerns"
    else:
        return f"VERY POOR ({score}/100) - Major health concerns, ultra-processed"


def _run_with_retry(crew: Crew, max_retries: int = 2) -> str:
    for attempt in range(max_retries):
        try:
            result = crew.kickoff()
            return str(result)
        except Exception as e:
            error_msg = str(e).lower()
            if "rate_limit" in error_msg or "429" in error_msg or "tpm" in error_msg:
                wait_time = 30 * (attempt + 1)
                print(f"[Rate Limit] Waiting {wait_time}s (attempt {attempt + 1}/{max_retries})")
                time.sleep(wait_time)
            else:
                print(f"[Crew Error] {e}")
                raise
    raise RuntimeError("Groq rate limit retries exhausted")


def run_audit(score: int, research_data: Dict) -> str:
    """
    Run CrewAI audit with comprehensive summary generation.
    
    Token budget (increased but still safe):
    - System prompt: ~80 tokens
    - Task description: ~200 tokens
    - Research summary: ~300 tokens
    - LLM reasoning: ~100 tokens
    - Output (max 400): ~400 tokens
    Total: ~1080 tokens (well within 6000 TPM)
    """
    cache_key = _generate_cache_key(score, research_data)

    if cache_key in audit_cache:
        print("[Cache] Returning cached audit result")
        return audit_cache[cache_key]

    # Compress research
    research_summary = _compress_research_for_llm(research_data)
    score_context = _get_score_context(score)

    # Count researched ingredients
    researched_count = sum(
        1 for v in research_data.values()
        if isinstance(v, dict) and v.get("status") == "found"
    )

    # Get ingredient names for the prompt
    ingredient_names = [
        name for name, data in research_data.items()
        if isinstance(data, dict) and data.get("status") == "found"
    ]

    # Single agent with clear role
    auditor = Agent(
        role="Food Health Auditor",
        goal="Provide comprehensive, evidence-based food product health analysis",
        backstory=(
            "You are a food toxicology and nutrition expert. "
            "You explain what each ingredient is, its benefits and risks, "
            "and give clear actionable advice. You cite research years when available. "
            "You are balanced — you mention both benefits AND risks."
        ),
        llm=llm,
        verbose=False,
        allow_delegation=False
    )

    # Comprehensive task prompt
    task_description = f"""Analyze this food product and write a health report.

HEALTH SCORE: {score_context}

INGREDIENTS RESEARCHED: {', '.join(ingredient_names) if ingredient_names else 'None available'}

RESEARCH FINDINGS:
{research_summary}

Write your analysis in this EXACT format:

**INGREDIENT ANALYSIS:**
For each researched ingredient, write:
- What it is (1 sentence)
- Benefits (if any)
- Health risks or concerns (cite year from research if available)

**OVERALL HEALTH ASSESSMENT:**
- Main health concern with this product
- Who should be cautious (pregnant women, children, heart conditions, etc.)
- Any benefits this product offers

**VERDICT:** [SAFE / CAUTION / AVOID]
One sentence explaining why.

Be specific and evidence-based. Mention research findings with years.
If an ingredient has both benefits and risks, mention both.
Keep total response under 200 words."""

    task = Task(
        description=task_description,
        expected_output="Structured health report with ingredient analysis, assessment, and verdict",
        agent=auditor
    )

    crew = Crew(
        agents=[auditor],
        tasks=[task],
        verbose=False,
        full_output=False
    )

    result = _run_with_retry(crew)

    audit_cache[cache_key] = result

    # Log token estimate
    input_tokens = len(task_description) // 4
    output_tokens = len(result) // 4
    print(f"[Tokens] Estimated input: ~{input_tokens}, output: ~{output_tokens}, total: ~{input_tokens + output_tokens}")

    return result


def get_audit_cache_stats() -> Dict:
    return {
        "size": len(audit_cache),
        "max_size": audit_cache.maxsize,
        "ttl_seconds": audit_cache.ttl
    }