{{
    config(
        materialized='external',
        location=env_var('DATA_LAKE_ROOT', '../data_lake') ~ '/raw_parquet/battery_lfp/battery_cycles.parquet',
        format='parquet',
        options={
            'compression': 'zstd',
            'row_group_size': 100000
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
        regexp_extract(filename, '([^/]+)_cycle_data\.csv$', 1) as source_battery_id,
        regexp_extract(filename, '([^/]+)$', 1) as source_file,
        Cycle_Index::bigint as cycle_index,
        Start_Time::timestamp as start_time,
        End_Time::timestamp as end_time,
        "Test_Time (s)"::double as test_time_s,
        "Min_Current (A)"::double as min_current_a,
        "Max_Current (A)"::double as max_current_a,
        "Min_Voltage (V)"::double as min_voltage_v,
        "Max_Voltage (V)"::double as max_voltage_v,
        "Charge_Capacity (Ah)"::double as charge_capacity_ah,
        "Discharge_Capacity (Ah)"::double as discharge_capacity_ah,
        "Charge_Energy (Wh)"::double as charge_energy_wh,
        "Discharge_Energy (Wh)"::double as discharge_energy_wh
    from {{ source('lfp_raw', 'cycles') }}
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
                cycle_index,
                start_time,
                end_time,
                test_time_s,
                min_current_a,
                max_current_a,
                min_voltage_v,
                max_voltage_v,
                charge_capacity_ah,
                discharge_capacity_ah,
                charge_energy_wh,
                discharge_energy_wh
        ) as source_row_number
    from mapped
)

select
    battery_id,
    source_battery_id,
    source_file,
    source_row_number,
    cycle_index,
    start_time,
    end_time,
    test_time_s,
    min_current_a,
    max_current_a,
    min_voltage_v,
    max_voltage_v,
    charge_capacity_ah,
    discharge_capacity_ah,
    charge_energy_wh,
    discharge_energy_wh
from numbered
order by battery_id, cycle_index, start_time, source_row_number
