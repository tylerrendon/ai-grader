
import json
import re
from pathlib import Path

import uvicorn
from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from grader import DATA, grade

ASSIGNMENT = json.loads((DATA / "assignment.json").read_text(encoding="utf-8"))
CORRECTNESS_RUBRIC = {"total_points": 2, "criteria": [{
    "id": "correctness", "name": "Correctness", "max_points": 2,
    "levels": [{"points": 2, "description": "Correct and complete compared to the reference answer."},
               {"points": 1, "description": "Partially correct or missing key parts."},
               {"points": 0, "description": "Incorrect or missing."}]}]}

app = FastAPI(title="AI Grader")


class GradeRequest(BaseModel):
    answer: str
    question: str | None = None  # from /parse; omit to grade against data/assignment.json
    reference_answer: str = ""


class ParseRequest(BaseModel):
    text: str


def parse_assignment(text):
    questions = []
    for block in re.split(r"^\d+\.\s", text, flags=re.M)[1:]:
        question, _, answer = block.partition("Answer:")
        questions.append({"question": question.strip(), "reference_answer": answer.strip()})
    return questions

#regex, as of now lets assume that professors are following the format of Q/A, if time permits we can figure out how to have it so that the professor can upload any format of theres like Q/A or question and then no answer at all or even question and then answer in another format. for now we'll assume this


@app.post("/parse")
def parse(req: ParseRequest):
    return parse_assignment(req.text)


@app.post("/grade")
def grade_answer(req: GradeRequest):
    # Plain def, not async: grade() makes a blocking OpenAI call, so FastAPI runs it in a thread.
    assignment = ASSIGNMENT if req.question is None else {
        "question": req.question, "reference_answer": req.reference_answer, "rubric": CORRECTNESS_RUBRIC}
    return grade(assignment, req.answer)


# Serves static/index.html at "/". Mounted last so it doesn't shadow /grade.
app.mount("/", StaticFiles(directory=Path(__file__).parent / "static", html=True))


if __name__ == "__main__":
    uvicorn.run(app, host="127.0.0.1", port=8000)
