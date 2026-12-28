
import json
import os
import sys
from pathlib import Path

from dotenv import load_dotenv
from neo4j import GraphDatabase


PROJECT_ROOT = Path(__file__).resolve().parents[1]
BACKEND_DIR = PROJECT_ROOT / "backend"
DATA_FILE = PROJECT_ROOT / "data" / "cleaned_products.jsonl"

load_dotenv(BACKEND_DIR / ".env")

NEO4J_URI = os.getenv("NEO4J_URI", "").strip()
NEO4J_USERNAME = os.getenv("NEO4J_USERNAME", "").strip()
NEO4J_PASSWORD = os.getenv("NEO4J_PASSWORD", "")
NEO4J_DATABASE = os.getenv("NEO4J_DATABASE", "").strip()

BATCH_SIZE = 500


def clean_string_list(value):
    if value is None:
        return []

    if isinstance(value, list):
        values = value
    else:
        values = [value]

    return [
        str(item).strip()
        for item in values
        if item is not None and str(item).strip()
    ]


def normalize_product(raw):
    product_id = raw.get("product_id") or raw.get("parent_asin") or raw.get("asin")
    title = raw.get("title")

    if not product_id or not title:
        return None

    def clean_text(value):
        if value is None:
            return None
        return str(value).strip() or None

    def clean_number(value, converter):
        try:
            return converter(value) if value not in (None, "") else None
        except (TypeError, ValueError):
            return None

    categories = clean_string_list(raw.get("categories"))
    main_category = clean_text(raw.get("main_category"))

    if main_category and main_category not in categories:
        categories.insert(0, main_category)

    description = clean_string_list(raw.get("description"))
    features = clean_string_list(raw.get("features"))

    details = raw.get("details")
    if not isinstance(details, dict):
        details = {}

    image_url = clean_text(raw.get("image_url"))

    return {
        "product_id": str(product_id).strip(),
        "title": str(title).strip(),
        "main_category": main_category,
        "categories": categories,
        "price": clean_number(raw.get("price"), float),
        "currency": clean_text(raw.get("currency")),
        "average_rating": clean_number(raw.get("average_rating"), float),
        "rating_number": clean_number(raw.get("rating_number"), int),
        "store": clean_text(raw.get("store")),
        "features": features,
        "description": description,
        "description_text": " ".join(description),
        "details_json": json.dumps(details, ensure_ascii=False),
        "image_url": image_url,
    }


def read_batches(path, batch_size):
    batch = []

    with path.open("r", encoding="utf-8") as file:
        for line_number, line in enumerate(file, start=1):
            if not line.strip():
                continue

            try:
                raw = json.loads(line)
            except json.JSONDecodeError as exc:
                raise ValueError(
                    f"Invalid JSON at line {line_number}: {exc}"
                ) from exc

            product = normalize_product(raw)

            if product:
                batch.append(product)

            if len(batch) >= batch_size:
                yield batch
                batch = []

    if batch:
        yield batch


def import_batch(session, batch):
    query = """
    UNWIND $products AS item

    MERGE (p:Product {product_id: item.product_id})

    SET p.title = item.title,
        p.main_category = item.main_category,
        p.categories = item.categories,
        p.price = item.price,
        p.currency = item.currency,
        p.average_rating = item.average_rating,
        p.rating_number = item.rating_number,
        p.store = item.store,
        p.features = item.features,
        p.description = item.description,
        p.description_text = item.description_text,
        p.details_json = item.details_json,
        p.image_url = item.image_url

    WITH p, item

    UNWIND CASE
        WHEN size(item.categories) > 0 THEN item.categories
        ELSE []
    END AS category_name

    MERGE (c:Category {name: category_name})
    MERGE (p)-[:BELONGS_TO]->(c)

    RETURN count(DISTINCT p) AS processed
    """

    result = session.run(query, products=batch)
    return result.single()["processed"]


def main():
    if not all([
        NEO4J_URI,
        NEO4J_USERNAME,
        NEO4J_PASSWORD,
        NEO4J_DATABASE,
    ]):
        sys.exit(
            "Missing Neo4j settings. Check backend/.env "
            "without sharing its contents."
        )

    if not DATA_FILE.exists():
        sys.exit(f"Dataset not found: {DATA_FILE}")

    driver = GraphDatabase.driver(
        NEO4J_URI,
        auth=(NEO4J_USERNAME, NEO4J_PASSWORD),
        connection_timeout=15,
        max_connection_pool_size=10,
    )

    total = 0
    batch_number = 0

    try:
        driver.verify_connectivity()

        with driver.session(database=NEO4J_DATABASE) as session:
            for batch in read_batches(DATA_FILE, BATCH_SIZE):
                batch_number += 1
                processed = import_batch(session, batch)
                total += processed

                print(
                    f"Batch {batch_number}: {processed} products "
                    f"processed (total: {total})"
                )

        print(f"\nImport complete. Products processed: {total}")

    finally:
        driver.close()


if __name__ == "__main__":
    main()
