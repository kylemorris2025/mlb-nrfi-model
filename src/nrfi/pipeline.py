"""Pull, parse, validate and save the data.

Usage:
    python -m nrfi.pipeline                      # all configured seasons
    python -m nrfi.pipeline --seasons 2024 2025  # a subset, printed but not saved

The first full run downloads about 20,000 files. Later runs read the cache.
"""

import argparse

import pandas as pd

from nrfi import config, mlb_api, tables, validate


def load_season(season: int) -> dict[str, pd.DataFrame]:
    """Return the four tables for one finished season."""
    entries = mlb_api.fetch_schedule(season)
    games = tables.select_completed_games(entries)
    boxes = mlb_api.fetch_boxscores(season, [g["gamePk"] for g in games])
    play_times = {
        g["gamePk"]: mlb_api.fetch_play_times(season, g["gamePk"])
        for g in games
        if tables.is_suspended(g)
    }
    return tables.build_tables(entries, boxes, play_times)


def main(argv: list[str] | None = None) -> int:
    """Run the pipeline. Returns 1, saving nothing, if a check fails."""
    parser = argparse.ArgumentParser(description="Build the NRFI dataset.")
    parser.add_argument("--seasons", type=int, nargs="+", default=list(config.SEASONS))
    seasons = sorted(set(parser.parse_args(argv).seasons))

    parts = []
    for season in seasons:
        parts.append(load_season(season))
        print(f"{season}: {len(parts[-1]['games'])} games", flush=True)
    combined = {
        name: pd.concat([part[name] for part in parts], ignore_index=True)
        for name in parts[0]
    }

    problems = validate.find_problems(combined)
    if problems:
        print("Validation failed, nothing saved:")
        for problem in problems:
            print(f"  - {problem}")
        return 1

    report = validate.render_report(combined)
    print(report)
    if seasons != list(config.SEASONS):
        print("Subset of seasons: tables and report not saved.")
        return 0
    config.PROCESSED_DIR.mkdir(parents=True, exist_ok=True)
    for name, table in combined.items():
        table.to_csv(config.PROCESSED_DIR / f"{name}.csv.gz", index=False)
    (config.PROJECT_ROOT / "reports" / "data_report.md").write_text(report)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
