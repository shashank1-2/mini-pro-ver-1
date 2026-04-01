from typing import Dict, Optional, List


def calculate_score(product: Dict) -> int:
    """
    Calculate health score 0-100.
    
    CRITICAL FIX: Apply penalties in correct order to avoid going negative.
    """
    if not product:
        return 0
    
    score = 100
    
    # Extract nutritional data
    nutriments = product.get("nutriments", {})
    
    sugar = _get_nutrient(nutriments, ["sugars_100g", "sugar_100g"])
    fiber = _get_nutrient(nutriments, ["fiber_100g", "fibre_100g"])
    carbs = _get_nutrient(nutriments, ["carbohydrates_100g", "carbs_100g"]) or 1
    fat = _get_nutrient(nutriments, ["fat_100g"])
    saturated_fat = _get_nutrient(nutriments, ["saturated-fat_100g", "saturated_fat_100g"])
    salt = _get_nutrient(nutriments, ["salt_100g"])
    sodium = _get_nutrient(nutriments, ["sodium_100g"])
    proteins = _get_nutrient(nutriments, ["proteins_100g", "protein_100g"])
    
    # Convert sodium to salt if needed
    if salt == 0 and sodium > 0:
        salt = sodium * 2.5
    
    # Get metadata
    nova_group = product.get("nova_group") or 0
    nova_tags = product.get("nova_groups_tags", []) or []
    nutriscore = (product.get("nutriscore_grade") or "").lower()
    additives_n = product.get("additives_n") or product.get("additives_count") or 0
    additives_tags = product.get("additives_tags", []) or []
    
    # ========== STEP 1: APPLY ALL PENALTIES FIRST ==========
    # This prevents the issue where we cap, then go negative
    
    # Sugar penalties
    if sugar > 22.5:
        score -= 25
    elif sugar > 15:
        score -= 20
    elif sugar > 10:
        score -= 15
    elif sugar > 5:
        score -= 8
    elif sugar > 2.5:
        score -= 3
    
    # Fiber analysis
    if fiber > 0:
        carb_fiber_ratio = carbs / fiber
        if carb_fiber_ratio > 15:
            score -= 15
        elif carb_fiber_ratio > 10:
            score -= 10
        elif carb_fiber_ratio > 5:
            score -= 5
    else:
        # Zero fiber penalty
        if carbs > 10:
            score -= 15
        elif carbs > 5:
            score -= 10
    
    # Fat penalties
    if saturated_fat > 10:
        score -= 15
    elif saturated_fat > 5:
        score -= 10
    elif saturated_fat > 2:
        score -= 5
    
    if fat > 25:
        score -= 12
    elif fat > 17.5:
        score -= 8
    elif fat > 10:
        score -= 4
    
    # Salt penalties
    if salt > 2.5:
        score -= 15
    elif salt > 1.5:
        score -= 10
    elif salt > 0.75:
        score -= 5
    elif salt > 0.3:
        score -= 2
    
    # Additive penalties
    if additives_n >= 8:
        score -= 15
    elif additives_n >= 5:
        score -= 10
    elif additives_n >= 3:
        score -= 5
    
    # Concerning additives
    concerning_additives = _count_concerning_additives(additives_tags)
    score -= (concerning_additives * 3)
    
    # Nutriscore penalties
    nutriscore_penalties = {
        "e": 15,
        "d": 10,
        "c": 5,
        "b": 0,
        "a": -5
    }
    score -= nutriscore_penalties.get(nutriscore, 0)
    
    # NOVA penalties (but not cap yet)
    is_nova_4 = (
        nova_group == 4 or
        any("ultra" in str(t).lower() for t in nova_tags) or
        any("en:4" in str(t) for t in nova_tags)
    )
    
    if is_nova_4:
        score -= 30  # penalty instead of hard cap
    elif nova_group == 3:
        score -= 10
    elif nova_group == 2:
        score -= 3
    
    # Positive factors
    if proteins > 20:
        score += 5
    elif proteins > 10:
        score += 3
    
    if fiber > 6:
        score += 5
    elif fiber > 3:
        score += 2
    
    # ========== STEP 2: CLAMP FIRST ==========
    score = max(0, min(100, score))
    
    # ========== STEP 3: THEN APPLY NOVA 4 CAP ==========
    # This ensures ultra-processed products can't score high
    # but doesn't cause negative scores
    if is_nova_4:
        score = min(score, 35)  # cap at 35 for NOVA 4
    
    return score


def _get_nutrient(nutriments: Dict, keys: List[str]) -> float:
    """Get nutrient value trying multiple possible keys."""
    for key in keys:
        value = nutriments.get(key)
        if value is not None:
            try:
                return float(value)
            except (ValueError, TypeError):
                continue
    return 0.0


def _count_concerning_additives(additives_tags: List[str]) -> int:
    """Count additives with known health concerns."""
    concerning = {
        # Artificial colors
        "en:e102", "en:e104", "en:e110", "en:e122", "en:e124", "en:e129",
        # Preservatives
        "en:e211", "en:e250", "en:e251",
        # Sweeteners
        "en:e951", "en:e950",
        # Emulsifiers
        "en:e433", "en:e466",
        # Caramel colors
        "en:e150c", "en:e150d",
        # Flavor enhancers
        "en:e621",
        # Phosphates
        "en:e338", "en:e339", "en:e340", "en:e341",
        # BHA/BHT
        "en:e320", "en:e321",
    }
    
    count = 0
    for additive in additives_tags:
        if additive.lower() in concerning:
            count += 1
    
    return min(count, 5)


def get_score_breakdown(product: Dict) -> Dict:
    """Return detailed breakdown."""
    breakdown = {
        "base_score": 100,
        "penalties": [],
        "bonuses": [],
        "final_score": calculate_score(product)
    }
    
    nutriments = product.get("nutriments", {})
    sugar = _get_nutrient(nutriments, ["sugars_100g", "sugar_100g"])
    nova_group = product.get("nova_group") or 0
    additives_n = product.get("additives_n") or 0
    
    if nova_group == 4:
        breakdown["penalties"].append({
            "reason": "Ultra-processed (NOVA 4)",
            "penalty": "score capped at 35 max"
        })
    
    if sugar > 10:
        breakdown["penalties"].append({
            "reason": f"High sugar ({sugar}g/100g)",
            "penalty": -15
        })
    
    if additives_n >= 5:
        breakdown["penalties"].append({
            "reason": f"Many additives ({additives_n})",
            "penalty": -10
        })
    
    return breakdown