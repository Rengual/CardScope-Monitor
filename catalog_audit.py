import json
from collections import Counter
from pathlib import Path

import product_catalog

# This audit intentionally runs against the current committed monitor snapshot.


def main():
    status = json.loads(Path("status.json").read_text(encoding="utf-8"))
    before = status.get("products", {})
    enriched, rejected = product_catalog.enrich_status(status)
    catalog = enriched.get("catalog", {})

    duplicate_groups = [item for item in catalog.values() if item.get("listing_count", 0) > 1]
    type_counts = Counter(item.get("product_type", "OTHER") for item in catalog.values())
    present = set(type_counts)
    official = set(product_catalog.OFFICIAL_PRODUCT_MAP)

    print(f"CATALOG_AUDIT listings_before={len(before)}")
    print(f"CATALOG_AUDIT listings_after={len(enriched.get('products', {}))}")
    print(f"CATALOG_AUDIT official_families_present={len(catalog)}/{len(official)}")
    print(f"CATALOG_AUDIT duplicate_groups={len(duplicate_groups)}")
    print(f"CATALOG_AUDIT rejected={len(rejected)}")
    print("CATALOG_AUDIT types=" + json.dumps(dict(sorted(type_counts.items())), ensure_ascii=False))

    missing = sorted(official - present)
    if missing:
        print("CATALOG_AUDIT official_families_not_seen=" + json.dumps(missing, ensure_ascii=False))

    if rejected:
        reasons = Counter(item.get("reason", "") for item in rejected)
        print("CATALOG_AUDIT rejection_reasons=" + json.dumps(dict(sorted(reasons.items())), ensure_ascii=False))
        print("CATALOG_AUDIT rejected_products:")
        for item in rejected:
            print(
                f"  - {item.get('shop_id')}: {item.get('title')} | "
                f"{item.get('reason')} | {item.get('url')}"
            )

    print("CATALOG_AUDIT official_groups:")
    for item in sorted(catalog.values(), key=lambda x: (-x.get("listing_count", 0), x.get("canonical_id", ""))):
        print(
            f"  - {item.get('listing_count', 0)} listings / {item.get('shop_count', 0)} shops | "
            f"{item.get('official_product_name')} | variants={item.get('variants', [])} | "
            f"{item.get('canonical_id')}"
        )


if __name__ == "__main__":
    main()
