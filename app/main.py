import json
import re
import sqlite3
from datetime import datetime
from pathlib import Path

import uvicorn
from fastapi import FastAPI, HTTPException
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from code_runner import docker_is_running, run_tests
from grader import grade

# Every question is scored 2 = correct, 1 = partly correct, 0 = wrong.
RUBRIC = {"total_points": 2, "criteria": [{
    "id": "correctness", "name": "Correctness", "max_points": 2,
    "levels": [{"points": 2, "description": "Correct and complete compared to the teacher's answer."},
               {"points": 1, "description": "Partly correct or missing key parts."},
               {"points": 0, "description": "Wrong or missing."}]}]}

app = FastAPI()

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
    students = {}
    current_id = None
    for line in text.splitlines():
        if line.strip().lower().startswith("student id:"):
            parts = line.split(":", 1)
            current_id = parts[1].strip()
            students[current_id] = ""
        elif current_id is not None:
            students[current_id] = students[current_id] + line + "\n"

    for student_id in students:
        students[student_id] = students[student_id].strip()
    return students


def grade_code_question(question, teacher_answer, student_answer, tests):
    if not docker_is_running():
        raise HTTPException(503, "Code grading needs Docker Desktop running. Start it and try again.")
    run = run_tests(student_answer, tests)

    if run["passed"] == run["total"]:
        score = 2
    elif run["passed"] > 0:
        score = 1
    else:
        score = 0

    summary = "Passed " + str(run["passed"]) + " of " + str(run["total"]) + " tests."
    if run["timed_out"]:
        summary += " The code was stopped for running too long (maybe an infinite loop)."
    elif run["errors"].strip() != "":
        error_lines = run["errors"].strip().splitlines()
        last_error_line = error_lines[-1]
        summary += " Error: " + last_error_line

    question_with_results = question + "\n\nAutomated test results: " + summary
    assignment = {"question": question_with_results, "reference_answer": teacher_answer, "rubric": RUBRIC}
    result = grade(assignment, student_answer)

    for criterion in result["criteria"]:
        criterion["score"] = score
        criterion["justification"] = summary + " " + criterion["justification"]
        if score == 2:
            criterion["gaps"] = []
    result["total_score"] = score
    if score == 2:
        result["study_topics"] = []
    result["tests_passed"] = run["passed"]
    result["tests_total"] = run["total"]
    return result


def grade_one_student(document, submission):
    questions = split_by_number(document)
    answers = split_by_number(submission)
    results = []
    for number, text in questions.items():
        parts = text.split("Answer:")
        question = parts[0].strip()
        teacher_answer = ""
        if len(parts) > 1:
            teacher_answer = parts[1].strip()
        student_answer = answers.get(number, "")  # skipped question = empty answer

        model_answer = ""
        tests = []
        reached_tests = False
        for line in teacher_answer.splitlines():
            if line.strip().lower() == "tests:":
                reached_tests = True
            elif reached_tests:
                if line.strip().startswith("assert"):
                    tests.append(line.strip())
            else:
                model_answer = model_answer + line + "\n"

        if len(tests) > 0:
            result = grade_code_question(question, model_answer.strip(), student_answer, tests)
        else:
            assignment = {"question": question, "reference_answer": teacher_answer, "rubric": RUBRIC}
            result = grade(assignment, student_answer)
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
    if len(students) == 0:
        raise HTTPException(400, "Start each student's answers with a line like: Student ID: 9014551")

    graded_at = datetime.now().isoformat()
    rows = []
    for student_id, submission in students.items():
        try:
            results = grade_one_student(req.document, submission)
        except HTTPException:
            raise
        except Exception:
            results = []

        total = 0
        max_total = 0
        needs_review = False
        if len(results) == 0:
            needs_review = True
        for result in results:
            total = total + result["total_score"]
            max_total = max_total + result["max_score"]
            if result["needs_review"]:
                needs_review = True

        rows.append({
            "student_id": student_id,
            "total_score": total,
            "max_score": max_total,
            "needs_review": needs_review,
            "results": results,
        })

        results_text = json.dumps(results)
        db = open_db()
        db.execute(
            "INSERT INTO grades (student_id, total_score, max_score, needs_review, results, graded_at) VALUES (?, ?, ?, ?, ?, ?)",
            (student_id, total, max_total, needs_review, results_text, graded_at),
        )
        db.commit()
        db.close()
    return rows


@app.get("/results")
def get_results():
    db = open_db()
    latest_row = db.execute("SELECT MAX(graded_at) FROM grades").fetchone()
    latest_time = latest_row[0]
    saved = db.execute(
        "SELECT student_id, total_score, max_score, needs_review, results FROM grades WHERE graded_at = ? ORDER BY id",
        (latest_time,),
    ).fetchall()
    db.close()

    rows = []
    for row in saved:
        student_id = row[0]
        total = row[1]
        max_total = row[2]
        needs_review = False
        if row[3] == 1:
            needs_review = True
        results = json.loads(row[4])

        rows.append({
            "student_id": student_id,
            "total_score": total,
            "max_score": max_total,
            "needs_review": needs_review,
            "results": results,
        })
    return rows


# Serves the web page (static/index.html). Must stay below /grade and /grade-batch.
app.mount("/", StaticFiles(directory=Path(__file__).parent / "static", html=True))


if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=8000)
