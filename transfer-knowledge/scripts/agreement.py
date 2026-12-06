"""Compare blind Claude labels with Yudhis labels."""
import sys
import numpy as np
import pandas as pd
from sklearn.metrics import cohen_kappa_score, confusion_matrix, f1_score, accuracy_score

human = pd.read_csv(sys.argv[1])
claude = pd.read_csv(sys.argv[2])
m = human.merge(claude, left_on="No.", right_on="id", how="left")
assert m["label"].notna().all(), m[m["label"].isna()]["No."].tolist()
m["label"] = m["label"].str.strip()
L = ["Other", "Substantial", "Symbolic"]
y, c = m["Category"].values, m["label"].values
print("n =", len(m), "| Claude label counts:", pd.Series(c).value_counts().to_dict())
print(f"Cohen's kappa: {cohen_kappa_score(y, c):.3f}")
print(f"Raw agreement: {accuracy_score(y, c):.3f}")
print(f"Macro-F1 (Yudhis as truth): {f1_score(y, c, average='macro'):.3f}")
print("Per-class F1:", dict(zip(L, np.round(f1_score(y, c, average=None, labels=L), 2))))
print("\nConfusion (rows = Yudhis, cols = Claude):")
print(pd.DataFrame(confusion_matrix(y, c, labels=L), index=L, columns=L))

# Bootstrap 95% CI for kappa.
rng = np.random.default_rng(0)
ks = [cohen_kappa_score(y[i], c[i]) for i in (rng.integers(0, len(y), len(y)) for _ in range(2000))]
print(f"\nKappa 95% bootstrap CI: [{np.percentile(ks, 2.5):.3f}, {np.percentile(ks, 97.5):.3f}]")

# Binary views that matter for the paper.
for name, pos in [("Substantial vs rest", "Substantial"), ("Other vs claim", "Other")]:
    print(f"{name}: kappa {cohen_kappa_score(y == pos, c == pos):.3f}")

pd.set_option("display.max_colwidth", 140, "display.width", 250)
dis = m[m["Category"] != m["label"]][["No.", "Sentence (OCR output)", "Category", "Reason", "label", "reason"]]
dis.columns = ["id", "sentence", "yudhis", "yudhis_reason", "claude", "claude_reason"]
dis.to_csv(sys.argv[3], index=False)
print(f"\n{len(dis)} disagreements written to {sys.argv[3]}")
