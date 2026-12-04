import re
from pathlib import Path

import uvicorn
from fastapi import FastAPI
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


@app.post("/grade")
def grade_submission(req: GradeRequest):
    questions = split_by_number(req.document)
    answers = split_by_number(req.submission)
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


# Serves the web page (static/index.html). Must stay below /grade.
app.mount("/", StaticFiles(directory=Path(__file__).parent / "static", html=True))


if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=8000)
