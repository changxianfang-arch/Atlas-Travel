"""Reproducible retrieval diagnostics. Uses only the bundled example questions."""
import json
from pathlib import Path

from app.services.guides import FILE, MODES, search


def evaluate(rows, mode):
    positive = rejected = correct = top3 = false_hits = 0
    reciprocal = 0.0
    details = []
    for row in rows:
        hits = search(row["city"], row["preferences"], priority=row["note"], mode=mode)
        titles = [g.title for g in hits]
        target = row["expected"]
        rank = titles.index(target) + 1 if target in titles else None
        if target:
            positive += 1
            correct += rank == 1
            top3 += rank is not None
            reciprocal += 1 / rank if rank else 0
        else:
            rejected += 1
            false_hits += bool(titles)
        details.append({**row, "results": titles, "rank": rank})
    return dict(positive=positive, negative=rejected, hit1=correct, hit3=top3,
                mrr3=round(reciprocal / positive, 4) if positive else None,
                false_hits=false_hits, details=details)


def main():
    report = {}
    for dataset in ("queries", "challenge", "expansion"):
        rows = [json.loads(line) for line in FILE.with_name(dataset + ".jsonl")
                .read_text(encoding="utf-8-sig").splitlines() if line.strip()]
        report[dataset] = {}
        print(dataset, "  Hit@1   Hit@3   MRR@3   false hits")
        for mode in MODES:
            r = evaluate(rows, mode)
            report[dataset][mode] = r
            print(f"{mode:10} {r['hit1']:2}/{r['positive']}   {r['hit3']:2}/{r['positive']}"
                  f"   {r['mrr3']:.4f}   {r['false_hits']}/{r['negative']}")
        for d in report[dataset]["rerank"]["details"]:
            if (d["results"] or [""])[0] != d["expected"]:
                print("  mismatch", d["city"], d["note"], d["results"])
    path = Path(__file__).resolve().parents[1] / "reports" / "retrieval.json"
    path.parent.mkdir(exist_ok=True)
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf8")
    if not report["queries"]["rerank"]["hit1"]:
        raise SystemExit("No relevant results. Check the local guide index.")


if __name__ == "__main__":
    main()

