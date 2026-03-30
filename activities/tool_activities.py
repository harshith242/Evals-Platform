import json
import os
import subprocess
import sys
import tempfile

import httpx
from temporalio import activity


@activity.defn
async def run_webhook_tool(url: str, args: dict) -> str:
    try:
        async with httpx.AsyncClient(timeout=20.0) as client:
            response = await client.post(url, json=args)
            response.raise_for_status()
            return response.text
    except httpx.TimeoutException:
        return "Tool Execution Error: webhook request timed out"
    except httpx.HTTPError as err:
        return f"Tool Execution Error: webhook call failed ({err})"


@activity.defn
def run_python_tool(code: str, args: dict, requirements: str | None = None) -> str:
    # PoC-only approach; production should use hardened isolation.
    with tempfile.TemporaryDirectory() as temp_dir:
        tool_path = os.path.join(temp_dir, "tool.py")
        args_path = os.path.join(temp_dir, "args.json")
        runner_path = os.path.join(temp_dir, "runner.py")

        with open(tool_path, "w", encoding="utf-8") as handle:
            handle.write(code)
        with open(args_path, "w", encoding="utf-8") as handle:
            json.dump(args, handle)

        runner = (
            "import json\n"
            "import tool\n"
            "with open('args.json', 'r', encoding='utf-8') as f:\n"
            "    payload = json.load(f)\n"
            "print(tool.run(**payload))\n"
        )
        with open(runner_path, "w", encoding="utf-8") as handle:
            handle.write(runner)

        # Decide which python to use — only create a venv if deps are needed
        if requirements:
            venv_dir = os.path.join(temp_dir, ".venv")
            venv_result = subprocess.run(
                [sys.executable, "-m", "venv", venv_dir],
                capture_output=True,
                text=True,
                check=False,
            )
            if venv_result.returncode != 0:
                return f"Tool Execution Error: venv creation failed ({venv_result.stderr.strip()})"

            # Windows uses Scripts/, Unix uses bin/
            venv_python = os.path.join(
                venv_dir,
                "Scripts" if sys.platform == "win32" else "bin",
                "python",
            )

            req_path = os.path.join(temp_dir, "requirements.txt")
            with open(req_path, "w", encoding="utf-8") as handle:
                handle.write(requirements)

            req_result = subprocess.run(
                [venv_python, "-m", "pip", "install", "-r", req_path, "-q"],
                cwd=temp_dir,
                check=False,
                capture_output=True,
                text=True,
            )
            if req_result.returncode != 0:
                return f"Tool Execution Error: dependency install failed ({req_result.stderr.strip()})"
        else:
            # No deps — run directly in worker Python, no venv overhead
            venv_python = sys.executable

        try:
            result = subprocess.run(
                [venv_python, "runner.py"],
                cwd=temp_dir,
                capture_output=True,
                text=True,
                timeout=30,
                check=False,
            )
        except subprocess.TimeoutExpired:
            return "Tool Execution Error: python tool timed out"

        if result.returncode != 0:
            return f"Tool Execution Error: {result.stderr.strip()}"
        return result.stdout.strip()
