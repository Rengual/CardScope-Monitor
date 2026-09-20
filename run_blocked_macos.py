import os

import run_monitor_v2


monitor = run_monitor_v2.monitor
BLOCKED_IDS = {"tcgdistro", "pocketgames", "catchyourcards"}

# macOS is used only as an alternate GitHub-hosted network path for the shops
# that consistently block the normal Ubuntu/Azure runners. Keep the same
# parsing, language checks, state handling and ntfy behavior as the main run.
monitor.SHOPS[:] = [shop for shop in monitor.SHOPS if shop["id"] in BLOCKED_IDS]

os.environ.setdefault("SHOP_WORKERS", "3")
os.environ.setdefault("MONITOR_MAX_SECONDS", "180")

print("macOS fallback: prüfe TCGDistro, PocketGames und CatchYourCards")
monitor.main()
