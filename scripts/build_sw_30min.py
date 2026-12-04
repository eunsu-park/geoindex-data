"""Build and query the sw_30min aggregation table.

Aggregates OMNI 1-min and HPo 30-min data (swpy_data, read-only) into 30-minute
cadence, then stores the result in geoindex.sw_30min of the research database.
"""
import argparse
from datetime import datetime
from pathlib import Path
import sys
sys.path.insert(0, str(Path(__file__).parent.parent))

from egghouse.database import PostgresManager
from core import load_config, aggregate_sw_30min, extract_event_data


def build_year(year: int, source_db: dict, research_db: dict) -> int:
    """Build sw_30min data for a single year.

    Deletes existing records for the year, then inserts new aggregated data.

    Args:
        year: Year to process.
        source_db: Source database configuration (swpy_data, read-only).
        research_db: Research database configuration (holds geoindex.sw_30min).

    Returns:
        Number of records inserted.
    """
    start = datetime(year, 1, 1, 0, 0, 0)
    end = datetime(year, 12, 31, 23, 30, 0)

    df = aggregate_sw_30min(start, end, source_db)
    if df.empty:
        return 0

    # The column is timestamptz: write tz-aware UTC so the session time zone cannot shift it.
    df['datetime'] = df['datetime'].dt.tz_localize('UTC')
    records = df.astype(object).where(df.notna(), None).to_dict('records')

    # Delete existing records for this year, then insert
    with PostgresManager(**research_db) as db:
        db.execute(
            "DELETE FROM geoindex.sw_30min WHERE datetime >= %s AND datetime <= %s",
            (df['datetime'].iloc[0], df['datetime'].iloc[-1])
        )
        for i in range(0, len(records), 5000):
            db.insert('sw_30min', records[i:i + 5000], schema='geoindex')
    return len(records)


def build(args, source_db: dict, research_db: dict):
    """Build sw_30min table for year range.

    Args:
        args: Parsed CLI arguments.
        source_db: Source database configuration.
        research_db: Research database configuration.
    """
    print("[Build sw_30min]")
    print(f"Year range: {args.start_year} ~ {args.end_year}")
    print()

    total = 0
    for year in range(args.start_year, args.end_year + 1):
        count = build_year(year, source_db, research_db)
        print(f"  {year}: {count} records")
        total += count

    print(f"\nTotal: {total} records")


def extract(args, db_config: dict):
    """Extract event data from sw_30min table.

    Args:
        args: Parsed CLI arguments.
        db_config: Database configuration.
    """
    T = datetime.strptime(args.time, '%Y-%m-%d %H:%M:%S')
    df = extract_event_data(T, B=args.before, A=args.after, db_config=db_config)

    print(f"[Extract sw_30min]")
    print(f"T = {T}, B = {args.before}, A = {args.after}")
    print(f"Records: {len(df)}")

    if df.empty:
        print("No data found.")
        return

    if args.output:
        df.to_csv(args.output, index=False)
        print(f"Saved to: {args.output}")
    else:
        print(df.to_string(index=False))


def main():
    """Main entry point."""
    parser = argparse.ArgumentParser(description='Build/Query sw_30min table')
    parser.add_argument('--config', type=str,
                        default='configs/sw_30min_config.yaml',
                        help='Config file path')

    subparsers = parser.add_subparsers(dest='command', required=True)

    # Build subcommand
    build_parser = subparsers.add_parser('build', help='Build sw_30min table')
    build_parser.add_argument('--start-year', type=int, default=2010,
                              help='Start year (default: 2010)')
    build_parser.add_argument('--end-year', type=int, default=2025,
                              help='End year (default: 2025)')

    # Extract subcommand
    extract_parser = subparsers.add_parser('extract',
                                           help='Extract event data')
    extract_parser.add_argument('-t', '--time', type=str, required=True,
                                help='Reference time T (YYYY-MM-DD HH:MM:SS)')
    extract_parser.add_argument('-b', '--before', type=int, default=5,
                                help='Days before T (default: 5)')
    extract_parser.add_argument('-a', '--after', type=int, default=3,
                                help='Days after T (default: 3)')
    extract_parser.add_argument('-o', '--output', type=str, default=None,
                                help='Output CSV path (default: print to stdout)')

    args = parser.parse_args()

    config = load_config(args.config)
    if args.command == 'build':
        build(args, config['source_db'], config['research_db'])
    elif args.command == 'extract':
        extract(args, config['research_db'])


if __name__ == '__main__':
    main()
