import os
from crewai import Agent, Task, Crew, LLM
import yaml

def load_yaml(path):
    with open(path, "r") as f:
        return yaml.safe_load(f)

agents_config = load_yaml("app/crew/agents.yaml")
tasks_config = load_yaml("app/crew/tasks.yaml")

llm = LLM(
    model="llama3-70b-8192",
    api_key=os.getenv("GROK_API_KEY"),
    base_url="https://api.x.ai/v1"
)

def run_audit(score, research_data):

    research_agent = Agent(
        **agents_config["research_analyst"],
        llm=llm
    )

    audit_agent = Agent(
        **agents_config["product_auditor"],
        llm=llm
    )

    # 🔥 Embed data directly inside description
    research_task = Task(
        description=f"""
        Analyze the following ingredient research data:

        {research_data}

        Provide a scientific health risk breakdown.
        """,
        expected_output="Structured scientific risk summary.",
        agent=research_agent
    )

    audit_task = Task(
        description=f"""
        Product health score: {score}

        Ingredient research summary:
        {research_data}

        Generate final audit summary with:
        - Risk explanation
        - Consumer-friendly advice
        - Overall health interpretation
        """,
        expected_output="Final structured product audit report.",
        agent=audit_agent
    )

    crew = Crew(
        agents=[research_agent, audit_agent],
        tasks=[research_task, audit_task],
        verbose=False
    )

    return crew.kickoff()