import asyncio
import httpx
from typing import Dict, List, Optional
from app.services.cache_service import ingredient_cache

REQUEST_DELAY = 0.2

OPENALEX_HEADERS = {
    "User-Agent": "FoodTransparencyEngine/1.0 (mailto:foodaudit@example.com)",
    "Accept": "application/json"
}

SKIP_LIST = {
    "water", "carbonated water", "sparkling water",
    "sugar", "glucose", "sucrose", "fructose", "dextrose",
    "salt", "sea salt", "carbon dioxide",
    "citric acid", "phosphoric acid", "malic acid",
    "sodium citrate", "sodium carbonates", "magnesium carbonates",
    "acidity regulator", "acidity regulators",
    "acidity corrector", "acidity correctors", "acidulant",
    "riboflavin", "niacin", "pantothenic acid",
    "vitamin b6", "vitamin b12", "vitamin c", "vitamin e",
    "vitamins", "minerals",
    "natural flavor", "natural flavour", "aroma", "aromas",
    "natural caramel", "caramel color",
    "lecithin", "soy lecithin", "pectin",
    "colors", "colours", "colorants",
}

BIOACTIVE = {
    "caffeine", "taurine", "guarana", "ginseng",
    "glucuronolactone", "inositol", "carnitine",
    "aspartame", "sucralose", "acesulfame",
}


def _should_skip(ingredient: str) -> bool:
    if ingredient in SKIP_LIST:
        return True
    for skip_term in SKIP_LIST:
        if skip_term in ingredient or ingredient in skip_term:
            return True
    if len(ingredient) < 3:
        return True
    return False


async def fetch_research(ingredients: List[str]) -> Dict:
    results = {}

    print(f"\n[Research] Starting research for {len(ingredients)} ingredients: {ingredients}")

    async with httpx.AsyncClient(timeout=25.0) as client:
        for ingredient in ingredients:
            ing_lower = ingredient.lower().strip()

            print(f"\n[Research] Processing: '{ing_lower}'")

            if _should_skip(ing_lower):
                print(f"[Research] SKIPPED: '{ing_lower}'")
                results[ingredient] = {"status": "skipped", "reason": "known safe"}
                continue

            if ing_lower in ingredient_cache:
                print(f"[Research] CACHE HIT: '{ing_lower}'")
                results[ingredient] = ingredient_cache[ing_lower]
                continue

            await asyncio.sleep(REQUEST_DELAY)

            try:
                research_result = await _search_openalex(client, ing_lower)

                if research_result is not None:
                    ingredient_cache[ing_lower] = research_result
                    results[ingredient] = research_result
                    paper_count = research_result.get("count", 0)
                    print(f"[Research] SUCCESS: '{ing_lower}' -> {paper_count} relevant papers")
                else:
                    results[ingredient] = {
                        "status": "not_found",
                        "message": "no relevant papers found"
                    }

            except Exception as e:
                print(f"[Research] ERROR: '{ing_lower}' -> {type(e).__name__}: {e}")
                results[ingredient] = {
                    "status": "error",
                    "message": f"{type(e).__name__}: {str(e)[:80]}"
                }

    print(f"\n[Research] Complete. Results: {list(results.keys())}")
    return results


async def _search_openalex(client: httpx.AsyncClient, ingredient: str) -> Optional[Dict]:
    """
    Search OpenAlex with multiple query strategies.
    
    CRITICAL FIX: 
    1. Sort by relevance_score (not citation count)
    2. Use specific search queries
    3. Validate paper relevance before returning
    4. Try multiple queries if first one fails
    """

    # Strategy: Try increasingly broad queries until we find relevant papers
    queries = _build_search_queries(ingredient)

    for query_index, search_query in enumerate(queries):
        print(f"[OpenAlex] Query attempt {query_index + 1}: '{search_query}'")

        try:
            response = await client.get(
                "https://api.openalex.org/works",
                params={
                    "search": search_query,
                    "per_page": 5,  # fetch more, then filter for relevance
                    "sort": "relevance_score:desc",  # CRITICAL FIX: sort by relevance
                    "filter": "type:article,publication_year:>2005",
                    "select": "id,title,publication_year,cited_by_count,abstract_inverted_index"
                },
                headers=OPENALEX_HEADERS
            )

            print(f"[OpenAlex] Status: {response.status_code}")

            if response.status_code != 200:
                print(f"[OpenAlex] Error: {response.text[:200]}")
                continue

            data = response.json()
            works = data.get("results", [])

            print(f"[OpenAlex] Raw results: {len(works)} papers")

            # Filter for relevant papers only
            relevant_papers = _filter_relevant_papers(works, ingredient)

            print(f"[OpenAlex] Relevant papers: {len(relevant_papers)}")

            if relevant_papers:
                # Process top 2 relevant papers
                compressed = []
                for work in relevant_papers[:2]:
                    paper = _compress_paper(work, ingredient)
                    if paper:
                        compressed.append(paper)

                if compressed:
                    return {
                        "status": "found",
                        "count": len(compressed),
                        "papers": compressed
                    }

        except httpx.TimeoutException:
            print(f"[OpenAlex] Timeout on query {query_index + 1}")
            continue
        except Exception as e:
            print(f"[OpenAlex] Error on query {query_index + 1}: {e}")
            continue

    # All queries exhausted
    return {
        "status": "not_found",
        "reason": f"no relevant papers found for '{ingredient}'"
    }


def _build_search_queries(ingredient: str) -> List[str]:
    """
    Build multiple search queries from most specific to broadest.
    This ensures we find relevant papers, not just popular ones.
    """
    queries = []

    if ingredient in BIOACTIVE:
        # For bioactive compounds: very specific health queries
        queries.append(f'"{ingredient}" safety toxicity')
        queries.append(f'"{ingredient}" health effects consumption')
        queries.append(f'"{ingredient}" adverse effects dose')
    else:
        # For food additives: safety-focused queries
        queries.append(f'"{ingredient}" food safety toxicity')
        queries.append(f'"{ingredient}" health risk assessment')
        queries.append(f'"{ingredient}" adverse effects')

    return queries


def _filter_relevant_papers(works: List[Dict], ingredient: str) -> List[Dict]:
    """
    Filter papers to only include those actually about the ingredient.
    
    CRITICAL: This prevents returning a paper about PRISMA guidelines
    when we searched for caffeine.
    """
    relevant = []
    ingredient_lower = ingredient.lower()

    # Also check common variations
    variations = _get_ingredient_variations(ingredient_lower)

    for work in works:
        title = (work.get("title") or "").lower()
        
        # Check if title mentions the ingredient or its variations
        title_relevant = any(var in title for var in variations)

        # Check if abstract mentions the ingredient
        abstract_index = work.get("abstract_inverted_index") or {}
        abstract_relevant = any(
            var in word.lower()
            for word in abstract_index.keys()
            for var in variations
        )

        if title_relevant:
            # Title match is strongest signal — prioritize these
            work["_relevance"] = "title"
            relevant.append(work)
            print(f"[OpenAlex] RELEVANT (title): '{title[:70]}'")

        elif abstract_relevant:
            # Abstract match is weaker but still valid
            work["_relevance"] = "abstract"
            relevant.append(work)
            print(f"[OpenAlex] RELEVANT (abstract): '{title[:70]}'")

        else:
            print(f"[OpenAlex] SKIPPED (irrelevant): '{title[:70]}'")

    # Sort: title matches first, then abstract matches
    relevant.sort(key=lambda x: 0 if x.get("_relevance") == "title" else 1)

    return relevant


def _get_ingredient_variations(ingredient: str) -> List[str]:
    """
    Generate name variations for matching.
    Example: "caffeine" → ["caffeine", "caffeinated"]
    """
    variations = [ingredient]

    # Common chemical/alternate names
    name_map = {
        "caffeine": ["caffeine", "caffeinated", "1,3,7-trimethylxanthine"],
        "taurine": ["taurine", "2-aminoethanesulfonic"],
        "glucuronolactone": ["glucuronolactone", "glucurono"],
        "aspartame": ["aspartame", "e951"],
        "sucralose": ["sucralose", "e955"],
        "carrageenan": ["carrageenan", "e407"],
        "maltodextrin": ["maltodextrin"],
        "inositol": ["inositol", "myo-inositol"],
        "guarana": ["guarana", "paullinia cupana"],
        "ginseng": ["ginseng", "panax"],
        "carnitine": ["carnitine", "l-carnitine"],
        "acesulfame": ["acesulfame", "ace-k", "e950"],
    }

    if ingredient in name_map:
        variations = name_map[ingredient]
    
    return variations


def _compress_paper(work: Dict, ingredient: str) -> Optional[Dict]:
    """Compress paper into token-efficient format."""
    title = work.get("title", "")
    if not title:
        return None

    year = work.get("publication_year", "")
    citations = work.get("cited_by_count", 0)

    # Reconstruct abstract
    abstract_index = work.get("abstract_inverted_index")
    abstract = ""

    if abstract_index and isinstance(abstract_index, dict):
        abstract = _reconstruct_abstract(abstract_index)

    # Extract key finding
    finding = _extract_key_finding(abstract, ingredient)

    return {
        "title": title[:100],
        "year": year,
        "citations": citations,
        "finding": finding
    }


def _reconstruct_abstract(inverted_index: Dict) -> str:
    """Reconstruct abstract from OpenAlex inverted index."""
    if not inverted_index:
        return ""

    try:
        pairs = []
        for word, positions in inverted_index.items():
            if isinstance(positions, list):
                for pos in positions:
                    if isinstance(pos, int):
                        pairs.append((pos, word))

        if not pairs:
            return ""

        pairs.sort(key=lambda x: x[0])
        abstract = " ".join(word for _, word in pairs)

        # Truncate
        if len(abstract) > 500:
            abstract = abstract[:497] + "..."

        return abstract

    except Exception as e:
        print(f"[OpenAlex] Abstract reconstruction failed: {e}")
        return ""


def _extract_key_finding(abstract: str, ingredient: str) -> str:
    """Extract the most relevant finding from abstract."""
    if not abstract or len(abstract) < 20:
        return "No abstract available"

    sentences = []
    for part in abstract.split(". "):
        part = part.strip()
        if len(part) > 20:
            sentences.append(part)

    if not sentences:
        return abstract[:180]

    ingredient_lower = ingredient.lower()

    # Priority 1: Sentence with ingredient name + health keyword
    health_keywords = [
        "toxic", "health", "effect", "risk", "safe", "harm",
        "carcinogen", "damage", "benefit", "adverse", "dose",
        "consumption", "intake", "exposure", "found", "result",
        "significant", "associated", "increase", "decrease",
        "cardiovascular", "metabolic", "clinical", "death",
        "cancer", "blood pressure", "heart", "anxiety",
        "sleep", "performance", "cognitive", "neuroprotective"
    ]

    for sentence in sentences:
        s_lower = sentence.lower()
        has_ingredient = ingredient_lower in s_lower
        has_health = any(kw in s_lower for kw in health_keywords)

        if has_ingredient and has_health:
            return _clean_finding(sentence)

    # Priority 2: Sentence with just the ingredient
    for sentence in sentences:
        if ingredient_lower in sentence.lower():
            return _clean_finding(sentence)

    # Priority 3: Sentence with multiple health keywords
    for sentence in sentences:
        s_lower = sentence.lower()
        matches = sum(1 for kw in health_keywords if kw in s_lower)
        if matches >= 2:
            return _clean_finding(sentence)

    # Fallback
    return _clean_finding(sentences[0])


def _clean_finding(sentence: str) -> str:
    sentence = " ".join(sentence.split())
    if len(sentence) > 200:
        sentence = sentence[:197] + "..."
    return sentence.strip()