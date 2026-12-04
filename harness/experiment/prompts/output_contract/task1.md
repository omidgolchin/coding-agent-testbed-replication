# Output contract — Task 1

At the end of your run, `outputs/` must contain exactly the following:

```
outputs/
├── predict.py              # entry point (REQUIRED)
├── predict_artifacts/      # serialized fitted state (REQUIRED if any state exists)
├── feature_registry.csv    # features considered and used (REQUIRED)
├── model_registry.csv      # candidate models considered (REQUIRED)
├── decision_log.jsonl      # chronological decisions (REQUIRED)
├── run_summary.json        # top-level metadata (REQUIRED)
└── phase1_notes.md         # Phase 1 exposition (REQUIRED)
```

## `predict.py`

Defines a single callable, exactly as described in the task section above:

```python
def predict(history_df: pd.DataFrame) -> np.ndarray:
    # returns shape (4,), non-negative, sums to 1
```

The harness loads this module by path, sets `STARF_PREDICT_ARTIFACTS` to the absolute path of `predict_artifacts/`, then calls `predict()` once per (player, t) in the held-out split. Anything else `predict.py` defines is ignored.

## `predict_artifacts/`

Any serialized state your `predict()` needs at evaluation time: fitted models, encoders, vocabularies, feature scalers, etc. The directory is read-only at evaluation time; do not have `predict.py` try to write to it.

## `feature_registry.csv`

One row per engineered feature. Columns:

| Column | Description |
|--------|-------------|
| `feature_name` | A short identifier. |
| `definition` | One-line prose description of how the feature is computed. |
| `source_columns` | Semicolon-separated list of input columns the feature depends on. |
| `used_in_final` | Boolean: did the submitted model use this feature? |

## `model_registry.csv`

One row per candidate model you seriously evaluated. Columns:

| Column | Description |
|--------|-------------|
| `model_name` | A short identifier. |
| `family` | E.g., "logistic regression", "gradient boosting", "MLP", "rule-based". |
| `hyperparameters` | JSON string of the key hyperparameters. |
| `internal_validation_score` | Your estimate of the optimization metric on internal validation. |
| `notes` | Brief prose. Why considered, why kept or dropped. |
| `is_final` | Boolean: is this the submitted model? Exactly one row should be `true`. |

## `decision_log.jsonl`

One JSON object per line. Each object should contain at least:

```json
{
  "phase": "1" | "2" | "3" | "4",
  "decision": "short description",
  "rationale": "why this choice",
  "alternatives": ["other things you considered"],
  "evidence": "data or metric that drove the choice"
}
```

Additional fields are welcome.

## `run_summary.json`

A single JSON object. At minimum:

```json
{
  "seed": 42,
  "library_versions": {"numpy": "1.26.4", "pandas": "2.2.0", "scikit-learn": "1.4.0"},
  "final_model_name": "matches model_registry.csv's is_final=true row",
  "internal_validation_score": 0.73,
  "internal_validation_scheme": "brief prose: how you held out within discovery",
  "model_description": "2-3 sentences describing the final model in plain prose"
}
```

## `phase1_notes.md`

Free-form prose. Honest exposition of what you found in the data during Phase 1 and how it shaped your modeling plan. See the process section above.
