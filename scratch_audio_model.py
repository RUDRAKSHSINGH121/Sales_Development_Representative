"""Train a reproducible acoustic baseline for the grammar-scoring dataset."""
from pathlib import Path
import json
import warnings

import numpy as np
import pandas as pd
import soundfile as sf
from scipy.stats import kurtosis, skew, pearsonr
from sklearn.ensemble import ExtraTreesRegressor, HistGradientBoostingRegressor, VotingRegressor
from sklearn.impute import SimpleImputer
from sklearn.metrics import mean_squared_error
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler

warnings.filterwarnings("ignore", category=RuntimeWarning)

ROOT = Path("Dataset_Final")
RANDOM_STATE = 42


def safe_stat(values, fn):
    values = np.asarray(values, dtype=np.float64)
    values = values[np.isfinite(values)]
    return float(fn(values)) if len(values) else 0.0


def add_distribution(features, prefix, values):
    values = np.asarray(values, dtype=np.float64)
    values = values[np.isfinite(values)]
    if len(values) == 0:
        values = np.zeros(1)
    features.update({
        f"{prefix}_mean": float(np.mean(values)),
        f"{prefix}_std": float(np.std(values)),
        f"{prefix}_p10": float(np.percentile(values, 10)),
        f"{prefix}_p50": float(np.percentile(values, 50)),
        f"{prefix}_p90": float(np.percentile(values, 90)),
    })


def extract_features(path: Path) -> dict:
    """Derive lightweight, interpretable acoustic/prosodic descriptors from a WAV."""
    signal, sample_rate = sf.read(path, dtype="float32", always_2d=False)
    if signal.ndim > 1:
        signal = signal.mean(axis=1)
    signal = np.nan_to_num(signal.astype(np.float64))
    duration = len(signal) / sample_rate
    features = {"duration_s": duration, "sample_rate": sample_rate}
    add_distribution(features, "amplitude", np.abs(signal))
    features["amplitude_skew"] = safe_stat(signal, skew)
    features["amplitude_kurtosis"] = safe_stat(signal, kurtosis)

    # 25 ms analysis frames; this captures speech rate, pauses and energy variation.
    frame_size = max(1, int(0.025 * sample_rate))
    hop = max(1, int(0.010 * sample_rate))
    starts = np.arange(0, max(1, len(signal) - frame_size + 1), hop)
    frames = signal[starts[:, None] + np.arange(frame_size)]
    rms = np.sqrt(np.mean(frames ** 2, axis=1) + 1e-12)
    zcr = np.mean(np.abs(np.diff(np.signbit(frames), axis=1)), axis=1)
    add_distribution(features, "rms", rms)
    add_distribution(features, "zcr", zcr)
    energy_threshold = max(np.percentile(rms, 20), 0.005)
    speech = rms > energy_threshold
    features["speech_fraction"] = float(np.mean(speech))
    changes = np.diff(np.r_[False, speech, False].astype(np.int8))
    run_starts, run_ends = np.where(changes == 1)[0], np.where(changes == -1)[0]
    speech_runs = (run_ends - run_starts) * hop / sample_rate
    pause = ~speech
    pchanges = np.diff(np.r_[False, pause, False].astype(np.int8))
    pstarts, pends = np.where(pchanges == 1)[0], np.where(pchanges == -1)[0]
    pause_runs = (pends - pstarts) * hop / sample_rate
    features["speech_run_count"] = len(speech_runs)
    features["mean_speech_run_s"] = safe_stat(speech_runs, np.mean)
    features["pause_count"] = len(pause_runs)
    features["mean_pause_s"] = safe_stat(pause_runs, np.mean)
    features["long_pause_fraction"] = float(np.mean(pause_runs >= 0.40)) if len(pause_runs) else 0.0

    # Spectral summaries over 160 evenly-spaced frames (fast enough for CPU-only runs).
    spectral_size = min(max(256, int(0.040 * sample_rate)), len(signal))
    spectral_starts = np.linspace(0, max(0, len(signal) - spectral_size), num=min(160, max(1, len(signal) // spectral_size)), dtype=int)
    window = np.hanning(spectral_size)
    freq = np.fft.rfftfreq(spectral_size, d=1 / sample_rate)
    centroids, bandwidths, rolloffs, flatnesses, entropies = [], [], [], [], []
    for start in spectral_starts:
        spectrum = np.abs(np.fft.rfft(signal[start:start + spectral_size] * window)) + 1e-12
        mass = spectrum / spectrum.sum()
        centroid = np.sum(freq * mass)
        centroids.append(centroid)
        bandwidths.append(np.sqrt(np.sum(((freq - centroid) ** 2) * mass)))
        rolloffs.append(freq[np.searchsorted(np.cumsum(mass), 0.85)])
        flatnesses.append(np.exp(np.mean(np.log(spectrum))) / np.mean(spectrum))
        entropies.append(-np.sum(mass * np.log(mass)) / np.log(len(mass)))
    for name, values in [("centroid_hz", centroids), ("bandwidth_hz", bandwidths),
                         ("rolloff_hz", rolloffs), ("flatness", flatnesses), ("spectral_entropy", entropies)]:
        add_distribution(features, name, values)
    return features


def make_feature_matrix(frame: pd.DataFrame, split: str) -> pd.DataFrame:
    rows = []
    for idx, name in enumerate(frame["filename"], 1):
        rows.append(extract_features(ROOT / split / name))
        if idx % 100 == 0 or idx == len(frame):
            print(f"{split}: extracted {idx}/{len(frame)} clips")
    return pd.DataFrame(rows).replace([np.inf, -np.inf], np.nan)


def main():
    train = pd.read_csv(ROOT / "train.csv")
    test = pd.read_csv(ROOT / "test.csv")
    X = make_feature_matrix(train, "train")
    X_test = make_feature_matrix(test, "test")
    y = train["label"].astype(float)
    train_idx, valid_idx = train_test_split(
        np.arange(len(train)), test_size=0.20, random_state=RANDOM_STATE, stratify=y
    )
    model = Pipeline([
        ("imputer", SimpleImputer(strategy="median")),
        ("model", ExtraTreesRegressor(
            n_estimators=500, min_samples_leaf=3, max_features=0.85,
            random_state=RANDOM_STATE, n_jobs=-1
        )),
    ])
    model.fit(X.iloc[train_idx], y.iloc[train_idx])
    valid_pred = np.clip(model.predict(X.iloc[valid_idx]), 0, 5)
    valid_rmse = float(np.sqrt(mean_squared_error(y.iloc[valid_idx], valid_pred)))
    valid_pearson = float(pearsonr(y.iloc[valid_idx], valid_pred).statistic)
    model.fit(X, y)
    train_pred = np.clip(model.predict(X), 0, 5)
    train_rmse = float(np.sqrt(mean_squared_error(y, train_pred)))
    train_pearson = float(pearsonr(y, train_pred).statistic)
    test_pred = np.clip(model.predict(X_test), 0, 5)
    pd.DataFrame({"filename": test.filename, "label": test_pred}).to_csv("submission.csv", index=False)
    pd.concat([train.assign(split="train"), test.assign(split="test")], ignore_index=True).head()
    X.to_csv("acoustic_features_train.csv", index=False)
    X_test.to_csv("acoustic_features_test.csv", index=False)
    metrics = {
        "validation_rmse": valid_rmse, "validation_pearson": valid_pearson,
        "training_rmse": train_rmse, "training_pearson": train_pearson,
        "n_train": len(train), "n_test": len(test), "n_features": X.shape[1],
    }
    Path("metrics.json").write_text(json.dumps(metrics, indent=2))
    print(json.dumps(metrics, indent=2))


if __name__ == "__main__":
    main()
