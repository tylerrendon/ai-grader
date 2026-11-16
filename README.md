# AI Grader

AI Grader is a web app that grades student work against a professor's rubric.
A professor uploads a rubric and submissions; the app returns a score for each
rubric criterion, the evidence behind that score, and feedback the student can
use. Grades the model is unsure about are flagged for a human to review.

CSC 603/803 Generative AI capstone project, San Francisco State University.

## What it grades
- **Short answers**: an LLM scores each rubric criterion and quotes evidence from the answer.
- **Python code**: submissions run against pytest tests in a locked-down Docker
  sandbox, then an LLM reviews what tests can't check (readability, design, comments).

## Beyond calling an LLM
- Evidence check: quotes the model cites must actually appear in the submission.
- Self-consistency: each answer is graded several times; disagreement lowers confidence.
- Low-confidence grades go to a human review queue instead of being finalized.
- Prompt-injection detection for submissions that try to manipulate the grader.
- Evaluation against our own human-graded test set.

## Goals
| Metric | Target |
|---|---|
| AI score within 1 point of human grade | ≥ 80% of test set |
| Feedback quality (team rating 1–5) | Average ≥ 4 |
| Prompt-injection attempts caught | Most caught; failures shown in demo |
| Speed | Under 1 minute per 10 short answers |

## Team
| Member | Role |
|---|---|
| Tyler Duong | AI / grading pipeline |
| Tyler Morris | Code grading + back end |
| Matthew Tong | Front end + evaluation |

## Tech stack
Python, FastAPI, pytest, Docker, LLM API (to be decided).

## Setup
pip install openai python-dotenv

## Testing
For check in testing:
python app/grader.py
