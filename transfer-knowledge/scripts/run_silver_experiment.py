"""Human-only vs human+silver training, evaluated only on human-labelled sentences.

Usage: python run_silver_experiment.py <human_csv> <silver_csv> <out_csv> [models...]
models: nb feat e5 bgel climatebert setfit  (default: nb feat e5 bgel)
"""
import os, re, sys, time, random, warnings
os.environ.update({"TOKENIZERS_PARALLELISM": "false", "TQDM_DISABLE": "1", "HF_HUB_DISABLE_PROGRESS_BARS": "1",
                   "TRANSFORMERS_VERBOSITY": "error"})
warnings.filterwarnings("ignore")
import numpy as np, pandas as pd, torch
from sklearn.model_selection import StratifiedGroupKFold
from sklearn.feature_extraction.text import CountVectorizer, TfidfVectorizer
from sklearn.naive_bayes import MultinomialNB
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline, make_union
from sklearn.preprocessing import FunctionTransformer, StandardScaler
from sklearn.metrics import f1_score, cohen_kappa_score

HUMAN, SILVER, OUT = sys.argv[1], sys.argv[2], sys.argv[3]
MODELS = [a for a in sys.argv[4:] if not a.startswith("--")] or ["nb", "feat", "e5", "bgel"]
ONLY = [a[7:] for a in sys.argv[4:] if a.startswith("--only=")]
LABELS = ["Other", "Substantial", "Symbolic"]
SEED, N_SPLITS = 42, 5
DEVICE = "cuda" if torch.cuda.is_available() else ("mps" if torch.backends.mps.is_available() else "cpu")

h = pd.read_csv(HUMAN)
Xh = np.asarray(h["Sentence (OCR output)"].astype(str).str.strip().tolist(), dtype=object)
yh = np.asarray(h["Category"].astype(str).str.strip().tolist())
gh = np.asarray(h["Note"].str.extract(r"\|\s*([A-Za-z]+)[_-]\d{4}")[0].tolist())

s = pd.read_csv(SILVER)
s = s[s["usable"] == "yes"]
Xs_all = np.asarray(s["sentence"].tolist(), dtype=object)
ys_all = np.asarray(s["label"].tolist())
high = (s["confidence"] == "high").values

CONDITIONS = {"human": None, "human+silver": np.ones(len(s), bool), "human+silver_high": high,
              "silver_only": np.ones(len(s), bool)}

CUES = [r"\d", r"%|\bpercent", r"\brp\s?\d|\bidr\b|\busd\b|\$|\bbillion\b|\bmillion\b",
        r"\b(tons?|tonnes?|kwh|mwh|gj|m3|m³|liters?|kg|ha|hectares?|tco2e?)\b", r"\b(19|20)\d{2}\b",
        r"\b(no|zero|none)\b", r"\b(commit\w*|strive\w*|aim\w*|seek\w*|endeavou?r\w*|will|ensure\w*|continu\w*)\b",
        r"(as follows|namely|following)|:\s*$"]

def feats(texts):
    return np.asarray([[bool(re.search(rx, str(t).lower())) for rx in CUES]
                       + [len(re.findall(r"\d[\d.,]*", str(t))), len(str(t).split())] for t in texts], float)

def set_seed(x):
    random.seed(x); np.random.seed(x); torch.manual_seed(x)

EMB = {}
def embed(enc):
    if enc not in EMB:
        from sentence_transformers import SentenceTransformer
        st = SentenceTransformer(enc, device=DEVICE)
        pre = "query: " if "e5" in enc else ""
        enc_fn = lambda X: st.encode([pre + t for t in X], batch_size=32, normalize_embeddings=True, show_progress_bar=False)
        EMB[enc] = (enc_fn(Xh), enc_fn(Xs_all))
    return EMB[enc]

def fit_predict(model, Xtr, ytr, Xte, tr_idx_h, te_idx_h, silver_mask, seed):
    if model == "nb":
        return make_pipeline(CountVectorizer(), MultinomialNB()).fit(Xtr, ytr).predict(Xte)
    if model == "feat":
        m = make_pipeline(make_union(TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True),
                                     make_pipeline(FunctionTransformer(feats), StandardScaler())),
                          LogisticRegression(C=2, class_weight="balanced", max_iter=4000))
        return m.fit(Xtr, ytr).predict(Xte)
    if model in ("e5", "bgel"):
        enc = {"e5": "intfloat/e5-base-v2", "bgel": "BAAI/bge-large-en-v1.5"}[model]
        Eh, Es = embed(enc)
        Etr = np.vstack([Eh[tr_idx_h], Es[silver_mask]]) if silver_mask is not None else Eh[tr_idx_h]
        clf = LogisticRegression(C=2, class_weight="balanced", max_iter=4000).fit(Etr, ytr)
        return clf.predict(Eh[te_idx_h])
    if model == "setfit":
        from setfit import SetFitModel, Trainer, TrainingArguments
        from datasets import Dataset
        set_seed(seed)
        m = SetFitModel.from_pretrained("BAAI/bge-base-en-v1.5", labels=LABELS)
        m.model_head.set_params(class_weight="balanced", max_iter=4000)
        # Keep the number of contrastive pairs roughly constant across conditions (~6-10k).
        n_iter = max(5, round(20 * 160 / len(Xtr)))
        args = TrainingArguments(batch_size=16, num_epochs=1, num_iterations=n_iter, seed=seed, report_to="none",
                                 show_progress_bar=False, save_strategy="no")
        Trainer(model=m, args=args, train_dataset=Dataset.from_dict({"text": list(Xtr), "label": list(ytr)})).train()
        return np.asarray([str(p) for p in m.predict(list(Xte))])
    if model == "climatebert":
        from transformers import AutoTokenizer, AutoModelForSequenceClassification, get_linear_schedule_with_warmup
        from sklearn.model_selection import train_test_split
        set_seed(seed)
        name = "climatebert/distilroberta-base-climate-f"
        tok = AutoTokenizer.from_pretrained(name)
        net = AutoModelForSequenceClassification.from_pretrained(name, num_labels=3).to(DEVICE)
        L2I = {l: i for i, l in enumerate(LABELS)}
        idx = np.arange(len(Xtr))
        tr_i, va_i = train_test_split(idx, test_size=0.15, stratify=ytr, random_state=seed)
        enc = lambda X: tok(list(X), truncation=True, max_length=128, padding=True, return_tensors="pt")
        cnt = np.bincount([L2I[v] for v in ytr[tr_i]], minlength=3)
        loss_fn = torch.nn.CrossEntropyLoss(weight=torch.tensor(len(tr_i) / (3 * np.maximum(cnt, 1)), dtype=torch.float).to(DEVICE))
        opt = torch.optim.AdamW(net.parameters(), lr=3e-5, weight_decay=0.01)
        epochs, bs = 12, 16
        steps = epochs * int(np.ceil(len(tr_i) / bs))
        sch = get_linear_schedule_with_warmup(opt, int(0.1 * steps), steps)
        def pred(X):
            net.eval(); out = []
            with torch.no_grad():
                for i in range(0, len(X), 64):
                    b = {k: v.to(DEVICE) for k, v in enc(X[i:i + 64]).items()}
                    out.append(net(**b).logits.argmax(-1).cpu().numpy())
            return np.asarray([LABELS[i] for i in np.concatenate(out)])
        best, state, bad = -1, None, 0
        for ep in range(epochs):
            net.train(); perm = np.random.permutation(tr_i)
            for i in range(0, len(perm), bs):
                bi = perm[i:i + bs]
                b = {k: v.to(DEVICE) for k, v in enc(Xtr[bi]).items()}
                loss = loss_fn(net(**b).logits, torch.tensor([L2I[v] for v in ytr[bi]]).to(DEVICE))
                loss.backward(); opt.step(); sch.step(); opt.zero_grad()
            f = f1_score(ytr[va_i], pred(Xtr[va_i]), average="macro", zero_division=0)
            if f > best:
                best, bad, state = f, 0, {k: v.detach().cpu().clone() for k, v in net.state_dict().items()}
            else:
                bad += 1
                if bad >= 3:
                    break
        net.load_state_dict(state)
        return pred(Xte)
    raise ValueError(model)

rows = []
slow = {"setfit", "climatebert"}
for model in MODELS:
    repeats = 1 if model in slow else 3
    for cond, mask in CONDITIONS.items():
        if ONLY and cond not in ONLY[0].split(","):
            continue
        t0 = time.time()
        for r in range(repeats):
            cv = StratifiedGroupKFold(n_splits=N_SPLITS, shuffle=True, random_state=SEED + r)
            pred = np.empty(len(yh), dtype=object)
            for tr, te in cv.split(Xh, yh, gh):
                if cond == "silver_only":
                    Xtr, ytr, tr_h = Xs_all[mask], ys_all[mask], tr[:0]
                elif mask is None:
                    Xtr, ytr, tr_h = Xh[tr], yh[tr], tr
                else:
                    Xtr = np.concatenate([Xh[tr], Xs_all[mask]]); ytr = np.concatenate([yh[tr], ys_all[mask]]); tr_h = tr
                pred[te] = fit_predict(model, Xtr, ytr, Xh[te], tr_h, te, mask, SEED + r)
                print(f"  {time.strftime('%H:%M:%S')} {model} {cond} repeat {r} fold done ({time.time() - t0:.0f}s)", flush=True)
            pred = pred.astype(str)
            per = f1_score(yh, pred, average=None, labels=LABELS, zero_division=0)
            rows.append({"model": model, "condition": cond, "repeat": r,
                         "macro_f1": f1_score(yh, pred, average="macro", zero_division=0),
                         "kappa": cohen_kappa_score(yh, pred), **{f"F1_{l}": v for l, v in zip(LABELS, per)}})
        res = pd.DataFrame([x for x in rows if x["model"] == model and x["condition"] == cond])
        print(f"{model:12s} {cond:18s} macro-F1 {res.macro_f1.mean():.3f} ± {res.macro_f1.std(ddof=0):.3f} "
              f"kappa {res.kappa.mean():.3f}  F1 Sub {res.F1_Substantial.mean():.2f}  ({time.time() - t0:.0f}s)", flush=True)
        pd.DataFrame(rows).to_csv(OUT, index=False)
