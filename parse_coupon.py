#!/usr/bin/env python3
"""Parse a Korean coupon/gifticon SMS and append it to data.json."""
from __future__ import annotations

import json
import os
import re
import sys
import time
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

KST = ZoneInfo("Asia/Seoul")
DATA_PATH = Path(__file__).resolve().parent / "data.json"


def extract_expiry(text: str, today: datetime) -> str:
    # Look for explicit YYYY.MM.DD / YYYY-MM-DD / YYYY/MM/DD / YYYY년 MM월 DD일
    m = re.search(r"(20\d{2})\s*[.\-/년]\s*(\d{1,2})\s*[.\-/월]\s*(\d{1,2})\s*일?", text)
    if m:
        y, mo, d = int(m.group(1)), int(m.group(2)), int(m.group(3))
        if 1 <= mo <= 12 and 1 <= d <= 31:
            return f"{y:04d}-{mo:02d}-{d:02d}"

    # Look for YY.MM.DD near expiry keywords
    m2 = re.search(r"(?:유효기간|만료|기한|까지)[^\d]{0,12}(\d{2})\s*[.\-/]\s*(\d{1,2})\s*[.\-/]\s*(\d{1,2})", text)
    if m2:
        y = 2000 + int(m2.group(1))
        mo, d = int(m2.group(2)), int(m2.group(3))
        if 1 <= mo <= 12 and 1 <= d <= 31:
            return f"{y:04d}-{mo:02d}-{d:02d}"

    # Look for MM/DD or MM월 DD일 near expiry keywords
    m3 = re.search(r"(?:유효기간|만료|기한|까지)[^\d]{0,12}(\d{1,2})\s*[.\-/월]\s*(\d{1,2})\s*일?", text)
    if m3:
        mo, d = int(m3.group(1)), int(m3.group(2))
        if 1 <= mo <= 12 and 1 <= d <= 31:
            y = today.year
            if (mo, d) < (today.month, today.day):
                y += 1
            return f"{y:04d}-{mo:02d}-{d:02d}"

    return ""


def extract_code(text: str) -> str:
    # Explicit label
    m = re.search(r"(?:쿠폰번호|바코드|핀번호|PIN|교환권번호|번호)\s*[:：]?\s*([A-Za-z0-9\-]{6,28})", text, re.I)
    if m:
        return m.group(1).strip()
    # Long digit/dash sequence (e.g. 1234-5678-9012 or 12+ digits)
    m2 = re.search(r"\b(\d{4}(?:[-\s]?\d{4}){2,4})\b", text)
    if m2:
        return re.sub(r"\s+", "", m2.group(1))
    return ""


def extract_title(text: str) -> str:
    lines = [re.sub(r"\s+", " ", ln).strip() for ln in text.splitlines() if ln.strip()]
    # Skip boilerplate lines
    skip = re.compile(r"^(?:\[?Web발신\]?|안녕하세요|고객님|발신전용|무료수신거부)", re.I)
    filtered = [ln for ln in lines if not skip.match(ln)]
    cand = filtered[0] if filtered else (lines[0] if lines else "문자 쿠폰")
    # Clean [Web발신] prefix if inline
    cand = re.sub(r"^\[Web발신\]\s*", "", cand).strip()
    if len(cand) > 48:
        cand = cand[:47].rstrip() + "…"
    return cand or "문자 쿠폰"


def main() -> None:
    raw_text = os.environ.get("COUPON_TEXT", "").strip()
    if not raw_text and len(sys.argv) > 1:
        raw_text = sys.argv[1].strip()
    if not raw_text:
        print("Empty coupon text; skipping.")
        return

    now = datetime.now(KST)
    title = extract_title(raw_text)
    expires = extract_expiry(raw_text, now)
    code = extract_code(raw_text)
    compact_note = re.sub(r"\s+", " ", raw_text).strip()
    if len(compact_note) > 80:
        compact_note = compact_note[:79].rstrip() + "…"

    data = json.loads(DATA_PATH.read_text(encoding="utf-8"))
    coupons = data.get("coupons")
    if not isinstance(coupons, list):
        coupons = []

    # Deduplicate by same code or identical note
    for c in coupons:
        if code and c.get("code") == code:
            print(f"Duplicate coupon code {code}; skipping.")
            return
        if c.get("note") == compact_note and c.get("title") == title:
            print("Duplicate coupon text; skipping.")
            return

    coupons.append({
        "id": f"sms_{int(time.time())}",
        "title": title,
        "expires": expires,
        "code": code,
        "note": compact_note,
        "used": False,
    })
    data["coupons"] = coupons
    data["updated_at"] = now.isoformat(timespec="seconds")
    data["updated_label"] = now.strftime("%-m/%-d %H:%M")

    DATA_PATH.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Added coupon: {title} (expires={expires}, code={code})")


if __name__ == "__main__":
    main()
