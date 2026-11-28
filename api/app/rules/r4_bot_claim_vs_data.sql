-- R4 bot claim vs data: an automatic message to a guest names an amenity of their flat that is
-- not working (e.g. "yes, there is a washing machine" while it is out of order). Only stays
-- that have not ended. Free-form claims from the A3 extractor can join later as more rows.
WITH
  f AS (
    SELECT entity_type, entity_id, attribute,
           argMax(value, (ts, seq)) AS value,
           argMax(source_file, (ts, seq)) AS file,
           argMax(source_id, (ts, seq)) AS src
    FROM facts WHERE ts <= {t:DateTime64(3)} GROUP BY entity_type, entity_id, attribute
  ),
  broken AS (
    SELECT entity_id AS unit_id, substring(attribute, 9) AS amenity, value AS status, file, src
    FROM f
    WHERE entity_type = 'unit' AND startsWith(attribute, 'amenity:')
      AND value NOT IN ('operational', 'available', 'ok', '')
  ),
  bot AS (
    SELECT source_id AS message_id, source_file AS message_file, ts,
           arrayFirst(x -> startsWith(x, 'rsv-'), entity_ids) AS rsv_id,
           arrayFirst(x -> startsWith(x, 'unt-'), entity_ids) AS unit_id,
           JSONExtractString(payload, 'text') AS text
    FROM events WHERE kind = 'bot_msg' AND ts <= {t:DateTime64(3)}
  ),
  stays AS (
    SELECT entity_id AS rsv_id,
           anyIf(value, attribute = 'departure') AS departure,
           anyIf(value, attribute = 'guest_name') AS guest_name,
           anyIf(value, attribute = 'state') AS state
    FROM f WHERE entity_type = 'reservation' GROUP BY entity_id
  ),
  team AS (
    SELECT any(n.value) AS name
    FROM (SELECT entity_id, value FROM f WHERE attribute = 'name') AS n
    INNER JOIN (SELECT entity_id FROM f WHERE attribute = 'kind' AND value = 'Team') AS k
      ON k.entity_id = n.entity_id
    INNER JOIN (SELECT entity_id FROM f WHERE attribute = 'description'
                AND positionCaseInsensitive(value, 'answers guests') > 0) AS d
      ON d.entity_id = n.entity_id
  )
SELECT
  'reservation' AS scope,
  [bot.rsv_id] AS scope_ids,
  [
    (concat('Auto-reply: ', leftUTF8(argMax(bot.text, bot.ts), 140)),
     argMax(bot.message_file, bot.ts), argMax(bot.message_id, bot.ts)),
    (concat(b.amenity, ' is ', replaceAll(b.status, '_', ' ')), any(b.file), any(b.src))
  ] AS evidence,
  map(
    'title', concat(any(s.guest_name), ': auto-reply promised the ', lower(b.amenity),
                    ', it is ', replaceAll(b.status, '_', ' ')),
    'amenity', if(lower(b.amenity) = 'router', 'wifi', lower(b.amenity)),
    'owner_team', any(team.name),
    'priority', 'high'
  ) AS data
FROM bot
INNER JOIN broken AS b ON b.unit_id = bot.unit_id
INNER JOIN stays AS s ON s.rsv_id = bot.rsv_id
CROSS JOIN team
WHERE positionCaseInsensitive(bot.text, b.amenity) > 0
  AND s.departure >= toString(toDate({t:DateTime64(3)}, {tz:String}))
  AND s.state NOT IN ('cancelled', 'canceled', 'completed')
GROUP BY bot.rsv_id, b.unit_id, b.amenity, b.status
ORDER BY bot.rsv_id
-- simdjson needs CPU features a Rosetta-run local server lacks; the fallback parser is fine here.
SETTINGS allow_simdjson = 0
