from __future__ import annotations

import ast
import json
import subprocess
import sys
import time
from pathlib import Path
from typing import Any


DISALLOWED_MODULES = {
    "os",
    "sys",
    "subprocess",
    "socket",
    "shutil",
    "pathlib",
    "ctypes",
    "importlib",
    "urllib",
    "requests",
    "http",
}

DISALLOWED_CALLS = {"eval", "exec", "open", "__import__", "compile", "input"}


class CodingService:
    """Provides coding challenges and safe subprocess test-case evaluation."""

    def __init__(self, dataset_path: str | Path, timeout_seconds: int = 3) -> None:
        self.dataset_path = Path(dataset_path)
        self.timeout_seconds = timeout_seconds

    def _load_challenges(self) -> list[dict[str, Any]]:
        if not self.dataset_path.exists():
            return []
        data = json.loads(self.dataset_path.read_text(encoding="utf-8"))
        return data.get("coding_challenges", [])

    def get_challenges(self) -> list[dict[str, Any]]:
        challenges = self._load_challenges()
        sanitized: list[dict[str, Any]] = []
        for c in challenges:
            visible_cases = [tc for tc in c.get("test_cases", []) if tc.get("visible", True)]
            sanitized.append(
                {
                    "id": c["id"],
                    "title": c["title"],
                    "difficulty": c["difficulty"],
                    "topic": c["topic"],
                    "description": c["description"],
                    "examples": c.get("examples", []),
                    "constraints": c.get("constraints", []),
                    "function_name": c["function_name"],
                    "starter_code": c["starter_code"],
                    "visible_test_cases": visible_cases,
                    "total_test_cases": len(c.get("test_cases", [])),
                    "hint": c.get("hint", ""),
                }
            )
        return sanitized

    def get_challenge_by_id(self, challenge_id: str) -> dict[str, Any] | None:
        for c in self._load_challenges():
            if c.get("id") == challenge_id:
                return c
        return None

    @staticmethod
    def _validate_ast(code: str) -> str | None:
        """Parse candidate code and block unsafe imports or builtins before execution."""
        try:
            tree = ast.parse(code)
        except SyntaxError as exc:
            return f"SyntaxError on line {exc.lineno}: {exc.msg}"

        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    root_mod = alias.name.split(".")[0]
                    if root_mod in DISALLOWED_MODULES:
                        return f"Import of '{root_mod}' is restricted in the coding sandbox."
            elif isinstance(node, ast.ImportFrom):
                if node.module:
                    root_mod = node.module.split(".")[0]
                    if root_mod in DISALLOWED_MODULES:
                        return f"Import from '{root_mod}' is restricted in the coding sandbox."
            elif isinstance(node, ast.Call):
                if isinstance(node.func, ast.Name) and node.func.id in DISALLOWED_CALLS:
                    return f"Built-in call '{node.func.id}' is restricted in the coding sandbox."
        return None

    def evaluate_submission(self, challenge_id: str, code: str) -> dict[str, Any]:
        """Run candidate Python code against visible and hidden test cases in a subprocess."""
        challenge = self.get_challenge_by_id(challenge_id)
        if not challenge:
            raise ValueError(f"Coding challenge '{challenge_id}' not found.")

        source = (code or "").strip()
        if not source:
            return {
                "challenge_id": challenge_id,
                "title": challenge["title"],
                "status": "Empty Submission",
                "score": 0,
                "passed_count": 0,
                "total_count": len(challenge["test_cases"]),
                "execution_ms": 0,
                "error": "Please write a function implementation before running tests.",
                "test_results": [],
            }

        validation_error = self._validate_ast(source)
        if validation_error:
            status = "Syntax Error" if validation_error.startswith("SyntaxError") else "Restricted Code"
            return {
                "challenge_id": challenge_id,
                "title": challenge["title"],
                "status": status,
                "score": 0,
                "passed_count": 0,
                "total_count": len(challenge["test_cases"]),
                "execution_ms": 0,
                "error": validation_error,
                "test_results": [],
            }

        fn_name = challenge["function_name"]
        test_cases = challenge["test_cases"]

        runner_script = (
            "import io, json, sys\n"
            "payload = json.loads(sys.stdin.read())\n"
            "code = payload['code']\n"
            "fn_name = payload['function_name']\n"
            "cases = payload['test_cases']\n"
            "ns = {}\n"
            "real_stdout = sys.stdout\n"
            "sys.stdout = io.StringIO()\n"
            "try:\n"
            "    exec(compile(code, '<submission>', 'exec'), ns)\n"
            "except Exception as exc:\n"
            "    sys.stdout = real_stdout\n"
            "    print(json.dumps({'fatal_error': f'{type(exc).__name__}: {exc}'}))\n"
            "    sys.exit(0)\n"
            "fn = ns.get(fn_name)\n"
            "if not callable(fn):\n"
            "    sys.stdout = real_stdout\n"
            "    print(json.dumps({'fatal_error': f'Function `{fn_name}` was not defined.'}))\n"
            "    sys.exit(0)\n"
            "results = []\n"
            "for idx, tc in enumerate(cases):\n"
            "    args = tc['input_args']\n"
            "    expected = tc['expected']\n"
            "    visible = tc.get('visible', True)\n"
            "    try:\n"
            "        actual = fn(*args)\n"
            "        passed = actual == expected\n"
            "        results.append({'index': idx + 1, 'visible': visible, 'passed': passed, 'input': args if visible else 'Hidden', 'expected': expected if visible else 'Hidden', 'actual': actual if visible else ('Matched' if passed else 'Mismatch'), 'error': None})\n"
            "    except Exception as exc:\n"
            "        results.append({'index': idx + 1, 'visible': visible, 'passed': False, 'input': args if visible else 'Hidden', 'expected': expected if visible else 'Hidden', 'actual': None, 'error': f'{type(exc).__name__}: {exc}'})\n"
            "sys.stdout = real_stdout\n"
            "print(json.dumps({'results': results}))\n"
        )

        stdin_payload = json.dumps(
            {
                "code": source,
                "function_name": fn_name,
                "test_cases": test_cases,
            }
        )

        start_time = time.perf_counter()
        try:
            proc = subprocess.run(
                [sys.executable, "-I", "-c", runner_script],
                input=stdin_payload,
                text=True,
                capture_output=True,
                timeout=self.timeout_seconds,
            )
            elapsed_ms = round((time.perf_counter() - start_time) * 1000)
        except subprocess.TimeoutExpired:
            return {
                "challenge_id": challenge_id,
                "title": challenge["title"],
                "status": "Timeout",
                "score": 0,
                "passed_count": 0,
                "total_count": len(test_cases),
                "execution_ms": self.timeout_seconds * 1000,
                "error": f"Execution timed out after {self.timeout_seconds}s. Check for infinite loops.",
                "test_results": [],
            }

        if proc.returncode != 0 or not proc.stdout.strip():
            stderr_msg = proc.stderr.strip() or "Execution failed with no output."
            return {
                "challenge_id": challenge_id,
                "title": challenge["title"],
                "status": "Runtime Error",
                "score": 0,
                "passed_count": 0,
                "total_count": len(test_cases),
                "execution_ms": elapsed_ms,
                "error": stderr_msg,
                "test_results": [],
            }

        try:
            output_data = json.loads(proc.stdout.strip().splitlines()[-1])
        except json.JSONDecodeError:
            return {
                "challenge_id": challenge_id,
                "title": challenge["title"],
                "status": "Output Error",
                "score": 0,
                "passed_count": 0,
                "total_count": len(test_cases),
                "execution_ms": elapsed_ms,
                "error": "Your code printed unexpected output that interfered with test evaluation. Avoid extra print() calls or return the result directly.",
                "test_results": [],
            }

        if "fatal_error" in output_data:
            return {
                "challenge_id": challenge_id,
                "title": challenge["title"],
                "status": "Runtime Error",
                "score": 0,
                "passed_count": 0,
                "total_count": len(test_cases),
                "execution_ms": elapsed_ms,
                "error": output_data["fatal_error"],
                "test_results": [],
            }

        test_results = output_data.get("results", [])
        passed_count = sum(1 for r in test_results if r.get("passed"))
        total_count = len(test_results)
        score = round((passed_count / total_count) * 100) if total_count else 0

        if passed_count == total_count and total_count > 0:
            status = "Accepted"
        elif passed_count > 0:
            status = "Partial"
        else:
            status = "Wrong Answer"

        return {
            "challenge_id": challenge_id,
            "title": challenge["title"],
            "status": status,
            "score": score,
            "passed_count": passed_count,
            "total_count": total_count,
            "execution_ms": elapsed_ms,
            "error": None,
            "test_results": test_results,
        }
