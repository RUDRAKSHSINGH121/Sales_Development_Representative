"""Extract one bounded batch of audio features; intended for resumable notebook preparation."""
import argparse
from pathlib import Path

import pandas as pd

from scratch_audio_model import ROOT, extract_features


parser = argparse.ArgumentParser()
parser.add_argument("--split", choices=["train", "test"], required=True)
parser.add_argument("--start", type=int, required=True)
parser.add_argument("--end", type=int, required=True)
parser.add_argument("--output", required=True)
args = parser.parse_args()

frame = pd.read_csv(ROOT / f"{args.split}.csv").iloc[args.start:args.end]
records = []
for _, row in frame.iterrows():
    record = extract_features(ROOT / args.split / row.filename)
    record["filename"] = row.filename
    records.append(record)
pd.DataFrame(records).to_csv(Path(args.output), index=False)
print(f"Wrote {len(records)} {args.split} rows to {args.output}")
