with actual as (
    select 'battery_metadata' as model_name, count(*) as row_count
    from {{ ref('battery_metadata') }}

    union all

    select 'battery_cycles' as model_name, count(*) as row_count
    from {{ ref('battery_cycles') }}

    union all

    select 'battery_timeseries' as model_name, count(*) as row_count
    from {{ ref('battery_timeseries') }}
),

expected as (
    select 'battery_metadata' as model_name, 30::bigint as row_count
    union all
    select 'battery_cycles' as model_name, 168678::bigint as row_count
    union all
    select 'battery_timeseries' as model_name, 12242292::bigint as row_count
)

select
    actual.model_name,
    actual.row_count as actual_row_count,
    expected.row_count as expected_row_count
from actual
inner join expected using (model_name)
where actual.row_count != expected.row_count
