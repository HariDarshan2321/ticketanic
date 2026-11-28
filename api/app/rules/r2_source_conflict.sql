-- R2 source conflict: the same attribute of one entity has different current values in
-- different sources (e.g. unit notes vs knowledge entry).
WITH per_source AS (
  SELECT entity_id, attribute, source_file, source_id, argMax(value, (ts, seq)) AS value
  FROM facts
  WHERE ts <= {t:DateTime64(3)} AND attribute IN {attributes:Array(String)}
  GROUP BY entity_id, attribute, source_file, source_id
),
names AS (
  SELECT entity_id, argMax(value, (ts, seq)) AS name
  FROM facts WHERE ts <= {t:DateTime64(3)} AND attribute = 'name' GROUP BY entity_id
)
SELECT
  multiIf(startsWith(entity_id, 'unt-'), 'unit', startsWith(entity_id, 'rsv-'), 'reservation',
          'building') AS scope,
  [entity_id] AS scope_ids,
  arrayMap(
    x -> (
      concat(replaceAll(attribute, '_', ' '), ' in ', replaceAll(x.2, '.json', ''), ': ',
             if(endsWith(attribute, '_code'), concat('ends in ', right(x.1, 2)), x.1)),
      x.2, x.3),
    arraySort(x -> (x.2, x.3), groupArray((value, source_file, source_id)))
  ) AS evidence,
  map('attribute', attribute, 'values', toString(uniqExact(value)), 'unit_id',
      if(startsWith(entity_id, 'unt-'), entity_id, ''),
      'title', concat(any(if(names.name != '', names.name, entity_id)), ': sources disagree on ',
                      replaceAll(attribute, '_', ' '))) AS data
FROM per_source
LEFT JOIN names USING (entity_id)
GROUP BY entity_id, attribute
HAVING uniqExact(value) > 1
ORDER BY entity_id, attribute
