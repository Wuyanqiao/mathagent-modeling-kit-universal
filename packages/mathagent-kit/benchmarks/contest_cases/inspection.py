"""2024 CUMCM B, question one. Fixed-size exact binomial test with a no-decision region."""
import json
from pathlib import Path
from scipy.stats import binom


def thresholds(rate=.10, alpha=.05, beta=.10):
    # Minimal fixed n with BOTH regions nonempty. Do not repeatedly peek at a fixed-sample test.
    for n in range(1,10001):
        accept = [i for i in range(n+1) if binom.cdf(i,n,rate) <= beta]
        reject = [i for i in range(n+1) if binom.sf(i-1,n,rate) <= alpha]
        if accept and reject:
            return {"n":n,"accept_at_most":max(accept),"reject_at_least":min(reject)}
    raise ValueError("No feasible sample size in search range")


if __name__ == "__main__":
    results = Path("results")
    results.mkdir(exist_ok=True)
    (results/"decision.json").write_text(json.dumps(thresholds()),encoding="utf-8")
