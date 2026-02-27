def calculate_score(product: dict) -> int:
    score = 100

    nutriments = product.get("nutriments", {})
    sugars = nutriments.get("sugars_100g", 0)
    fat = nutriments.get("fat_100g", 0)
    salt = nutriments.get("salt_100g", 0)

    if sugars > 20:
        score -= 20
    if fat > 20:
        score -= 15
    if salt > 1:
        score -= 10

    nova = product.get("nova_groups_tags", [])
    if any("ultra" in tag.lower() for tag in nova):
        score -= 20

    return max(score, 0)