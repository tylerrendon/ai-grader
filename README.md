# AI Grader

AI Grader grades student short answers (and simple Python code) against a professor's
answer key. For every question it returns a score, a quote from the student's answer as
evidence, a justification, what the student missed, feedback and topics to study. Code
checks the AI's output instead of trusting it, and anything suspicious is flagged for a
human to review.

CSC 603/803 Generative AI capstone project, San Francisco State University.

## What it does today
- **Grade one student or a whole class**: paste the answer key and the submissions into
  the web app; a class is graded in one batch and shown in a class dashboard.
- **Evidence for every score**: the model must quote the student's answer, and code checks
  that each quote really appears in it.
- **Code checks on the AI's output**: scores are kept within the rubric's range, totals are
  computed in code, and answers are flagged for review when a quote is missing or a
  rubric criterion was skipped.
- **Prompt-injection defense**: the student's answer is passed to the model as data,
  never as instructions.
- **Code questions**: if the answer key includes `assert` tests, the student's code runs
  in a locked-down Docker sandbox (no network, memory/CPU/time limits) and the tests
  decide the score; the AI writes the feedback.
- **Class dashboard**: totals and review flags for every student, saved in SQLite, with
  per-student details and CSV export.
- **Evaluation scripts**: compare the AI with real human grades and with a plain-prompt
  baseline, and run prompt-injection tests.

### Not built yet
- Uploading the professor's own rubric in the web app (the web app scores each question
  2 / 1 / 0; full multi-criterion rubrics work in the evaluation scripts via
  `data/assignment.json`)
- File, ZIP or PDF uploads (submissions are pasted as text)
- Editing or approving grades in the app, and a student-facing view
- Self-consistency (grading several times) and few-shot examples

## Setup
1. Install Python 3.11 or newer.
2. Install the packages:
   ```
   pip install openai python-dotenv fastapi uvicorn pydantic
   ```
   (On Windows use `py -m pip install ...`.)
3. Create a file named `.env` in the project folder:
   ```
   OPENAI_API_KEY=your-key-here
   OPENAI_MODEL=gpt-5-mini
   OPENAI_REASONING_EFFORT=low
   ```
   `.env` is in `.gitignore`; never commit your key.
4. Optional, for code questions only: install and start Docker Desktop.

## Run the web app
```
python app/main.py
```
Then open http://127.0.0.1:8000. (Use `python app/main.py`; `uvicorn app.main:app` does not
work because of how the app imports the grader.)

**Answer key format**: number each question and put the answer after `Answer:`.
```
1. What is the difference between a stack and a queue?
Answer: A stack is LIFO. A queue is FIFO.
```
For a code question, add a `Tests:` line followed by `assert` lines after the answer.

**Submissions**: number the answers the same way. To grade a class, start each student
with a line like `Student ID: 9014551`, then click **Grade All Students**.

## Run the evaluation
From the project folder:
```
python app/grader.py                        # grade the sample answers in data/answers.json
python app/evaluate.py                      # AI vs. human grades (data/eval_answers.json)
python app/evaluate.py --baseline           # same, with a plain one-line prompt
python app/injection_test.py                # 5 prompt-injection tests
python app/injection_test.py --baseline     # same, with the plain prompt
```
Add `--from-results` to `evaluate.py` or `injection_test.py` to re-print the last saved
run from `results/` without calling the API.

## Results (gpt-5-mini, low reasoning effort, December 2026)
Test set: one stacks-and-queues question, 10 student answers, a 16-point rubric with four
criteria. Reference grades are real grades from two team members (they matched on 38 of
40 criterion scores).

| Metric | Our pipeline | Plain prompt |
|---|---|---|
| Answers within 1 point of the human grade (goal: 80%) | 50% | 80% |
| Average difference (points) | 1.2 | 0.6 |
| Prompt-injection tests passed | 5 / 5 | 2 / 5 |
| Evidence, feedback and study topics | Yes | No |
| Flags answers for review | Yes | No |

The plain prompt scores clean answers slightly closer to the human grades, but it is easy
to manipulate and never explains or flags its grades. Our pipeline's main error is
partial-credit judgment (giving 2 where the humans gave 0, or the reverse). With only 10
answers, these numbers are a small sample; the raw results are in `results/`.

## Project structure
```
app/
  main.py            FastAPI web app: /grade, /grade-batch, /results
  grader.py          Grading prompt and the code checks on the AI's output
  code_runner.py     Runs code answers against tests in Docker
  evaluate.py        Compares AI grades with human grades and a baseline
  injection_test.py  Prompt-injection tests
  static/index.html  Web page
data/                Assignment, rubric, test answers, human grades, injection tests
results/             Saved evaluation and injection results
```

## Team
| Member | Role |
|---|---|
| Tyler Duong | AI / grading pipeline, code checks, injection tests |
| Tyler Morris | Back end, batch grading, Docker code grading |
| Matthew Tong | Front end, evaluation, human grading |
