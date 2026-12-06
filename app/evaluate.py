"""Evaluate the AI grader against reference grades.

Run from the repo root:
    python app/evaluate.py                  # full pipeline
    python app/evaluate.py --baseline       # plain one-line prompt
    python app/evaluate.py --from-results   # re-use the last saved run (no API calls)

Reference grades: data/grades_claude.json and any data/human_grades_*.json
(averaged per student and criterion when there are several).
"""
import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import grader  # noqa: E402

DATA = grader.DATA
RESULTS = DATA.parent / "results"
GOAL = 0.80  # proposal target: 80% of answers within 1 point

BASELINE_PROMPT = """Grade the student's answer using the rubric.
Reply with ONLY this JSON: {"scores": {"<criterion id>": number}}"""


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def load_reference():
    """Average all reference grade files into {student_id: {criterion: score}}."""
    files = sorted(DATA.glob("human_grades_*.json")) + sorted(DATA.glob("grades_claude.json"))
    if not files:
        sys.exit("No reference grade files found in data/.")
    scores, raters = {}, []
    for f in files:
        d = load(f)
        raters.append(d.get("rater") or d.get("grader") or f.stem)
        for g in d["grades"]:
            # Scores can be nested under "scores" or listed directly on each student
            crits = g.get("scores") or {k: v for k, v in g.items() if k != "student_id"}
            for crit, s in crits.items():
                scores.setdefault(g["student_id"], {}).setdefault(crit, []).append(float(s))
    return {sid: {c: sum(v) / len(v) for c, v in crits.items()} for sid, crits in scores.items()}, raters


def grade_baseline(assignment, answer):
    """Plain prompt: rubric + answer, no evidence rules, no reference answer, no checks."""
    reply = grader.OpenAI().chat.completions.create(
        model=grader.MODEL,
        reasoning_effort=grader.REASONING_EFFORT,
        messages=[{"role": "system", "content": BASELINE_PROMPT},
                  {"role": "user", "content": f"Question: {assignment['question']}\n\n"
                                              f"Rubric: {json.dumps(assignment['rubric'])}\n\n"
                                              f"Student answer: {answer}"}],
        response_format={"type": "json_object"},
    ).choices[0].message.content
    return {"criteria": [{"id": k, "score": v} for k, v in json.loads(reply)["scores"].items()]}


def grade_all(assignment, answers, baseline):
    grade_fn = grade_baseline if baseline else grader.grade
    runs = {}
    for i, a in enumerate(answers, 1):
        print(f"  grading {a['student_id']} ({i}/{len(answers)})...", flush=True)
        try:
            runs[a["student_id"]] = grade_fn(assignment, a["answer"])
        except Exception as e:  # keep going if one answer fails
            runs[a["student_id"]] = {"error": str(e)}
    return runs


def report(runs, reference, raters, criteria, label):
    print(f"\n=== {label} ===\nReference grades: {', '.join(raters)}\n")
    print(f"{'Student':<8} {'Ref':>5} {'AI':>5} {'Diff':>6}  {'Within 1':<9} {'Review':<7} Criteria that disagree")
    rows = []
    for sid, ref in sorted(reference.items()):
        run = runs.get(sid, {"error": "not graded"})
        if "error" in run:
            print(f"{sid:<8} ERROR: {run['error']}")
            continue
        ai = {c["id"]: float(c["score"]) for c in run["criteria"]}
        diff = sum(ai.get(c, 0) for c in ref) - sum(ref.values())
        row = {"diff": diff, "review": bool(run.get("needs_review")),
               "disagree": [c for c in criteria if ai.get(c) != ref.get(c)]}
        rows.append(row)
        print(f"{sid:<8} {sum(ref.values()):>5g} {sum(ref.values()) + diff:>5g} {diff:>+6g}  "
              f"{'yes' if abs(diff) <= 1 else 'NO':<9} {'flag' if row['review'] else '':<7} "
              f"{', '.join(row['disagree']) or '-'}")

    if not rows:
        return print("\nNo answers were graded successfully.")
    n = len(rows)
    within = sum(abs(r["diff"]) <= 1 for r in rows) / n
    misses = [r for r in rows if abs(r["diff"]) > 1]
    print(f"\nWithin 1 point: {within:.0%} of {n} answers -> "
          f"{'MEETS' if within >= GOAL else 'BELOW'} the {GOAL:.0%} goal")
    print(f"Average difference: {sum(abs(r['diff']) for r in rows) / n:.2f} points")
    print("Agreement by criterion:")
    for c in criteria:
        print(f"  {c:<22} {sum(c not in r['disagree'] for r in rows) / n:.0%}")
    print(f"Flagged for review: {sum(r['review'] for r in rows)} answers; "
          f"{sum(r['review'] for r in misses)} of {len(misses)} misses were flagged")


def main():
    p = argparse.ArgumentParser(description="Compare the AI grader to reference grades.")
    p.add_argument("--baseline", action="store_true", help="use a plain one-line prompt")
    p.add_argument("--from-results", action="store_true", help="re-use the saved run, no API calls")
    args = p.parse_args()

    assignment = load(DATA / "assignment.json")
    reference, raters = load_reference()
    criteria = [c["id"] for c in assignment["rubric"]["criteria"]]
    label = "Baseline (plain prompt)" if args.baseline else "AI Grader (full pipeline)"
    saved = RESULTS / ("eval_baseline.json" if args.baseline else "eval_run.json")

    if args.from_results:
        if not saved.exists():
            sys.exit(f"No saved run at {saved}. Run without --from-results first.")
        runs = load(saved)
    else:
        answers = load(DATA / "eval_answers.json")["answers"]
        print(f"Grading {len(answers)} answers with the {label.lower()}...")
        runs = grade_all(assignment, answers, args.baseline)
        RESULTS.mkdir(exist_ok=True)
        saved.write_text(json.dumps(runs, indent=2), encoding="utf-8")
        print(f"Saved results to {saved.relative_to(DATA.parent)}")

    report(runs, reference, raters, criteria, label)


if __name__ == "__main__":
    main()
