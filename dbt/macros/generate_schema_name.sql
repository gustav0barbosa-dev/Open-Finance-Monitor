{#- Usa o schema exatamente como declarado. O padrão do dbt criaria "gold_staging". -#}
{% macro generate_schema_name(custom_schema_name, node) -%}
    {{ (custom_schema_name or target.schema) | trim }}
{%- endmacro %}
