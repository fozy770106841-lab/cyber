"""
core/csv_io.py
================
CSV Import/Export for the Vault. NO UI IMPORTS.

⚠️ SECURITY NOTE: CSV is an inherently PLAINTEXT format — there is no way
to export to CSV without the passwords being readable by anyone who opens
the file. This module does not add its own encryption (that would defeat
the purpose of CSV interoperability with other password managers/browsers).
The UI layer is responsible for warning the user clearly before export and
encouraging them to delete the file after importing it elsewhere.

EXPORT FORMAT (matches the common Chrome/Bitwarden/most managers convention):
    service,username,password,notes

IMPORT:
    Accepts the same 4-column format. Also tolerates Chrome's native export
    header (name,url,username,password) by detecting and mapping it.
"""
from __future__ import annotations

import csv
import os
from typing import List, Tuple, Union

Result = Tuple[bool, Union[str, dict, list]]

OUR_HEADER = ["service", "username", "password", "notes"]
CHROME_HEADER = ["name", "url", "username", "password"]


def export_entries_to_csv(entries: List[dict], output_path: str) -> Result:
    """
    entries: list of dicts with keys service, username, password, notes
    (already-decrypted plaintext — same shape VaultManager.get_entry returns).
    """
    try:
        if not entries:
            return False, "No entries to export."

        with open(output_path, "w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(OUR_HEADER)
            for e in entries:
                writer.writerow([
                    e.get("service", ""), e.get("username", ""),
                    e.get("password", ""), e.get("notes", ""),
                ])

        return True, {"output_path": output_path, "count": len(entries)}
    except Exception as e:
        return False, f"CSV export failed: {e}"


def import_entries_from_csv(input_path: str) -> Result:
    """
    Returns a list of {"service", "username", "password", "notes"} dicts
    ready to be passed one-by-one into VaultManager.add_entry(). Does NOT
    touch the vault itself — that's the caller's job, so the UI can preview
    and let the user confirm before anything is written/encrypted.
    """
    try:
        if not os.path.isfile(input_path):
            return False, f"File not found: {input_path}"

        with open(input_path, "r", newline="", encoding="utf-8-sig") as f:
            reader = csv.reader(f)
            rows = list(reader)

        if not rows:
            return False, "CSV file is empty."

        header = [h.strip().lower() for h in rows[0]]
        data_rows = rows[1:]

        if header == OUR_HEADER:
            mapping = {"service": 0, "username": 1, "password": 2, "notes": 3}
        elif header == CHROME_HEADER:
            mapping = {"service": 0, "username": 2, "password": 3, "notes": 1}  # url -> notes
        else:
            # Best-effort: try to find columns by common header names anywhere in the file
            mapping = {}
            for key, aliases in [
                ("service", ["service", "name", "site", "title"]),
                ("username", ["username", "user", "login", "email"]),
                ("password", ["password", "pass", "pwd"]),
                ("notes", ["notes", "note", "url", "comment"]),
            ]:
                for alias in aliases:
                    if alias in header:
                        mapping[key] = header.index(alias)
                        break
            if "service" not in mapping or "password" not in mapping:
                return False, (
                    "Could not detect CSV columns. Expected headers like "
                    "'service,username,password,notes' or a Chrome export."
                )

        results = []
        skipped = 0
        for row in data_rows:
            if not row or all(not c.strip() for c in row):
                continue
            try:
                service = row[mapping["service"]].strip() if "service" in mapping else ""
                username = row[mapping["username"]].strip() if "username" in mapping and mapping["username"] < len(row) else ""
                password = row[mapping["password"]].strip() if "password" in mapping else ""
                notes = row[mapping["notes"]].strip() if "notes" in mapping and mapping["notes"] < len(row) else ""
            except IndexError:
                skipped += 1
                continue

            if not service:
                skipped += 1
                continue

            results.append({"service": service, "username": username, "password": password, "notes": notes})

        return True, {"entries": results, "count": len(results), "skipped": skipped}
    except Exception as e:
        return False, f"CSV import failed: {e}"
