"""
core/vault_pdf_export.py
=========================
Export Vault to PDF. NO UI IMPORTS.

Generates a printable PDF listing every vault entry's service/username/
password/notes, and encrypts the PDF itself with a user-supplied password
(PDF-native encryption via reportlab, RC4/AES depending on reportlab's
encryption backend) so the export isn't a plaintext liability sitting on
disk or in a print queue.

NOTE: This must be called with a list of ALREADY-DECRYPTED entries (i.e.
from VaultManager.get_entry() for each id) — this module does not touch
the vault's own encryption, it only handles PDF generation.
"""
from __future__ import annotations

import os
from typing import List, Tuple, Union

Result = Tuple[bool, Union[str, dict]]

try:
    from reportlab.lib import colors
    from reportlab.lib.pagesizes import letter
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.units import inch
    from reportlab.pdfgen import canvas
    from reportlab.platypus import (
        SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer,
    )
    from reportlab.lib.pdfencrypt import StandardEncryption
    REPORTLAB_AVAILABLE = True
except ImportError:
    REPORTLAB_AVAILABLE = False


def export_entries_to_pdf(entries: List[dict], output_path: str, pdf_password: str = None) -> Result:
    """
    entries: list of dicts with keys service, username, password, notes (decrypted plaintext)
    pdf_password: if provided, the PDF itself is encrypted and requires this password to open.
    """
    if not REPORTLAB_AVAILABLE:
        return False, "reportlab is required for PDF export. Install it with: pip install reportlab"

    try:
        if not entries:
            return False, "No entries to export."

        encrypt = None
        if pdf_password:
            encrypt = StandardEncryption(userPassword=pdf_password, ownerPassword=pdf_password, canPrint=1, canCopy=0)

        doc = SimpleDocTemplate(
            output_path, pagesize=letter,
            topMargin=0.6 * inch, bottomMargin=0.6 * inch,
            leftMargin=0.6 * inch, rightMargin=0.6 * inch,
            encrypt=encrypt,
        )

        styles = getSampleStyleSheet()
        title_style = ParagraphStyle(
            "VaultTitle", parent=styles["Title"], textColor=colors.HexColor("#0B0F19"),
        )
        warning_style = ParagraphStyle(
            "Warning", parent=styles["Normal"], textColor=colors.HexColor("#EF4444"), fontSize=9,
        )

        elements = [
            Paragraph("CipherMaster Pro — Vault Export", title_style),
            Spacer(1, 6),
            Paragraph(
                "⚠️ This document contains PLAINTEXT credentials. Store it securely and delete it when no longer needed.",
                warning_style,
            ),
            Spacer(1, 16),
        ]

        table_data = [["Service", "Username", "Password", "Notes"]]
        for e in entries:
            table_data.append([
                Paragraph(_escape(e.get("service", "")), styles["Normal"]),
                Paragraph(_escape(e.get("username", "")), styles["Normal"]),
                Paragraph(_escape(e.get("password", "")), styles["Normal"]),
                Paragraph(_escape(e.get("notes", "") or "-"), styles["Normal"]),
            ])

        table = Table(table_data, colWidths=[1.4 * inch, 1.6 * inch, 1.6 * inch, 1.9 * inch], repeatRows=1)
        table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1E293B")),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.HexColor("#00FFC2")),
            ("FONTSIZE", (0, 0), (-1, -1), 9),
            ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#94A3B8")),
            ("VALIGN", (0, 0), (-1, -1), "TOP"),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F1F5F9")]),
        ]))
        elements.append(table)

        doc.build(elements)
        return True, {"output_path": output_path, "entry_count": len(entries), "encrypted": bool(pdf_password)}
    except Exception as e:
        return False, f"PDF export failed: {e}"


def _escape(text: str) -> str:
    """Minimal HTML-escape for reportlab's Paragraph (which parses a tiny HTML subset)."""
    if not text:
        return ""
    return (
        text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
    )
