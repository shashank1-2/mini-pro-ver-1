import re
from typing import List, Dict


SKIP_FROM_RESEARCH = {
    "water", "carbonated water", "sparkling water", "purified water",
    "sugar", "glucose", "sucrose", "fructose", "dextrose",
    "salt", "sea salt", "sodium chloride",
    "carbon dioxide", "co2",
    "citric acid", "phosphoric acid", "malic acid", "lactic acid",
    "sodium citrate", "potassium citrate",
    "sodium carbonates", "magnesium carbonates", "calcium carbonates",
    "acidity regulator", "acidity regulators", "acidulant",
    "acidity corrector", "acidity correctors",
    "riboflavin", "niacin", "pantothenic acid",
    "vitamin b6", "vitamin b12", "vitamin c", "vitamin e",
    "vitamins",  # too generic
    "minerals",  # too generic
    "natural flavor", "natural flavour", "aroma", "aromas",
    "natural caramel", "caramel color",
    "lecithin", "soy lecithin", "pectin",
    "colors", "colours", "color", "colour",
}

# These ALWAYS get researched first — they are bioactive compounds
PRIORITY_INGREDIENTS = {
    "caffeine", "taurine", "guarana", "ginseng",
    "glucuronolactone", "inositol", "carnitine",
    "aspartame", "sucralose", "acesulfame", "saccharin",
    "maltodextrin", "carrageenan", "polysorbate 80",
    "sodium benzoate", "potassium sorbate",
    "bht", "bha", "tbhq",
}


def select_ingredients(product: Dict, limit: int = 3) -> List[str]:
    """
    Select ingredients for research with priority ordering.
    """
    raw_ingredients = _extract_ingredients(product)

    print(f"\n[Selector] Raw ingredients parsed: {raw_ingredients}")

    # Clean and normalize
    cleaned = []
    for ing in raw_ingredients:
        normalized = _normalize_ingredient(ing)
        if normalized:
            cleaned.append(normalized)

    print(f"[Selector] Cleaned ingredients: {cleaned}")

    # Separate priority vs regular
    priority = []
    regular = []

    for ing in cleaned:
        if _should_skip(ing):
            print(f"[Selector] Skipping: '{ing}'")
            continue

        if _is_priority(ing):
            priority.append(ing)
            print(f"[Selector] PRIORITY: '{ing}'")
        else:
            regular.append(ing)
            print(f"[Selector] Regular: '{ing}'")

    # Priority first, then regular
    selected = priority + regular

    # Deduplicate
    seen = set()
    unique = []
    for ing in selected:
        if ing not in seen:
            seen.add(ing)
            unique.append(ing)

    result = unique[:limit]
    print(f"[Selector] Final selection: {result}")
    return result


def _extract_ingredients(product: Dict) -> List[str]:
    """Extract ingredient list from product."""
    # Try English text first
    text = product.get("ingredients_text_en", "")

    if text and len(text) > 10:
        return _parse_text(text)

    # Fallback to generic text
    text = product.get("ingredients_text", "")
    if text and len(text) > 10:
        return _parse_text(text)

    # Fallback to structured list
    return _parse_structured(product.get("ingredients", []))


def _parse_text(text: str) -> List[str]:
    """Parse ingredients from text."""
    # Remove parentheses content (percentages, sub-ingredients)
    text = re.sub(r"\([^)]*\)", "", text)
    text = re.sub(r"\[[^\]]*\]", "", text)

    # Split on commas and semicolons
    parts = re.split(r"[,;]", text)

    return [p.strip() for p in parts if p.strip()]


def _parse_structured(ingredients: List[Dict]) -> List[str]:
    """Parse from OFF structured format."""
    ranked = sorted(ingredients, key=lambda x: x.get("rank", 999))

    result = []
    for ing in ranked:
        name = ing.get("id", "").replace("en:", "").replace("-", " ")
        if not name:
            name = ing.get("text", "")
        if name:
            result.append(name.strip())

    return result


def _normalize_ingredient(ingredient: str) -> str:
    """
    Clean ingredient name.
    Removes parsing artifacts like trailing numbers from percentages.
    """
    ing = ingredient.lower().strip()

    # Remove punctuation
    ing = re.sub(r"^[:\.\-\s]+", "", ing)
    ing = re.sub(r"[:\.\-\s]+$", "", ing)

    # CRITICAL: Remove trailing numbers (from percentages like "taurine 0.4%")
    ing = re.sub(r"\s+\d+(\.\d+)?(%)?$", "", ing)

    # Remove standalone percentage
    ing = re.sub(r"\s*%\s*", "", ing)

    # Skip pure numbers
    if re.match(r"^[\d,\.]+$", ing):
        return ""

    # Skip too short
    if len(ing) < 3:
        return ""

    # Skip generic category terms (not actual ingredients)
    generic_terms = {
        "acidulant", "acidity regulator", "acidity corrector",
        "acidity regulators", "acidity correctors",
        "flavoring", "flavouring", "coloring", "colouring",
        "preservative", "emulsifier", "stabilizer", "stabiliser",
        "antioxidant", "thickener", "sweetener",
        "contains", "may contain", "traces", "and",
    }

    if ing in generic_terms:
        return ""

    return ing


def _is_priority(ingredient: str) -> bool:
    """Check if ingredient should be prioritized for research."""
    for priority in PRIORITY_INGREDIENTS:
        if priority in ingredient or ingredient in priority:
            return True

    # E-numbers are always worth researching
    if re.match(r"^e\d{3,4}[a-z]?$", ingredient):
        return True

    return False


def _should_skip(ingredient: str) -> bool:
    """Check if ingredient should be skipped."""
    if ingredient in SKIP_FROM_RESEARCH:
        return True

    for skip_term in SKIP_FROM_RESEARCH:
        if skip_term in ingredient or ingredient in skip_term:
            return True

    return False


def get_ingredient_analysis(product: Dict) -> Dict:
    """Return detailed analysis."""
    all_ingredients = _extract_ingredients(product)
    cleaned = [_normalize_ingredient(ing) for ing in all_ingredients]
    cleaned = [ing for ing in cleaned if ing]

    selected = []
    skipped = []

    for ing in cleaned:
        if _should_skip(ing):
            skipped.append({"name": ing, "reason": "known safe"})
        elif _is_priority(ing):
            selected.append({"name": ing, "priority": True})
        else:
            selected.append({"name": ing, "priority": False})

    return {
        "total_ingredients": len(all_ingredients),
        "selected_for_research": [s["name"] for s in selected[:3]],
        "skipped": skipped[:10]
    }