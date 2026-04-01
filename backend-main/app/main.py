from dotenv import load_dotenv
load_dotenv()

from fastapi import FastAPI, HTTPException
from app.models.schemas import ProductRequest
from app.services.openfoodfacts_service import fetch_product
from app.services.scoring_service import calculate_score, get_score_breakdown
from app.services.ingredient_selector import select_ingredients, get_ingredient_analysis
from app.services.research_service import fetch_research
from app.crew.audit_crew import run_audit, get_audit_cache_stats
from app.services.cache_service import get_cache_stats

app = FastAPI(
    title="Food Transparency Engine",
    description="AI-powered food product health analysis",
    version="1.0.0"
)


@app.post("/audit")
async def audit_product(request: ProductRequest):
    """
    Main audit endpoint.
    
    Flow:
    1. Fetch product from Open Food Facts
    2. Calculate health score
    3. Select suspicious ingredients for research
    4. Fetch research from OpenAlex
    5. Generate AI summary via CrewAI + Groq
    """
    # 1. Fetch product
    product = await fetch_product(request.query)
    
    if not product:
        raise HTTPException(
            status_code=404,
            detail="Product not found in Open Food Facts database"
        )
    
    # 2. Calculate score
    score = calculate_score(product)
    
    # 3. Select ingredients (limit to 3 for token budget)
    selected_ingredients = select_ingredients(product, limit=3)
    
    # 4. Fetch research from OpenAlex
    research_data = await fetch_research(selected_ingredients)
    
    # 5. Generate AI summary
    summary = run_audit(score, research_data)
    
    # Build response
    return {
        "product_name": product.get("product_name", "Unknown"),
        "brands": product.get("brands", "Unknown"),
        "score": score,
        "nova_group": product.get("nova_group"),
        "nutriscore_grade": product.get("nutriscore_grade"),
        "selected_ingredients": selected_ingredients,
        "research_data": research_data,
        "summary": str(summary)
    }


@app.post("/audit/detailed")
async def audit_product_detailed(request: ProductRequest):
    """
    Detailed audit with full breakdown — useful for debugging.
    """
    product = await fetch_product(request.query)
    
    if not product:
        raise HTTPException(status_code=404, detail="Product not found")
    
    score = calculate_score(product)
    score_breakdown = get_score_breakdown(product)
    ingredient_analysis = get_ingredient_analysis(product)
    
    selected_ingredients = select_ingredients(product, limit=3)
    research_data = await fetch_research(selected_ingredients)
    
    summary = run_audit(score, research_data)
    
    return {
        "product": {
            "name": product.get("product_name", "Unknown"),
            "brands": product.get("brands", "Unknown"),
            "barcode": product.get("code", ""),
        },
        "scoring": {
            "final_score": score,
            "breakdown": score_breakdown
        },
        "ingredients": ingredient_analysis,
        "research": research_data,
        "summary": str(summary),
        "cache_stats": {
            **get_cache_stats(),
            "audit_cache": get_audit_cache_stats()
        }
    }


@app.get("/health")
async def health_check():
    """Health check endpoint."""
    return {"status": "healthy"}