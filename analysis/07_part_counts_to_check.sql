-- Title: Which part counts look like typing mistakes?
-- Skills: median and count as window functions to find outliers
-- Note: A review list, not a verdict. It was written after seeing what got past the rules, so it is also scored on new random errors.
-- It flags a part used five times its usual count or more.
WITH lines AS (
    SELECT parent_material_id, component_material_id, quantity_per,
           median(quantity_per) OVER (PARTITION BY component_material_id) AS usual,
           count(*) OVER (PARTITION BY component_material_id) AS assemblies
    FROM mfg_staging.stg_bom_item
    WHERE valid_to >= DATE '2025-07-01' AND valid_from <= DATE '2025-07-01'  -- lines in force at cutover
)
SELECT p.description AS assembly,
       c.description AS part,
       CAST(l.quantity_per AS INTEGER) AS count_in_this_assembly,
       CAST(l.usual AS INTEGER) AS usual_count,
       l.assemblies AS assemblies_using_part
FROM lines l
JOIN mfg_marts.dim_material p ON p.material_id = l.parent_material_id
JOIN mfg_marts.dim_material c ON c.material_id = l.component_material_id
WHERE l.assemblies >= 3 AND l.quantity_per >= 5 * l.usual
ORDER BY l.quantity_per / l.usual DESC, assembly, part
