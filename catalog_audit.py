"""Cross-franchise audit of the committed CardScope monitor snapshot."""
import json
from collections import Counter
from pathlib import Path

import tcg_catalog

FRANCHISES = ("POKEMON", "LORCANA", "ONE_PIECE")


def audit_snapshot(status):
    enriched, rejected = tcg_catalog.enrich_status(status)
    products = enriched.get("products", {})
    catalog = enriched.get("catalog", {})
    franchise_counts = Counter(p.get("franchise", "UNKNOWN") for p in products.values())
    group_counts = Counter(g.get("franchise", "UNKNOWN") for g in catalog.values())
    merged_groups = [g for g in catalog.values() if int(g.get("listing_count", 0)) > 1]
    inconsistencies = []
    for canonical_id, group in catalog.items():
        listings = group.get("listings", [])
        if int(group.get("listing_count", -1)) != len(listings):
            inconsistencies.append(f"{canonical_id}: listing_count mismatch")
        if not group.get("official_product") or not group.get("sealed"):
            inconsistencies.append(f"{canonical_id}: non-official or unsealed catalog entry")
    return {
        "status": enriched, "rejected": rejected,
        "listings_before": len(status.get("products", {})) if isinstance(status.get("products"), dict) else 0,
        "listings_after": len(products), "catalog_groups": len(catalog),
        "merged_groups": len(merged_groups), "franchise_counts": franchise_counts,
        "group_counts": group_counts, "inconsistencies": inconsistencies,
    }


def main():
    status = json.loads(Path("status.json").read_text(encoding="utf-8"))
    report = audit_snapshot(status)
    print(f"CATALOG_AUDIT listings_before={report['listings_before']}")
    print(f"CATALOG_AUDIT listings_after={report['listings_after']}")
    print(f"CATALOG_AUDIT catalog_groups={report['catalog_groups']}")
    print(f"CATALOG_AUDIT merged_groups={report['merged_groups']}")
    print(f"CATALOG_AUDIT rejected={len(report['rejected'])}")
    print("CATALOG_AUDIT franchise_listings=" + json.dumps(dict(sorted(report["franchise_counts"].items()),), ensure_ascii=False))
    print("CATALOG_AUDIT franchise_groups=" + json.dumps(dict(sorted(report["group_counts"].items())), ensure_ascii=False))
    for franchise in FRANCHISES:
        print(f"CATALOG_AUDIT {franchise.lower()}_present={report['franchise_counts'].get(franchise, 0) > 0}")
    if report["rejected"]:
        for item in report["rejected"][:20]:
            print("CATALOG_AUDIT rejected_item=" + str(item.get("shop_id")) + " | " + str(item.get("title")) + " | " + str(item.get("reason")) + " | " + str(item.get("url")))
        reasons = Counter(item.get("reason", "") for item in report["rejected"])
        print("CATALOG_AUDIT rejection_reasons=" + json.dumps(dict(sorted(reasons.items())), ensure_ascii=False))
    if report["inconsistencies"]:
        for issue in report["inconsistencies"]:
            print("::error::CATALOG_AUDIT " + issue)
        raise SystemExit(1)
    print("CATALOG_AUDIT consistency=OK")
    for item in sorted(report["status"].get("catalog", {}).values(), key=lambda x: (x.get("franchise", ""), x.get("canonical_title", ""))):
        print(f"  - {item.get('franchise')} | {item.get('listing_count', 0)} offers / {item.get('shop_count', 0)} shops | {item.get('canonical_title')} | {item.get('canonical_id')}")


if __name__ == "__main__":
    main()
