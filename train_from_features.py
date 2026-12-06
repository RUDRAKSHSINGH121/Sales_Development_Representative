"""Fit several reproducible regressors and save the best acoustic baseline."""
from pathlib import Path
import json

import numpy as np
import pandas as pd
from scipy.stats import pearsonr
from sklearn.ensemble import ExtraTreesRegressor, RandomForestRegressor, HistGradientBoostingRegressor
from sklearn.impute import SimpleImputer
from sklearn.metrics import mean_squared_error
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline

RANDOM_STATE = 42
train = pd.read_csv("Dataset_Final/train.csv")
test = pd.read_csv("Dataset_Final/test.csv")
features_train = pd.concat([pd.read_csv(f"train_features_{i:02d}.csv") for i in range(5)], ignore_index=True)
features_test = pd.concat([pd.read_csv(f"test_features_{i:02d}.csv") for i in range(2)], ignore_index=True)
train = train.merge(features_train, on="filename", validate="one_to_one")
test = test.merge(features_test, on="filename", validate="one_to_one")
columns = [c for c in features_train.columns if c != "filename"]
X, y = train[columns], train.label.astype(float)
X_test = test[columns]
# Keep the split label-balanced while folding the single rare 1.0 observation into
# the adjacent low-score bin (stratified splitting requires >=2 examples/class).
stratify_y = y.where(y.map(y.value_counts()) >= 2, 2.0)
tr, va = train_test_split(np.arange(len(train)), test_size=.20, random_state=RANDOM_STATE, stratify=stratify_y)

models = {
    "Extra Trees": ExtraTreesRegressor(n_estimators=700, min_samples_leaf=3, max_features=.85, random_state=RANDOM_STATE, n_jobs=-1),
    "Random Forest": RandomForestRegressor(n_estimators=700, min_samples_leaf=4, max_features=.8, random_state=RANDOM_STATE, n_jobs=-1),
    "Histogram Gradient Boosting": HistGradientBoostingRegressor(max_iter=300, learning_rate=.04, l2_regularization=1., random_state=RANDOM_STATE),
}
results = {}
fitted = {}
for name, regressor in models.items():
    model = Pipeline([("impute", SimpleImputer(strategy="median")), ("regressor", regressor)])
    model.fit(X.iloc[tr], y.iloc[tr])
    pred = np.clip(model.predict(X.iloc[va]), 0, 5)
    results[name] = {
        "rmse": float(np.sqrt(mean_squared_error(y.iloc[va], pred))),
        "pearson": float(pearsonr(y.iloc[va], pred).statistic),
    }
    fitted[name] = model
print(json.dumps(results, indent=2))
best_name = min(results, key=lambda n: results[n]["rmse"])
best = Pipeline([("impute", SimpleImputer(strategy="median")), ("regressor", models[best_name])])
best.fit(X, y)
train_pred = np.clip(best.predict(X), 0, 5)
test_pred = np.clip(best.predict(X_test), 0, 5)
train_metrics = {
    "selected_model": best_name,
    "holdout_rmse": results[best_name]["rmse"],
    "holdout_pearson": results[best_name]["pearson"],
    "training_rmse": float(np.sqrt(mean_squared_error(y, train_pred))),
    "training_pearson": float(pearsonr(y, train_pred).statistic),
    "n_train": len(train), "n_test": len(test), "n_features": len(columns),
    "model_comparison": results,
}
Path("metrics.json").write_text(json.dumps(train_metrics, indent=2))
pd.DataFrame({"filename": test.filename, "label": test_pred}).to_csv("submission.csv", index=False)
train[columns].to_csv("acoustic_features_train.csv", index=False)
test[columns].to_csv("acoustic_features_test.csv", index=False)
print(json.dumps(train_metrics, indent=2))
