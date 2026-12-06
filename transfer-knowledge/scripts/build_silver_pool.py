"""Build a stratified sample of real English sentences from extracted 2025 report text.

Usage: python build_silver_pool.py <extracted_text_dir> <human_labels_csv> <out_dir> [n_total]
"""
import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd

TEXT_DIR, HUMAN_CSV, OUT = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
N_TOTAL = int(sys.argv[4]) if len(sys.argv) > 4 else 800
SEED = 20261206
OUT.mkdir(parents=True, exist_ok=True)

EN = set("the of and to in is are was were for with that this by on as from our has have been which its their at be an or will".split())
ID = set("yang dan di untuk dengan dalam ini pada dari adalah oleh kami tersebut serta telah atas sebagai akan juga tidak perusahaan tahun".split())
ESG = re.compile(r"\b(environment\w*|emission\w*|ghg|carbon|co2|climate|energy|electricity|renewable|solar|water|wastewater|waste|recycl\w*|plastic|biodiversity|forest\w*|mangrove|tree\w*|reforest\w*|community|communities|csr|social|employee\w*|worker\w*|training|safety|health|occupational|fatalit\w*|accident\w*|gender|women|diversity|human rights|supplier\w*|sustainab\w*|esg|gri|ethic\w*|corruption|bribery|complaint\w*|customer satisfaction|donation\w*|scholarship\w*|msme\w*|empowerment|pollution|hazardous|b3|fuel|diesel)\b")
NUM = re.compile(r"\d")
COMMIT = re.compile(r"\b(commit\w*|strive\w*|aim\w*|aspir\w*|seek\w*|endeavou?r\w*|will|ensure\w*|continu\w*|believe\w*|dedicat\w*|support\w*|focus\w*|priorit\w*|target\w*)\b")


def is_english(s: str) -> bool:
    toks = re.findall(r"[a-z]+", s.lower())
    en = sum(t in EN for t in toks)
    idn = sum(t in ID for t in toks)
    return en >= 3 and idn == 0


def clean_sentences(text: str) -> list[str]:
    text = re.sub(r"-\n(?=[a-z])", "", text)        # de-hyphenate line breaks
    text = re.sub(r"\s+", " ", text)
    parts = re.split(r"(?<=[.!?])\s+(?=[A-Z\"“(])", text)
    out = []
    for p in parts:
        p = p.strip()
        p = re.sub(r"(\s+\d{1,2}\.)+$", "", p).strip()          # trailing list numbers "... 2."
        if any(bad in p for bad in ("|", "●", "•", "Annual Report", "Laporan", "Tbk.")):
            continue                                            # merged page headers
        if p.count("[") != p.count("]") or p.count("(") != p.count(")"):
            continue                                            # fragments like "E.1] ..."
        if re.search(r"\b(No|Nos|Rp|Ref|Art|vs|e\.g|i\.e)\.$", p):
            continue                                            # cut off at an abbreviation
        n = len(p.split())
        if not (10 <= n <= 70) or not p[0].isupper() or not p.endswith("."):
            continue
        letters = sum(ch.isalpha() for ch in p)
        digits = sum(ch.isdigit() for ch in p)
        if letters / len(p) < 0.7 or digits / len(p) > 0.12:   # tables, number dumps
            continue
        caps = sum(w[:1].isupper() for w in p.split())
        if caps / n > 0.5:                                      # headers, name lists
            continue
        if is_english(p):
            out.append(p)
    return out


human = pd.read_csv(HUMAN_CSV)
human_companies = set(human["Note"].str.extract(r"\|\s*([A-Za-z]+)[_-]\d{4}")[0].dropna())
human_sents = set(human["Sentence (OCR output)"].str.strip().str.lower())

rows = []
files = sorted(TEXT_DIR.glob("*_ocr_text.txt"))
for f in files:
    m = re.match(r"([A-Za-z]+)[_-](\d{4})_ocr_text", f.name)
    if not m:
        continue
    company, year = m.group(1), m.group(2)
    if company in human_companies:
        continue
    seen = set()
    for s in clean_sentences(f.read_text(encoding="utf-8", errors="ignore")):
        key = s.lower()
        if key in seen or key in human_sents:
            continue
        seen.add(key)
        sl = s.lower()
        esg, num, com = bool(ESG.search(sl)), bool(NUM.search(sl)), bool(COMMIT.search(sl))
        stratum = ("S1_esg_number" if esg and num else "S2_esg_commitment" if esg and com
                   else "S3_esg_other" if esg else "S4_any")
        rows.append({"company": company, "year": year, "sentence": s, "stratum": stratum})

pool = pd.DataFrame(rows)
# Drop sentences repeated across reports (boilerplate such as group-wide statements).
pool = pool[~pool.duplicated("sentence", keep=False)]
print(f"reports used: {pool.company.nunique()} (excluded {len(human_companies)} human-set companies)")
print("pool by stratum:", pool.stratum.value_counts().to_dict())

quota = {"S1_esg_number": 0.40, "S2_esg_commitment": 0.25, "S3_esg_other": 0.25, "S4_any": 0.10}
rng = np.random.default_rng(SEED)
picked = []
used_per_company: dict[str, int] = {}
for stratum, share in quota.items():
    k = round(N_TOTAL * share)
    cand = pool[pool.stratum == stratum].sample(frac=1, random_state=int(rng.integers(1e9)))
    # Spread across reports: first pass at most 1 per company per stratum, then fill.
    first = cand.drop_duplicates("company")
    first = first[[used_per_company.get(c, 0) < 2 for c in first.company]]
    take = first.head(k)
    if len(take) < k:
        rest = cand.drop(take.index)
        take = pd.concat([take, rest.head(k - len(take))])
    for c in take.company:
        used_per_company[c] = used_per_company.get(c, 0) + 1
    picked.append(take)

sample = pd.concat(picked).sample(frac=1, random_state=SEED).reset_index(drop=True)
sample.insert(0, "id", [f"S{i + 1:04d}" for i in range(len(sample))])
sample.to_csv(OUT / "silver_pool_800.csv", index=False)
print(f"sampled {len(sample)} sentences from {sample.company.nunique()} reports")
print(sample.stratum.value_counts().to_dict())
print("max per report:", sample.company.value_counts().max())

# Blind batches for the labelling agents: id + sentence only.
blind = sample[["id", "sentence"]]
for b, idx in enumerate(np.array_split(np.arange(len(blind)), 4), start=1):
    chunk = blind.iloc[idx]
    chunk.to_csv(OUT / f"batch_{b}.csv", index=False)
    print(f"batch_{b}.csv: {len(chunk)} rows")
