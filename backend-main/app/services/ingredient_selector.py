def select_ingredients(product: dict, limit=8):
    ingredients = product.get("ingredients", [])
    ranked = sorted(ingredients, key=lambda x: x.get("rank", 999))
    return [i.get("text") for i in ranked[:limit] if i.get("text")]