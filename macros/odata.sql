{#- OData V2 sends Edm.DateTime as /Date(1700000000000)/ or /Date(1700000000000+0000)/. -#}
{% macro odata_ts(col) -%}
  case when {{ col }} is null or {{ col }} = '' then null
       else make_timestamp(cast(regexp_extract({{ col }}, '/Date\((-?\d+)', 1) as bigint) * 1000)
  end
{%- endmacro %}

{% macro odata_date(col) -%}
  cast({{ odata_ts(col) }} as date)
{%- endmacro %}

{#- dbt-duckdb puts custom schemas under the target schema; keep names short and readable. -#}
{% macro generate_schema_name(custom_schema_name, node) -%}
  {{ custom_schema_name if custom_schema_name else target.schema }}
{%- endmacro %}
