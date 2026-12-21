# Recall Plain-English

**Verdict: Grok Build built this in one round, ~4 minutes, zero human code edits.** 595 real FDA recalls (296 drug + 299 food), searchable, plain-English layer, static site. Where it is weaker than the original: the plain-English rewrite is rule-based, so some FDA phrasing survives; the original scored its records with an LLM.

Inspired by @geetika5086's The Untold Clinical Trials (built with Claude Code): https://x.com/geetika5086/status/2134523770740302145 — same task class, different public dataset (FDA recalls via openFDA), own implementation, not a copy. Built blind: the original site/code was never fed to Grok Build.

## What it does

- Loads `data.json` in the browser
- Searches by product, company, reason, and state as you type
- Filters by category (drug/food), classification, and status
- Sorts by FDA report date (newest first by default)
- Shows a stats header: recalls currently shown, Class I count, most recent report date
- Each card includes a plain-English headline, class meaning, rewritten reason, original FDA reason in a collapsed section, lot codes, distribution, and a “what to do” line

This site is not medical advice. Confirm recalls on [fda.gov](https://www.fda.gov/safety/recalls-market-withdrawals-safety-alerts).

## Data source

Records come from the public [openFDA enforcement API](https://open.fda.gov/apis/drug/enforcement/) (no key required):

- Drugs: `https://api.fda.gov/drug/enforcement.json`
- Food: `https://api.fda.gov/food/enforcement.json`

`fetch_data.py` downloads the most recent 300 drug recalls and 300 food recalls, keeps a small set of fields, converts dates, and writes `data.json`.

Fields kept from FDA: `product_description`, `reason_for_recall`, `classification`, `status`, `report_date`, `recall_initiation_date`, `state`, `city`, `firm` (from `recalling_firm`), `distribution_pattern`, `code_info` (lot codes).

The script also adds rule-based plain-English fields:

- rewritten `reason_for_recall` (jargon cleanup, abbreviation expansion, sentence case)
- classification meaning (Class I = could cause serious harm or death; Class II = could cause temporary/reversible harm; Class III = unlikely to cause harm)
- a “what to do” line (check the lot code; stop using and return Class I/II food and drugs)

## Re-run the data fetch

Python 3 is enough; the script uses only the standard library.

```bash
python3 fetch_data.py
```

That overwrites `data.json` in this folder. Re-run it whenever you want fresher recalls.

To preview locally (needed because browsers block `fetch` of local files):

```bash
python3 -m http.server 8000
```

Then open [http://localhost:8000](http://localhost:8000).

## Deploy on GitHub Pages

1. Create a GitHub repository and push this folder (include `index.html`, `style.css`, `app.js`, `data.json`, `fetch_data.py`, and this README).
2. On GitHub, open **Settings → Pages**.
3. Under **Build and deployment**, set **Source** to **Deploy from a branch**.
4. Choose the branch (usually `main`) and folder `/ (root)`, then save.
5. After GitHub publishes, the site is at `https://<user>.github.io/<repo>/`.

Because the pages use relative paths (`style.css`, `app.js`, `data.json`), the same files work at a project URL or as a user site. Refresh `data.json` with `python3 fetch_data.py` and push again when you want updated recalls.
