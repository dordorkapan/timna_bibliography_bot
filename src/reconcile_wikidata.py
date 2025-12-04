from SPARQLWrapper import SPARQLWrapper, JSON
from functools import lru_cache

ENDPOINT = "https://query.wikidata.org/sparql"

@lru_cache(maxsize=2048)
def find_item_by_label(label: str, lang: str = "en"):
    if not label or not label.strip():
        return None

    clean = label.replace('"', '\\"').strip()

    q = f"""
    SELECT ?item WHERE {{
      VALUES ?label {{ "{clean}"@{lang} }}
      ?item rdfs:label|skos:altLabel ?l .
      FILTER(LCASE(STR(?l)) = LCASE("{clean}"))
    }}
    LIMIT 5
    """

    sparql = SPARQLWrapper(ENDPOINT, agent="TimnaBot/preview")
    sparql.setQuery(q)
    sparql.setReturnFormat(JSON)

    try:
        res = sparql.query().convert()
        bindings = res.get("results", {}).get("bindings", [])
        if not bindings:
            return None
        uri = bindings[0]["item"]["value"]
        return uri.rsplit("/", 1)[-1]
    except Exception:
        return None
