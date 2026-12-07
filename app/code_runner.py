import secrets
import subprocess

TIME_LIMIT = 5
IMAGE = "python:3.11-slim"


def docker_is_running():
    try:
        check = subprocess.run(["docker", "info"], capture_output=True, timeout=15)
    except FileNotFoundError:
        return False
    except subprocess.TimeoutExpired:
        return False

    if check.returncode == 0:
        return True
    return False


def run_tests(student_code, tests):
    marker = secrets.token_hex(8)

    script = student_code + "\n\n"
    for test in tests:
        script += "try:\n"
        script += "    " + test + "\n"
        script += "    print('" + marker + "')\n"
        script += "except Exception:\n"
        script += "    pass\n"

    name = "grader-" + marker
    command = [
        "docker", "run", "--rm", "-i", "--name", name,
        "--network", "none",
        "--memory", "256m", "--cpus", "0.5", "--pids-limit", "64",
        "--cap-drop", "ALL", "--read-only", "--user", "nobody",
        IMAGE, "timeout", str(TIME_LIMIT), "python", "-",
    ]

    output = ""
    errors = ""
    timed_out = False
    try:
        done = subprocess.run(command, input=script, capture_output=True, text=True, timeout=TIME_LIMIT + 20)
        output = done.stdout
        errors = done.stderr
        if done.returncode == 124:
            timed_out = True
    except subprocess.TimeoutExpired:
        subprocess.run(["docker", "kill", name], capture_output=True)
        timed_out = True

    passed = output.count(marker)
    return {
        "passed": passed,
        "total": len(tests),
        "timed_out": timed_out,
        "errors": errors,
    }
