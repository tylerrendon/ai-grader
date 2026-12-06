import json
import re
import sqlite3
from datetime import datetime
from pathlib import Path

import uvicorn
from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from grader import grade

# Every question is scored 2 = correct, 1 = partly correct, 0 = wrong.
RUBRIC = {"total_points": 2, "criteria": [{
    "id": "correctness", "name": "Correctness", "max_points": 2,
    "levels": [{"points": 2, "description": "Correct and complete compared to the teacher's answer."},
               {"points": 1, "description": "Partly correct or missing key parts."},
               {"points": 0, "description": "Wrong or missing."}]}]}

app = FastAPI()

# All saved grades live in this one file at the top of the repo.
DB_FILE = Path(__file__).parent.parent / "grades.db"


def open_db():
    db = sqlite3.connect(DB_FILE)
    db.execute("""CREATE TABLE IF NOT EXISTS grades (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        student_id TEXT,
        total_score REAL,
        max_score REAL,
        needs_review INTEGER,
        results TEXT,
        graded_at TEXT)""")
    return db


class GradeRequest(BaseModel):
    document: str    # the teacher's questions and answers
    submission: str  # one student's answers


#regex, as of now lets assume that professors are following the format of Q/A, if time permits we can figure out how to have it so that the professor can upload any format of theres like Q/A or question and then no answer at all or even question and then answer in another format. for now we'll assume this
def split_by_number(text):
    # Turns "1. aaa  2. bbb" into {"1": "aaa", "2": "bbb"}
    pieces = re.split(r"^(\d+)\.\s", text, flags=re.M)
    numbered = {}
    for i in range(1, len(pieces), 2):
        numbered[pieces[i]] = pieces[i + 1].strip()
    return numbered


def split_by_student(text):
    # Turns "Student ID: 9014551 ... Student ID: 9020033 ..." into {"9014551": "...", "9020033": "..."}
    pieces = re.split(r"^\s*student\s*id\s*:\s*(\S+).*$", text, flags=re.M | re.I)
    students = {}
    for i in range(1, len(pieces), 2):
        students[pieces[i]] = pieces[i + 1].strip()
    return students


def grade_one_student(document, submission):
    questions = split_by_number(document)
    answers = split_by_number(submission)
    results = []
    for number, text in questions.items():
        parts = text.split("Answer:")
        question = parts[0].strip()
        teacher_answer = parts[1].strip() if len(parts) > 1 else ""
        student_answer = answers.get(number, "")  # skipped question = empty answer

        result = grade({"question": question, "reference_answer": teacher_answer, "rubric": RUBRIC}, student_answer)
        result["number"] = number
        result["question"] = question
        results.append(result)
    return results


@app.post("/grade")
def grade_submission(req: GradeRequest):
    return grade_one_student(req.document, req.submission)


@app.post("/grade-batch")
def grade_batch(req: GradeRequest):
    students = split_by_student(req.submission)
    if not students:
        raise HTTPException(400, "Start each student's answers with a line like: Student ID: 9014551")

    graded_at = datetime.now().isoformat()  # same time for the whole class
    rows = []
    for student_id, submission in students.items():
        try:
            results = grade_one_student(req.document, submission)
        except Exception:
            results = []  # this student failed (shows as 0 / 0, needs review); keep grading the rest

        total = 0
        max_total = 0
        needs_review = not results  # a failed student always needs review
        for r in results:
            total += r["total_score"]
            max_total += r["max_score"]
            if r["needs_review"]:
                needs_review = True

        rows.append({
            "student_id": student_id,
            "total_score": total,
            "max_score": max_total,
            "needs_review": needs_review,
            "results": results,  # full per-question detail, for clicking a row
        })

        # Save each student as soon as they're graded
        db = open_db()
        db.execute(
            "INSERT INTO grades (student_id, total_score, max_score, needs_review, results, graded_at) "
            "VALUES (?, ?, ?, ?, ?, ?)",
            (student_id, total, max_total, needs_review, json.dumps(results), graded_at))
        db.commit()
        db.close()
    return rows


@app.get("/results")
def get_results():
    # Returns the most recently graded class, in the same shape as /grade-batch
    db = open_db()
    saved = db.execute(
        "SELECT student_id, total_score, max_score, needs_review, results FROM grades "
        "WHERE graded_at = (SELECT MAX(graded_at) FROM grades) ORDER BY id").fetchall()
    db.close()

    rows = []
    for student_id, total, max_total, needs_review, results in saved:
        rows.append({
            "student_id": student_id,
            "total_score": total,
            "max_score": max_total,
            "needs_review": bool(needs_review),
            "results": json.loads(results),
        })
    return rows


# Serves the web page (static/index.html). Must stay below /grade and /grade-batch.
app.mount("/", StaticFiles(directory=Path(__file__).parent / "static", html=True))


if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=8000)
