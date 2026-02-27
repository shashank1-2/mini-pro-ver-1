from fastapi import FastAPI, HTTPException
from app.models.schemas import ProductRequest
from app.services.openfoodfacts_service import fetch_product
from app.services.scoring_service import calculate_score
from app.services.ingredient_selector import select_ingredients
from app.services.research_service import fetch_research
from app.crew.audit_crew import run_audit

app = FastAPI(title="Food Audit API")

@app.post("/audit")
async def audit_product(request: ProductRequest):
    product = await fetch_product(request.query)

    if not product:
        raise HTTPException(status_code=404, detail="Product not found")

    score = calculate_score(product)
    selected = select_ingredients(product)
    research_data = await fetch_research(selected)

    summary = run_audit(score, research_data)

    return {
        "raw_product": product,
        "score": score,
        "selected_ingredients": selected,
        "summary": summary
    }