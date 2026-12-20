# PokeStat · Pokémon Stat Lab

**Can six base stats tell you whether a Pokémon is Legendary?** PokeStat is a Flask web app that answers that question with a Gradient Boosting classifier, and shows the evidence for choosing it over a Decision Tree and Bagging.

[Live PokeStat website](https://pokemon-legendary-lab.onrender.com) · [Project report](report.pdf) · [Training metrics](artifacts/metrics.json) · [Experiment log](artifacts/experiment_log.json)

## At a glance

| | |
| --- | --- |
| **Task** | Binary classification: Legendary vs. not, from HP, Attack, Defense, Sp. Atk, Sp. Def, Speed |
| **Selected model** | Gradient Boosting, 80 trees, depth 2, learning rate 0.1, 4 derived features, threshold **0.20** |
| **Selection metric** | Legendary-class F1 under nested, Pokédex-grouped cross-validation |
| **Holdout result** | 13 of 13 Legendaries found, 7 false positives among 147 non-Legendaries (F1 0.788) |
| **Data** | 800 forms, 65 Legendary (8.1%), Generations I–VI |
| **Stack** | Python 3.12, Flask, scikit-learn, gunicorn, Render |

## What the app does

- **Predict.** Enter custom stats, or pick from a searchable Pokédex of 1,238 forms (Gen I–IX, including Megas and regional forms). Search by name, `#number`, or type; filter by generation; step through with ◀ ▶ or the `[` `]` keys. Predictions update as you select a Pokémon or edit a stat.
- **Compare models.** Grouped validation F1, holdout scores, and the selected model's confusion matrix.
- **Review suitability.** Why this model was selected, which inputs it uses, and how the 0.20 threshold behaves.
- **Track progress.** A Pokédex counter records how many distinct forms you have scanned (kept in your browser's `localStorage`, never sent to the server).
- **Hidden extras.** There are a few easter eggs. Poke around, or try the Konami code.

**About the roster.** The 800 forms in the training catalog use the exact stats the model was trained on and show their dataset label beside the prediction. Newer Pokémon (Gen VII–IX) are marked "New to the model", with their official Legendary/Mythical status shown for comparison only. The model was trained on Generations I–VI, so the wider roster is for exploration and is **not** an evaluation of the model on later generations.

## Model results

| Model | Grouped CV F1 (mean ± SD) | Holdout F1 | Precision | Recall | Accuracy |
| --- | ---: | ---: | ---: | ---: | ---: |
| Original Decision Tree | 0.592 ± 0.119 | 0.538 | 0.538 | 0.538 | 92.50% |
| Majority baseline | 0.000 ± 0.000 | 0.000 | 0.000 | 0.000 | 91.88% |
| Decision Tree (tuned) | 0.707 ± 0.126 | 0.722 | 0.565 | 1.000 | 93.75% |
| Bagging (tuned) | 0.718 ± 0.104 | 0.722 | 0.565 | 1.000 | 93.75% |
| **Gradient Boosting (selected)** | **0.759 ± 0.087** | **0.788** | **0.650** | **1.000** | **95.63%** |

F1, precision, and recall are for the Legendary class. Validation F1 is a nested estimate over five outer folds of the 640-row training pool, so it includes the cost of tuning. Holdout figures come from 160 rows containing 13 Legendaries.

**Why accuracy alone misleads.** Always answering "not Legendary" scores 91.88% accuracy. That is why the project selects on Legendary-class F1 and reports recall next to it.

### Confusion matrix (holdout, threshold 0.20)

| | Predicted non-Legendary | Predicted Legendary |
| --- | ---: | ---: |
| **Actual non-Legendary** | 140 | 7 |
| **Actual Legendary** | 0 | 13 |

The low threshold deliberately trades extra false alarms for full recall. If false alarms are costlier than misses for your use, raise the threshold in the trained configuration.

### How confident should you be?

- **The lead is suggestive, not decisive.** Gradient Boosting leads Bagging by 0.041 F1, which is less than half its own fold-to-fold SD.
- **Small counts.** With 13 holdout Legendaries, recall of 13/13 has a 95% interval of roughly 0.75–1.00, and one false positive moves precision by about three points.
- **Optimism.** The holdout was seen during earlier work, so the more conservative nested estimates (0.739–0.744 F1) are a better guide to true performance than 0.788.
- **Robustness check.** A 90-configuration expanded search (`run_experiments.py`) found a Gradient Boosting challenger at 0.744 ± 0.073 F1. It was 0.015 below the incumbent and ahead in only 1 of 5 folds, so the original model was kept.

## Method

1. **Inputs:** only the six base stats. Name, Pokédex number, generation, and type are excluded so the model cannot memorise individual Pokémon or rely on release-date labels. The Pokédex number is used only to group splits.
2. **Grouped splitting:** `StratifiedGroupKFold` keeps all forms of a Pokédex number (for example Mega evolutions) on the same side of every split, so near-duplicates never leak between training and validation.
3. **Nested validation:** inner folds choose the configuration and threshold; outer folds score the result once.
4. **Search space:** raw vs. derived features, plain / balanced-weight / interpolated-oversampling fitting, duplicate cleaning, and thresholds 0.2–0.7.
5. **Derived features:** `stat_total`, `offense` (max of Attack and Sp. Atk), `bulk` (HP × mean of Defense and Sp. Def), `stat_spread` (max − min).

The full write-up, including per-model rationale and limitations, is in [report.pdf](report.pdf).

## Known limitations

- Results are **in-distribution** (Generations I–VI). No claim is made about Generation VII or later.
- Labels are partly lore: Mew and Celebi share identical stats but not identical status, so some cases cannot be separated by stats alone.
- Several changes were tuned together, so the gain over the original tree is attributed to the combined configuration, not to any single intervention.
- `legendary_score` is an **uncalibrated** model score, not a probability.

## Run locally

Requires Python 3.12. The repository includes the fitted model (`artifacts/model.joblib`) and roster, so no training is needed.

**Windows (PowerShell)**

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m flask --app app run
```

**macOS / Linux**

```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
flask --app app run
```

Open <http://127.0.0.1:5000>. Check that `/healthz` returns `{"status":"ok"}` and `/report.pdf` serves the report.

## Deploy to Render

1. Push the project to GitHub with `render.yaml` at the repository root.
2. In Render, choose **New → Blueprint**, connect the repo and branch, and apply it.
3. The blueprint installs `requirements.txt`, starts `gunicorn --bind 0.0.0.0:$PORT app:app`, and uses `/healthz` as the health check.
4. Once live, run a sample prediction, open `/report.pdf`, and paste the URL at the top of this README.

The free plan spins down when idle, so the first request after a pause can be slow.

## Prediction API

`POST /api/predict` with `Content-Type: application/json` and **exactly** the six keys below, each a whole number from 1 to 255.

```bash
curl -X POST http://127.0.0.1:5000/api/predict \
  -H "Content-Type: application/json" \
  -d '{"HP": 45, "Attack": 49, "Defense": 49, "Sp. Atk": 65, "Sp. Def": 65, "Speed": 45}'
```

```json
{
  "legendary": false,
  "legendary_score": 0.0123,
  "threshold": 0.2,
  "model": "Gradient Boosting"
}
```

`legendary` is `true` when `legendary_score >= threshold`. Missing or extra keys, non-integers (including floats and booleans), out-of-range values, and bodies over 8 KB return HTTP `400` with `{"error": "..."}`.

## Reproduce the training

The Kaggle CSV is not bundled. Download [Pokémon with stats](https://www.kaggle.com/datasets/abcsds/pokemon) and run:

```bash
python train.py path/to/Pokemon.csv        # nested CV, refits, writes artifacts/model.joblib and metrics.json
python run_experiments.py                  # expanded 90-configuration search, writes artifacts/experiment_log.json
python build_roster.py path/to/pokeapi_csv # rebuilds static/roster.json
```

`build_roster.py` expects the PokéAPI files `pokemon`, `pokemon_stats`, `pokemon_types`, `types`, and `pokemon_species` from [`PokeAPI/pokeapi/data/v2/csv`](https://github.com/PokeAPI/pokeapi/tree/master/data/v2/csv). Training is seeded (`SEED = 42`); use the pinned versions in `requirements.txt` to reproduce the saved model.

## Project structure

| Path | Purpose |
| --- | --- |
| [`app.py`](app.py) | Flask routes, validation, and model inference |
| [`templates/`](templates/), [`static/`](static/) | Pages, client scripts, and `roster.json` |
| [`train.py`](train.py) | Feature engineering, nested grouped CV, model export |
| [`run_experiments.py`](run_experiments.py) | Expanded search and robustness check |
| [`build_roster.py`](build_roster.py) | Roster generation from the catalog and PokéAPI CSVs |
| [`artifacts/`](artifacts/) | Fitted model, metrics, experiment log, Pokémon catalog |
| [`report.pdf`](report.pdf) | Dataset, methodology, results, and limitations |
| [`render.yaml`](render.yaml) | Render deployment blueprint |

## Data and credits

- **Training data:** [Pokémon with stats](https://www.kaggle.com/datasets/abcsds/pokemon) by abcsds, found via [Aashir Gurung's Legendary Pokémon notebook](https://www.kaggle.com/code/aashirgurung/legendary-pokemon).
- **Roster metadata and sprites:** [PokéAPI CSV data](https://github.com/PokeAPI/pokeapi/tree/master/data/v2/csv) and [PokéAPI sprites](https://github.com/PokeAPI/sprites).
- Pokémon and its characters are trademarks of Nintendo, Game Freak, and The Pokémon Company. This is an unofficial educational project.
