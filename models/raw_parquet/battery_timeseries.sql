{{
    config(
        materialized='external',
        location=env_var('DATA_LAKE_ROOT', '../data_lake') ~ '/raw_parquet/battery_lfp/battery_timeseries.parquet',
        format='parquet',
        options={
            'compression': 'zstd',
            'row_group_size': 250000,
            'compression_level': 22,
            'parquet_version': 'v2'
        }
    )
}}

with battery_map as (
    select
        battery_id,
        experiment_id as source_battery_id
    from {{ source('lfp_raw', 'manifest') }}
),

typed as (
    select
        regexp_extract(filename, '([^/]+)_timeseries\.csv$', 1) as source_battery_id,
        regexp_extract(filename, '([^/]+)$', 1) as source_file,
        Date_Time::timestamp as date_time,
        "Test_Time (s)"::double as test_time_s,
        Cycle_Index::bigint as cycle_index,
        "Current (A)"::double as current_a,
        "Voltage (V)"::double as voltage_v,
        "Charge_Capacity (Ah)"::double as charge_capacity_ah,
        "Discharge_Capacity (Ah)"::double as discharge_capacity_ah,
        "Charge_Energy (Wh)"::double as charge_energy_wh,
        "Discharge_Energy (Wh)"::double as discharge_energy_wh,
        try_cast("Environment_Temperature (C)" as double) as environment_temperature_c,
        try_cast("Cell_Temperature (C)" as double) as cell_temperature_c
    from {{ source('lfp_raw', 'timeseries') }}
),

mapped as (
    select
        battery_map.battery_id,
        typed.*
    from typed
    left join battery_map using (source_battery_id)
),

numbered as (
    select
        *,
        row_number() over (
            partition by source_file
            order by
                date_time,
                test_time_s,
                cycle_index,
                current_a,
                voltage_v,
                charge_capacity_ah,
                discharge_capacity_ah,
                charge_energy_wh,
                discharge_energy_wh,
                environment_temperature_c,
                cell_temperature_c
        ) as source_row_number
    from mapped
)

select
    battery_id,
    source_battery_id,
    source_file,
    source_row_number,
    date_time,
    test_time_s,
    cycle_index,
    current_a,
    voltage_v,
    charge_capacity_ah,
    discharge_capacity_ah,
    charge_energy_wh,
    discharge_energy_wh,
    environment_temperature_c,
    cell_temperature_c
from numbered
order by battery_id, cycle_index, date_time, test_time_s, source_row_number
