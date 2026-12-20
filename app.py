import json
from pathlib import Path

import joblib
import pandas as pd
from flask import Flask, jsonify, render_template, request, send_from_directory

from train import STATS, features

ROOT = Path(__file__).resolve().parent
metrics = json.loads((ROOT / "artifacts/metrics.json").read_text(encoding="utf-8"))
roster_path = ROOT / "static/roster.json"
roster_count = len(json.loads(roster_path.read_text(encoding="utf-8"))) if roster_path.exists() else 0
model = joblib.load(ROOT / "artifacts/model.joblib")
app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 8192


@app.context_processor
def shared_context():
    return {"metrics": metrics, "winning": metrics["models"][metrics["winner"]], "roster_count": roster_count}


@app.get("/")
def demo():
    return render_template("demo.html", stats=STATS)


@app.get("/comparison")
def comparison():
    return render_template("comparison.html")


@app.get("/suitability")
def suitability():
    return render_template("suitability.html")


@app.get("/report.pdf")
def report():
    return send_from_directory(ROOT, "report.pdf")


@app.errorhandler(404)
def not_found(_error):
    if request.path.startswith("/api/"):
        return jsonify(error="Not found."), 404
    return render_template("404.html"), 404


@app.get("/healthz")
def health():
    return {"status": "ok"}


@app.post("/api/predict")
def predict():
    values = request.get_json(silent=True)
    if not isinstance(values, dict) or set(values) != set(STATS):
        return jsonify(error="Send exactly the six base stats."), 400
    for stat in STATS:
        if type(values[stat]) is not int or not 1 <= values[stat] <= 255:
            return jsonify(error=f"{stat} must be a whole number from 1 to 255."), 400
    row = pd.DataFrame([values], columns=list(STATS))
    config = metrics["models"][metrics["winner"]]["config"]
    score = float(model.predict_proba(features(row, config["derived"]))[0, 1])
    return {
        "legendary": score >= config["threshold"],
        "legendary_score": score,
        "threshold": config["threshold"],
        "model": metrics["winner"],
    }
