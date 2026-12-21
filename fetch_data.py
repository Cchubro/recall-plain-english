#!/usr/bin/env python3
"""Fetch recent FDA drug and food recalls and write a cleaned data.json.

Uses the public openFDA enforcement API (no API key). Plain-English fields
are generated locally with rules — no LLM.
"""

from __future__ import annotations

import json
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

DRUG_URL = "https://api.fda.gov/drug/enforcement.json"
FOOD_URL = "https://api.fda.gov/food/enforcement.json"
LIMIT = 300
OUTPUT = Path(__file__).resolve().parent / "data.json"
USER_AGENT = "RecallPlainEnglish/1.0 (static site; openFDA enforcement)"

KEEP_FIELDS = (
    "product_description",
    "reason_for_recall",
    "classification",
    "status",
    "report_date",
    "recall_initiation_date",
    "state",
    "city",
    "distribution_pattern",
    "code_info",
)

CLASS_MEANING = {
    "Class I": "Could cause serious harm or death.",
    "Class II": "Could cause temporary or reversible harm.",
    "Class III": "Unlikely to cause harm.",
    "Not Yet Classified": "FDA has not assigned a harm class yet.",
}

# Applied before abbreviation expansion. Longest / most specific phrases first.
PHRASE_REWRITES = [
    (r"\bmarketed without an approved nda\s*/\s*anda\b", "sold without required FDA approval"),
    (r"\bmarketed without approved nda\s*/\s*anda\b", "sold without required FDA approval"),
    (r"\bmarketed without an approved anda\b", "sold without required FDA approval"),
    (r"\bmarketed without an approved nda\b", "sold without required FDA approval"),
    (r"\black of assurance of sterility\b", "there is no proof the product is sterile"),
    (r"\black of assurance of steriliry\b", "there is no proof the product is sterile"),
    (r"\bfailed dissolution specifications?\b", "the medicine did not dissolve the way it should"),
    (r"\bfailed impurities/degradation specifications?\b", "unwanted breakdown chemicals were outside the allowed range"),
    (r"\bpresence of particulate matter\b", "small particles were found in the product"),
    (r"\bpresence of foreign (substance|material|object)s?\b", "something that should not be there was found in the product"),
    (r"\bforeign objects?\b", "an object that should not be in the product"),
    (r"\bforeign material\b", "material that should not be in the product"),
    (r"\bforeign substance\b", "a substance that should not be in the product"),
    (r"\bdefective containers?\b", "the packaging is faulty"),
    (r"\bproduct mix[- ]?ups?\b", "the wrong product or strength was packed"),
    (r"\bc\.?gmps?\s+deviations?\b", "the factory did not follow required manufacturing rules"),
    (r"\bcurrent good manufacturing practice deviations?\b", "the factory did not follow required manufacturing rules"),
    (r"\bmarket complaints? received concerning\b", "people reported"),
    (r"\bmarket complaints?\b", "reports from people who used the product"),
    (r"^undeclared\s+", "the label does not list "),
    (r"\bpotential undeclared\b", "may contain, without saying so on the label,"),
    (r"\bundeclared\b", "not named on the label"),
    (r"\bmislabel(?:ing|led|ed)\b", "the label is wrong"),
    (r"\bincorrect label(?:ing)?\b", "the label is wrong"),
    (r"\blabeling:\s*not elsewhere classified\b", "a labeling problem"),
    (r"\bnot elsewhere classified\b", "another labeling problem"),
    (r"\bsuperpotent\b", "stronger than the label says"),
    (r"\bsubpotent\b", "weaker than the label says"),
    (r"\bmicrobial contamination(?: of non[- ]sterile products?)?\b", "germs were found in the product"),
    (r"\btemperature abuse\b", "the product was stored at the wrong temperature"),
    (r"\bchemical contamination\b", "a chemical that should not be there was found"),
    (r"\bcross[- ]contamination\b", "the product may have picked up something from another product"),
    (r"\bprocessing controls\b", "problems with how the product was made"),
    (r"\binsanitary conditions?\b", "the product was made in unclean conditions"),
    (r"\bunder[- ]processed\b", "the product was not fully processed"),
    (r"\bpotential choking hazard\b", "the product may be a choking hazard"),
    (r"\bpesticide residues? above tolerance levels?\b", "pesticide leftover above the allowed amount"),
    (r"\bout of specification\b", "outside the required quality range"),
    (r"\bstability testing\b", "tests of how the product holds up over time"),
    (r"\blong[- ]term stability\b", "long-term storage tests"),
    (r"\bunit[- ]dose\b", "single-dose"),
    (r"\bglass ampuls?\b", "glass vial"),
    (r"\bampuls?\b", "glass vial"),
    (r"\blister cards?\b", "foil-backed pill packs"),
    (r"\bresults was observed\b", "results were found"),
    (r"\b(\d+)\s*month\b", r"\1-month"),
]

ABBREVIATIONS = [
    (r"\bNDA/ANDA\b", "FDA drug approval"),
    (r"\bANDA\b", "generic-drug approval"),
    (r"\bNDA\b", "new-drug approval"),
    (r"\bcGMP\b", "required manufacturing rules"),
    (r"\bCGMP\b", "required manufacturing rules"),
    (r"\bGMP\b", "manufacturing rules"),
    (r"\bOOS\b", "out of specification"),
    (r"\bOOT\b", "out of trend"),
    (r"\bHPLC\b", "a lab chemistry test"),
    (r"\bOTC\b", "over-the-counter"),
    (r"\bRx\b", "prescription"),
    (r"\bNDC\b", "national drug code"),
    (r"\bCFU\b", "germ counts"),
    (r"\bppm\b", "parts per million"),
    (r"\bRTE\b", "ready-to-eat"),
    (r"\bHACCP\b", "food safety plan"),
    (r"\bSOPs?\b", "written procedures"),
    (r"\bSTECs?\b", "Shiga toxin-producing E. coli"),
    (r"\bE\.?\s*coli\b", "E. coli"),
    (r"\bListeria monocytogenes\b", "Listeria (a harmful bacterium)"),
    (r"\bSalmonella(?:\s+spp\.?)?\b", "Salmonella (a harmful bacterium)"),
    (r"\bClostridium botulinum\b", "the bacterium that can cause botulism"),
    (r"\bCronobacter(?:\s+sakazakii)?\b", "Cronobacter (a harmful bacterium)"),
    (r"\bCyclospora\b", "Cyclospora (a parasite)"),
    (r"\bHepatitis A\b", "hepatitis A (a liver infection)"),
    (r"\bnorovirus\b", "norovirus (a stomach virus)"),
]

JARGON_STRIPS = [
    (r"\((?:OOS|OOT|CGMP|cGMP|NDA|ANDA)\)", ""),
    (r"\bRx only\b", ""),
    (r",?\s*USP\b", ""),
    (r"\bas per\b", "according to"),
    (r"\bdue to the fact that\b", "because"),
    (r"\bin order to\b", "to"),
    (r"\butili[sz]e[sd]?\b", "use"),
    (r"\bcommenced\b", "started"),
    (r"\bsubsequently\b", "later"),
    (r"\btherefore\b", "so"),
    (r"\bhowever\b", "but"),
    (r"\bapproximately\b", "about"),
    (r"\badditional\b", "more"),
    (r"\bpursuant to\b", "under"),
    (r"\bwith respect to\b", "about"),
    (r"\bin accordance with\b", "under"),
]


def fetch_json(url: str, retries: int = 4) -> dict:
    query = urllib.parse.urlencode({"limit": LIMIT, "sort": "report_date:desc"})
    full = f"{url}?{query}"
    last_error: Exception | None = None
    for attempt in range(retries):
        req = urllib.request.Request(full, headers={"User-Agent": USER_AGENT, "Accept": "application/json"})
        try:
            with urllib.request.urlopen(req, timeout=60) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            last_error = exc
            if exc.code in {429, 500, 502, 503, 504} and attempt < retries - 1:
                time.sleep(2 ** attempt)
                continue
            raise
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
            last_error = exc
            if attempt < retries - 1:
                time.sleep(2 ** attempt)
                continue
            raise
    raise RuntimeError(f"Failed to fetch {full}: {last_error}")


def clean_text(value: object) -> str:
    if value is None:
        return ""
    text = str(value).replace("\u00a0", " ").replace("\t", " ")
    text = re.sub(r"\s+", " ", text).strip()
    return text


def format_date(value: object) -> str:
    raw = clean_text(value)
    if re.fullmatch(r"\d{8}", raw):
        return f"{raw[0:4]}-{raw[4:6]}-{raw[6:8]}"
    return raw


def capitalize_sentences(text: str) -> str:
    chars = list(text)
    cap_next = True
    for i, ch in enumerate(chars):
        if cap_next and ch.isalpha():
            chars[i] = ch.upper()
            cap_next = False
        elif ch in ".!?":
            cap_next = True
        elif not ch.isspace() and ch not in "\"'(":
            cap_next = False
    return "".join(chars)


def sentence_case(text: str) -> str:
    text = text.strip()
    if not text:
        return ""
    letters = [c for c in text if c.isalpha()]
    if letters and sum(c.isupper() for c in letters) / len(letters) > 0.8:
        text = text.lower()
    text = capitalize_sentences(text)
    if text[-1] not in ".!?":
        text += "."
    return text


def rewrite_reason(reason: str) -> str:
    text = clean_text(reason)
    if not text:
        return "FDA did not list a reason."

    text = re.sub(r":(?=\S)", ": ", text)
    text = re.sub(r"\s*/\s*", "/", text)

    for pattern, replacement in JARGON_STRIPS:
        text = re.sub(pattern, replacement, text, flags=re.IGNORECASE)

    for pattern, replacement in PHRASE_REWRITES:
        text = re.sub(pattern, replacement, text, flags=re.IGNORECASE)

    for pattern, replacement in ABBREVIATIONS:
        text = re.sub(pattern, replacement, text, flags=re.IGNORECASE)

    text = re.sub(r"\s+", " ", text).strip(" ;,")
    text = re.sub(r"\s+([,.;:])", r"\1", text)
    text = re.sub(r":\s*:", ":", text)
    text = re.sub(r"\s{2,}", " ", text)

    # FDA reasons often start with "Category: details". Turn that into sentences.
    if ": " in text:
        head, tail = text.split(": ", 1)
        if head and tail and len(head) <= 90:
            if head[-1] not in ".!?":
                head += "."
            text = f"{head} {tail}"

    return sentence_case(text)


def short_product(description: str) -> str:
    text = clean_text(description)
    if not text:
        return "Unnamed product"
    text = re.sub(r",?\s*USP\b", "", text, flags=re.IGNORECASE)
    text = re.sub(r",?\s*Rx only\b", "", text, flags=re.IGNORECASE)
    text = re.sub(r"\bampuls?\b", "glass vials", text, flags=re.IGNORECASE)
    text = re.sub(r"^[a-z](?:\.\)|\))\s*", "", text, flags=re.IGNORECASE)
    text = re.sub(r"\s+", " ", text).strip(" ,;:-")
    cut_markers = (
        " Manufactured ",
        " Distributed ",
        " Mfg ",
        " MFG ",
        " Packed by",
        " UPC",
        " NDC",
        " GTIN",
        " Ingredients:",
        " INGREDIENTS:",
        " ---",
        " item number",
        " Item #",
        " Label directions",
        " Net Wt",
        "; Bulk packaging",
        " in a poly bag",
    )
    lowered = f" {text}"
    cut_at = len(text)
    for marker in cut_markers:
        idx = lowered.lower().find(marker.lower())
        if idx > 12:
            cut_at = min(cut_at, idx - 1)
    text = text[:cut_at].strip(" ,;:-")
    if len(text) > 88:
        text = text[:85].rsplit(" ", 1)[0] + "…"
    return text or "Unnamed product"


def classification_plain(classification: str) -> str:
    return CLASS_MEANING.get(classification, "FDA listed this class without a standard meaning.")


def what_to_do(category: str, classification: str) -> str:
    if classification in {"Class I", "Class II"}:
        if category == "food":
            return "Check the lot code. If you have this product, stop using it and return it to the store."
        return "Check the lot code. If you have this product, stop using it and return it to the store or pharmacy."
    if classification == "Class III":
        return "Check the lot code. Harm is unlikely, but follow the recall notice if this product is in your home."
    return "Check the lot code and watch for updates from FDA or the company."


def headline_for(product: str, plain_reason: str, firm: str) -> str:
    reason = plain_reason.rstrip(".")
    if len(reason) > 90:
        reason = reason[:87].rsplit(" ", 1)[0] + "…"
    who = firm or "a company"
    return f"{product} recalled by {who}: {reason}."


def clean_record(raw: dict, category: str) -> dict:
    product = clean_text(raw.get("product_description"))
    reason = clean_text(raw.get("reason_for_recall"))
    classification = clean_text(raw.get("classification")) or "Not Yet Classified"
    firm = clean_text(raw.get("recalling_firm"))
    plain_reason = rewrite_reason(reason)
    product_short = short_product(product)

    record = {
        "id": clean_text(raw.get("recall_number")) or clean_text(raw.get("event_id")),
        "category": category,
        "product_description": product,
        "product_short": product_short,
        "reason_for_recall": reason,
        "classification": classification,
        "status": clean_text(raw.get("status")),
        "report_date": format_date(raw.get("report_date")),
        "recall_initiation_date": format_date(raw.get("recall_initiation_date")),
        "state": clean_text(raw.get("state")),
        "city": clean_text(raw.get("city")),
        "firm": firm,
        "distribution_pattern": clean_text(raw.get("distribution_pattern")),
        "code_info": clean_text(raw.get("code_info")),
        "plain_reason": plain_reason,
        "classification_plain": classification_plain(classification),
        "what_to_do": what_to_do(category, classification),
        "headline": headline_for(product_short, plain_reason, firm),
    }
    return record


def load_category(url: str, category: str) -> list[dict]:
    payload = fetch_json(url)
    results = payload.get("results") or []
    if not isinstance(results, list):
        raise RuntimeError(f"Unexpected payload from {url}")
    cleaned = [clean_record(item, category) for item in results]
    return cleaned


def main() -> int:
    print("Fetching drug recalls…", flush=True)
    drugs = load_category(DRUG_URL, "drug")
    print(f"  got {len(drugs)} drug recalls", flush=True)

    print("Fetching food recalls…", flush=True)
    foods = load_category(FOOD_URL, "food")
    print(f"  got {len(foods)} food recalls", flush=True)

    recalls = drugs + foods
    recalls.sort(key=lambda r: r.get("report_date") or "", reverse=True)

    dates = [r["report_date"] for r in recalls if r.get("report_date")]
    data = {
        "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "source": {
            "name": "openFDA enforcement reports",
            "drug": DRUG_URL,
            "food": FOOD_URL,
            "note": "Most recent 300 drug recalls and 300 food recalls, sorted by FDA report date.",
        },
        "counts": {
            "drug": len(drugs),
            "food": len(foods),
            "total": len(recalls),
            "class_i": sum(1 for r in recalls if r["classification"] == "Class I"),
        },
        "most_recent_report_date": max(dates) if dates else "",
        "recalls": recalls,
    }

    OUTPUT.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {OUTPUT} ({data['counts']['total']} recalls)", flush=True)
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:  # noqa: BLE001 — CLI surface
        print(f"fetch_data.py failed: {exc}", file=sys.stderr)
        raise SystemExit(1)
