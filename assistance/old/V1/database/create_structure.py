import os
from pathlib import Path

def create_structure(base_path: str):
    """Create the folder structure inside the database folder"""
    base = Path(base_path)
    structure = [
        # RAW — immutable source data
        "raw",
        "raw/parquet",
        "raw/parquet/forex",
        "raw/parquet/crypto",
        "raw/parquet/stocks",
        "raw/parquet/indices",
        "raw/parquet/energies",
        "raw/backup",
        "raw/archive",
        "raw/rejected",

        # PROCESSED — cleaned + aligned candles
        "processed",
        "processed/normalized",
        "processed/resampled",
        "processed/corrected",

        # FEATURES — ML / indicator output
        "features",
        "features/technical",
        "features/volatility",
        "features/ml_ready",

        # CACHE — fast access layer
        "cache",
        "cache/live",

        # SIGNALS — strategy outputs
        "signals",

        # TRADES — execution history
        "trades",

        # ANALYTICS — dashboards, reports
        "analytics",

        # BACKTESTS — strategy simulation results
        "backtests",

        # METADATA — symbol info, broker info
        "metadata",

        # LOGS — system logs
        "logs",

        # NEWS — external macro / events
        "news",
    ]
    for folder in structure:
        full_path = base / folder
        full_path.mkdir(parents=True, exist_ok=True)
        print(f"✅ Created: {folder}")


if __name__ == "__main__":
    project_path = r"D:\Projects\Trading Bot\database"
    print("🚀 Creating folder structure inside database folder...\n")
    create_structure(project_path)
    print("\n🎉 Folder structure created successfully!")
