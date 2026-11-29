-- R8 open loop, repeat fault: a guest in a current stay reports a fault that a maintenance job
-- in the same flat already "fixed" within the look-back window. Heating kind comes from the
-- flat, else its building, so the card can route own boilers to the flat's technician.
WITH
  f AS (
    SELECT entity_id, attribute, argMax(value, (ts, seq)) AS value
    FROM facts WHERE ts <= {t:DateTime64(3)} GROUP BY entity_id, attribute
  ),
  stays AS (
    SELECT entity_id AS rsv_id,
           anyIf(value, attribute = 'unit') AS unit_id,
           anyIf(value, attribute = 'arrival') AS arrival,
           anyIf(value, attribute = 'departure') AS departure,
           anyIf(value, attribute = 'guest_name') AS guest_name,
           anyIf(value, attribute = 'state') AS state
    FROM f WHERE startsWith(entity_id, 'rsv-') GROUP BY entity_id
  ),
  reports AS (
    SELECT arrayFirst(x -> startsWith(x, 'rsv-'), entity_ids) AS rsv_id,
           argMax(source_id, (ts, seq)) AS message_id,
           argMax(source_file, (ts, seq)) AS message_file,
           argMax(JSONExtractString(payload, 'text'), (ts, seq)) AS text
    FROM events
    WHERE kind = 'guest_msg' AND ts <= {t:DateTime64(3)}
      AND match(lower(JSONExtractString(payload, 'text')), {fault:String})
    GROUP BY rsv_id
  ),
  jobs AS (
    SELECT arrayFirst(x -> startsWith(x, 'unt-'), entity_ids) AS unit_id,
           argMax(source_id, (ts, seq)) AS job_id,
           argMax(JSONExtractString(payload, 'name'), (ts, seq)) AS name,
           max(ts) AS at
    FROM events
    WHERE kind = 'job' AND ts <= {t:DateTime64(3)}
      AND ts >= {t:DateTime64(3)} - INTERVAL {days:UInt32} DAY
      AND JSONExtractString(payload, 'department') = 'maintenance'
      AND match(lower(JSONExtractString(payload, 'name')), {fault:String})
    GROUP BY unit_id
  ),
  heating AS (
    SELECT u.entity_id AS unit_id,
           if(u.value != '', u.value, coalesce(any(b.value), 'central')) AS kind
    FROM (SELECT entity_id, value FROM f WHERE attribute = 'heating') AS u
    LEFT JOIN (SELECT entity_id, value AS parent FROM f WHERE attribute = 'parent') AS p
      ON p.entity_id = u.entity_id
    LEFT JOIN (SELECT entity_id, value FROM f WHERE attribute = 'heating') AS b
      ON b.entity_id = p.parent
    GROUP BY u.entity_id, u.value
  )
SELECT
  'unit' AS scope,
  [s.unit_id] AS scope_ids,
  [
    (concat('Guest wrote: ', leftUTF8(r.text, 140)), r.message_file, r.message_id),
    (concat('Same fault before: ', j.name), 'cleaning_and_repairs.json', j.job_id)
  ] AS evidence,
  map(
    'title', concat(if(s.guest_name != '', s.guest_name, 'Guest'), ': fault is back after ',
                    j.name),
    'unit_id', s.unit_id,
    'heating', coalesce(h.kind, 'central'),
    'priority', 'high'
  ) AS data
FROM reports AS r
INNER JOIN stays AS s ON s.rsv_id = r.rsv_id
INNER JOIN jobs AS j ON j.unit_id = s.unit_id
LEFT JOIN heating AS h ON h.unit_id = s.unit_id
WHERE s.arrival <= toString(toDate({t:DateTime64(3)}, {tz:String}))
  AND s.departure >= toString(toDate({t:DateTime64(3)}, {tz:String}))
  AND s.state NOT IN ('cancelled', 'canceled', 'completed')
ORDER BY s.unit_id
SETTINGS allow_simdjson = 0
