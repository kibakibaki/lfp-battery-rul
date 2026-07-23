"""Import SNL LFP data from the Data Lake into a local DuckDB database."""

from __future__ import annotations

import argparse
import os
from pathlib import Path

import duckdb


PROJECT_DIR = Path(__file__).resolve().parents[1]
DEFAULT_DATA_LAKE = Path(
    os.environ.get("DATA_LAKE_ROOT", str(PROJECT_DIR.parent / "data_lake"))
).expanduser()
DEFAULT_DATA_DIR = DEFAULT_DATA_LAKE / "raw" / "battery_lfp"
DEFAULT_MANIFEST = DEFAULT_DATA_LAKE / "metadata" / "battery_lfp" / "manifest.csv"
DEFAULT_DATABASE = PROJECT_DIR / "target" / "legacy_lfp_battery.duckdb"


def sql_path(path: Path) -> str:
    """Return a path safely quoted for a DuckDB SQL string literal."""
    return str(path.resolve()).replace("'", "''")


def import_data(data_dir: Path, manifest: Path, database: Path) -> None:
    cycle_files = sorted(data_dir.glob("*_cycle_data.csv"))
    timeseries_files = sorted(data_dir.glob("*_timeseries.csv"))

    if len(cycle_files) != 30 or len(timeseries_files) != 30:
        raise RuntimeError(
            "Expected 30 cycle files and 30 timeseries files, found "
            f"{len(cycle_files)} and {len(timeseries_files)}."
        )
    if not manifest.is_file():
        raise FileNotFoundError(f"Manifest not found: {manifest}")

    database.parent.mkdir(parents=True, exist_ok=True)
    temporary_database = database.with_suffix(database.suffix + ".tmp")
    temporary_database.unlink(missing_ok=True)

    connection = duckdb.connect(str(temporary_database))
    try:
        connection.execute("CREATE SCHEMA raw")

        connection.execute(
            f"""
            CREATE TABLE raw.battery_metadata AS
            SELECT
                battery_id,
                experiment_id AS source_battery_id,
                experiment_id,
                'SNL'::VARCHAR AS data_source,
                '18650'::VARCHAR AS form_factor,
                'LFP'::VARCHAR AS chemistry,
                temperature_c::SMALLINT AS temperature_c,
                soc_min::SMALLINT AS soc_min,
                soc_max::SMALLINT AS soc_max,
                charge_c_rate::DOUBLE AS charge_c_rate,
                discharge_c_rate::DOUBLE AS discharge_c_rate,
                sample,
                cycle_file,
                timeseries_file
            FROM read_csv('{sql_path(manifest)}', header = true)
            """
        )

        connection.execute(
            f"""
            CREATE TABLE raw.battery_cycles AS
            WITH battery_map AS (
                SELECT battery_id, experiment_id AS source_battery_id
                FROM read_csv('{sql_path(manifest)}', header = true)
            ),
            typed AS (
                SELECT
                    regexp_extract(
                        filename,
                        '([^/]+)_cycle_data\\.csv$',
                        1
                    ) AS source_battery_id,
                    Cycle_Index::BIGINT AS cycle_index,
                    Start_Time::TIMESTAMP AS start_time,
                    End_Time::TIMESTAMP AS end_time,
                    "Test_Time (s)"::DOUBLE AS test_time_s,
                    "Min_Current (A)"::DOUBLE AS min_current_a,
                    "Max_Current (A)"::DOUBLE AS max_current_a,
                    "Min_Voltage (V)"::DOUBLE AS min_voltage_v,
                    "Max_Voltage (V)"::DOUBLE AS max_voltage_v,
                    "Charge_Capacity (Ah)"::DOUBLE AS charge_capacity_ah,
                    "Discharge_Capacity (Ah)"::DOUBLE AS discharge_capacity_ah,
                    "Charge_Energy (Wh)"::DOUBLE AS charge_energy_wh,
                    "Discharge_Energy (Wh)"::DOUBLE AS discharge_energy_wh,
                    parse_filename(filename) AS source_file
                FROM read_csv(
                    '{sql_path(data_dir / "*_cycle_data.csv")}',
                    header = true,
                    union_by_name = true,
                    filename = true
                )
            )
            SELECT
                battery_map.battery_id,
                typed.*
            FROM typed
            LEFT JOIN battery_map USING (source_battery_id)
            """
        )

        connection.execute(
            f"""
            CREATE TABLE raw.battery_timeseries AS
            WITH battery_map AS (
                SELECT battery_id, experiment_id AS source_battery_id
                FROM read_csv('{sql_path(manifest)}', header = true)
            ),
            typed AS (
                SELECT
                    regexp_extract(
                        filename,
                        '([^/]+)_timeseries\\.csv$',
                        1
                    ) AS source_battery_id,
                    Date_Time::TIMESTAMP AS date_time,
                    "Test_Time (s)"::DOUBLE AS test_time_s,
                    Cycle_Index::BIGINT AS cycle_index,
                    "Current (A)"::DOUBLE AS current_a,
                    "Voltage (V)"::DOUBLE AS voltage_v,
                    "Charge_Capacity (Ah)"::DOUBLE AS charge_capacity_ah,
                    "Discharge_Capacity (Ah)"::DOUBLE AS discharge_capacity_ah,
                    "Charge_Energy (Wh)"::DOUBLE AS charge_energy_wh,
                    "Discharge_Energy (Wh)"::DOUBLE AS discharge_energy_wh,
                    "Environment_Temperature (C)"::DOUBLE
                        AS environment_temperature_c,
                    "Cell_Temperature (C)"::DOUBLE AS cell_temperature_c,
                    parse_filename(filename) AS source_file
                FROM read_csv(
                    '{sql_path(data_dir / "*_timeseries.csv")}',
                    header = true,
                    union_by_name = true,
                    filename = true
                )
            )
            SELECT
                battery_map.battery_id,
                typed.*
            FROM typed
            LEFT JOIN battery_map USING (source_battery_id)
            """
        )

        connection.execute(
            "CREATE INDEX idx_cycles_battery_cycle "
            "ON raw.battery_cycles (battery_id, cycle_index)"
        )
        connection.execute(
            "CREATE INDEX idx_timeseries_battery_cycle "
            "ON raw.battery_timeseries (battery_id, cycle_index)"
        )

        connection.execute(
            """
            CREATE VIEW battery_import_summary AS
            SELECT
                m.battery_id,
                m.temperature_c,
                m.soc_min,
                m.soc_max,
                m.charge_c_rate,
                m.discharge_c_rate,
                count(DISTINCT c.cycle_index) AS cycle_count,
                count(*) AS cycle_rows,
                min(c.start_time) AS first_cycle_time,
                max(c.end_time) AS last_cycle_time
            FROM raw.battery_metadata AS m
            LEFT JOIN raw.battery_cycles AS c USING (battery_id)
            GROUP BY ALL
            ORDER BY battery_id
            """
        )

        connection.execute("CHECKPOINT")
    except Exception:
        connection.close()
        temporary_database.unlink(missing_ok=True)
        raise
    else:
        connection.close()
        os.replace(temporary_database, database)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=DEFAULT_DATA_DIR)
    parser.add_argument("--manifest", type=Path, default=DEFAULT_MANIFEST)
    parser.add_argument("--database", type=Path, default=DEFAULT_DATABASE)
    args = parser.parse_args()

    import_data(args.data_dir, args.manifest, args.database)
    print(f"Created DuckDB database: {args.database.resolve()}")


if __name__ == "__main__":
    main()
