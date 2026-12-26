
from pathlib import Path
import shutil

path = Path("mcp_server/server.py")
source = path.read_text(encoding="utf-8")

replacements = [
    (
        "SELECT diet, allergens, budget\n"
        "                    FROM users\n"
        "                    WHERE id = ?",
        "SELECT diet, allergens, budget, address\n"
        "                    FROM users\n"
        "                    WHERE id = ?",
        1
    ),
    (
        "                        confirmation_status\n"
        "                    )\n"
        "                    VALUES (?, ?, ?, ?, ?)",
        "                        confirmation_status,\n"
        "                        delivery_address\n"
        "                    )\n"
        "                    VALUES (?, ?, ?, ?, ?, ?)",
        1
    ),
    (
        '                    "confirmed"\n'
        "                ))",
        '                    "confirmed",\n'
        '                    user["address"] or ""\n'
        "                ))",
        1
    ),
    (
        "                       confirmation_status, created_at\n"
        "                FROM orders",
        "                       confirmation_status, delivery_address, created_at\n"
        "                FROM orders",
        1
    ),
    (
        '                "created_at": order["created_at"],\n'
        '                "items": items',
        '                "created_at": order["created_at"],\n'
        '                "delivery_address": order["delivery_address"] or "",\n'
        '                "items": items',
        1
    )
]

updated = source

for index, (old, new, expected) in enumerate(replacements, start=1):
    count = updated.count(old)

    if count != expected:
        raise SystemExit(
            f"STOP: Change {index}: expected {expected} match, found {count}. "
            "Original file unchanged."
        )

    updated = updated.replace(old, new, expected)

backup = path.with_name("server_before_delivery_address.py")
shutil.copy2(path, backup)
path.write_text(updated, encoding="utf-8")

print("SUCCESS: server.py updated.")
print(f"Backup: {backup}")
