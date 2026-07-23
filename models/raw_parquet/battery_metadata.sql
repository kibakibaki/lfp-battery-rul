{{
    config(
        materialized='external',
        location=env_var('DATA_LAKE_ROOT', '../data_lake') ~ '/raw_parquet/battery_lfp/battery_metadata.parquet',
        format='parquet',
        options={
            'compression': 'zstd'
        }
    )
}}

select
    battery_id,
    experiment_id as source_battery_id,
    experiment_id,
    'SNL'::varchar as data_source,
    '18650'::varchar as form_factor,
    'LFP'::varchar as chemistry,
    temperature_c::smallint as temperature_c,
    soc_min::smallint as soc_min,
    soc_max::smallint as soc_max,
    charge_c_rate::double as charge_c_rate,
    discharge_c_rate::double as discharge_c_rate,
    sample::varchar as sample,
    cycle_file::varchar as cycle_file,
    timeseries_file::varchar as timeseries_file
from {{ source('lfp_raw', 'manifest') }}
order by battery_id
