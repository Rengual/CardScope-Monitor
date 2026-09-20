import json
from collections import Counter
from pathlib import Path

import product_catalog


def main():
    status = json.loads(Path("status.json").read_text(encoding="utf-8"))
    before = status.get("products", {})
    enriched, rejected = product_catalog.enrich_status(status)
    catalog = enriched.get("catalog", {})

    duplicate_groups = [item for item in catalog.values() if item.get("listing_count", 0) > 1]
    type_counts = Counter(item.get("product_type", "OTHER") for item in catalog.values())
    other_groups = [item for item in catalog.values() if item.get("product_type") == "OTHER"]

    print(f"CATALOG_AUDIT listings_before={len(before)}")
    print(f"CATALOG_AUDIT listings_after={len(enriched.get('products', {}))}")
    print(f"CATALOG_AUDIT canonical_products={len(catalog)}")
    print(f"CATALOG_AUDIT duplicate_groups={len(duplicate_groups)}")
    print(f"CATALOG_AUDIT rejected={len(rejected)}")
    print("CATALOG_AUDIT types=" + json.dumps(dict(sorted(type_counts.items())), ensure_ascii=False))

    if rejected:
        print("CATALOG_AUDIT rejected_products:")
        for item in rejected:
            print(f"  - {item.get('shop_id')}: {item.get('title')} | {item.get('url')}")

    print("CATALOG_AUDIT largest_groups:")
    for item in sorted(catalog.values(), key=lambda x: (-x.get("listing_count", 0), x.get("canonical_id", "")))[:20]:
        print(
            f"  - {item.get('listing_count', 0)} listings / {item.get('shop_count', 0)} shops | "
            f"{item.get('canonical_title')} | {item.get('canonical_id')}"
        )

    if other_groups:
        print(f"CATALOG_AUDIT other_type_groups={len(other_groups)}")
        for item in sorted(other_groups, key=lambda x: (-x.get("listing_count", 0), x.get("canonical_id", "")))[:30]:
            print(f"  - OTHER | {item.get('canonical_title')} | {item.get('canonical_id')}")


if __name__ == "__main__":
    main()
