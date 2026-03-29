#!/usr/bin/env python3
"""Simple Flask web UI for gpt-does-stuff."""

import os
import glob
import subprocess
import threading
from flask import Flask, render_template, request, jsonify

app = Flask(__name__, template_folder="templates", static_folder="static")

# Store running tasks: {task_id: {"status": ..., "output": ..., "model": ..., "goal": ...}}
tasks = {}
task_counter = 0
task_lock = threading.Lock()


@app.route("/")
def index():
    """Main page with form and past runs."""
    runs = []
    for path in sorted(glob.glob("runs/*.md"), reverse=True):
        filename = os.path.basename(path)
        name = filename.replace(".md", "").replace("_", " ")
        with open(path, "r") as f:
            content = f.read()
        runs.append({"filename": filename, "name": name, "content": content})
    return render_template("index.html", runs=runs)


@app.route("/run", methods=["POST"])
def run_agent():
    """Start an agent run in the background."""
    global task_counter
    model = request.form.get("model", "gpt-3.5-turbo")
    goal = request.form.get("goal", "").strip()
    if not goal:
        return jsonify({"error": "Goal is required"}), 400

    with task_lock:
        task_counter += 1
        task_id = task_counter
        tasks[task_id] = {
            "status": "running",
            "output": "",
            "model": model,
            "goal": goal,
        }

    def run_in_background(tid):
        try:
            proc = subprocess.Popen(
                ["python3", "agent.py", model, goal],
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
            )
            output_lines = []
            for line in proc.stdout:
                output_lines.append(line)
                with task_lock:
                    tasks[tid]["output"] = "".join(output_lines)
            proc.wait()
            with task_lock:
                tasks[tid]["status"] = "done" if proc.returncode == 0 else "error"
        except Exception as e:
            with task_lock:
                tasks[tid]["status"] = "error"
                tasks[tid]["output"] += f"\n\nError: {e}"

    thread = threading.Thread(target=run_in_background, args=(task_id,), daemon=True)
    thread.start()
    return jsonify({"task_id": task_id})


@app.route("/status/<int:task_id>")
def task_status(task_id):
    """Poll task status."""
    task = tasks.get(task_id)
    if not task:
        return jsonify({"error": "Task not found"}), 404
    return jsonify(task)


@app.route("/runs/<filename>")
def view_run(filename):
    """View a specific run's markdown content."""
    path = os.path.join("runs", os.path.basename(filename))
    if not os.path.exists(path):
        return "Not found", 404
    with open(path, "r") as f:
        content = f.read()
    return render_template("run.html", filename=filename, content=content)


if __name__ == "__main__":
    os.makedirs("runs", exist_ok=True)
    os.makedirs("templates", exist_ok=True)
    os.makedirs("static", exist_ok=True)
    app.run(host="0.0.0.0", port=5000, debug=True)
