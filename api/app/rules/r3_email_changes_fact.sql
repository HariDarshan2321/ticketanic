-- R3 email changes a fact: an email announces that a building service (heating, hot water, ...)
-- is off. The case opens when the email is read, before the outage starts, and lists the stays
-- in that building during the outage. An estimated end keeps it open until someone confirms.
WITH
  f AS (
    SELECT entity_type, entity_id, attribute,
           argMax(value, (ts, seq)) AS value,
           argMax(source_file, (ts, seq)) AS file,
           argMax(source_id, (ts, seq)) AS src,
           argMax(confidence, (ts, seq)) AS conf
    FROM facts WHERE ts <= {t:DateTime64(3)} GROUP BY entity_type, entity_id, attribute
  ),
  outage AS (
    SELECT o.entity_id AS building_id, o.attribute AS attribute, o.src AS email_id,
           o.conf AS conf, s.value AS summary,
           parseDateTime64BestEffortOrNull(fr.value) AS starts,
           parseDateTime64BestEffortOrNull(un.value) AS ends
    FROM (SELECT * FROM f WHERE file = 'emails.json' AND attribute IN {services:Array(String)}
            AND lower(value) IN ('off', 'broken', 'out of order', 'not working', 'none')) AS o
    LEFT JOIN (SELECT entity_id, attribute, value FROM f) AS s
      ON s.entity_id = o.entity_id AND s.attribute = concat(o.attribute, '_summary')
    LEFT JOIN (SELECT entity_id, attribute, value FROM f) AS fr
      ON fr.entity_id = o.entity_id AND fr.attribute = concat(o.attribute, '_from')
    LEFT JOIN (SELECT entity_id, attribute, value FROM f) AS un
      ON un.entity_id = o.entity_id AND un.attribute = concat(o.attribute, '_until')
    WHERE ends IS NULL OR ends >= {t:DateTime64(3)} OR o.conf < 0.8
  ),
  layers AS (
    SELECT entity_id,
           anyIf(value, attribute = 'parent') AS parent,
           anyIf(value, attribute = 'name') AS name
    FROM f WHERE entity_type IN ('unit', 'building', 'property', 'city') GROUP BY entity_id
  ),
  stays AS (
    SELECT entity_id AS rsv_id,
           anyIf(value, attribute = 'unit') AS unit_id,
           anyIf(value, attribute = 'arrival') AS arrival,
           anyIf(value, attribute = 'departure') AS departure,
           anyIf(value, attribute = 'guest_name') AS guest_name,
           anyIf(value, attribute = 'state') AS state
    FROM f WHERE entity_type = 'reservation' GROUP BY entity_id
  ),
  teams AS (
    -- property management team of the building's city
    SELECT c.value AS city, any(n.value) AS team
    FROM (SELECT entity_id, value FROM f WHERE attribute = 'city') AS c
    INNER JOIN (SELECT entity_id FROM f WHERE attribute = 'kind' AND value = 'Team') AS k
      ON k.entity_id = c.entity_id
    INNER JOIN (SELECT entity_id, value FROM f WHERE attribute = 'name') AS n
      ON n.entity_id = c.entity_id
    INNER JOIN (SELECT entity_id FROM f WHERE attribute = 'description'
                AND positionCaseInsensitive(value, 'property management') > 0) AS d
      ON d.entity_id = c.entity_id
    GROUP BY c.value
  ),
  heating AS (
    -- a building with any unit on its own boiler is not covered by building management
    SELECT u.parent AS building_id,
           if(countIf(h.value = 'own_boiler') > 0, 'own_boiler', 'central') AS kind
    FROM (SELECT entity_id, value AS parent FROM f WHERE attribute = 'parent') AS u
    INNER JOIN (SELECT entity_id, value FROM f WHERE attribute = 'heating') AS h
      ON h.entity_id = u.entity_id
    GROUP BY u.parent
  ),
  affected AS (
    SELECT o.building_id AS building_id,
           groupUniqArray((concat(s.guest_name, ' in ', u.name, ', ', s.arrival, ' to ', s.departure),
                           'reservations.json', s.rsv_id)) AS guests
    FROM outage AS o
    INNER JOIN layers AS u ON u.parent = o.building_id
    INNER JOIN stays AS s ON s.unit_id = u.entity_id
    WHERE s.state NOT IN ('cancelled', 'canceled', 'completed')
      AND s.arrival <= toString(toDate(coalesce(o.ends, o.starts, {t:DateTime64(3)}), {tz:String}))
      AND s.departure > toString(toDate(coalesce(o.starts, {t:DateTime64(3)}), {tz:String}))
    GROUP BY o.building_id
  )
SELECT
  'building' AS scope,
  [o.building_id] AS scope_ids,
  arrayConcat(
    arrayMap((summary, email) -> (concat('Email: ', summary), 'emails.json', email),
             groupArray(o.summary), groupArray(o.email_id)),
    any(a.guests)
  ) AS evidence,
  map(
    'title', concat(any(p.name), ': ', arrayStringConcat(groupArray(o.summary), '; ')),
    'attributes', arrayStringConcat(groupArray(o.attribute), ','),
    'guests', toString(length(any(a.guests))),
    'owner_team', any(tm.team),
    'heating', coalesce(any(ht.kind), 'central'),
    'priority', if(length(any(a.guests)) > 0, 'high', 'medium')
  ) AS data
FROM outage AS o
LEFT JOIN layers AS b ON b.entity_id = o.building_id
LEFT JOIN layers AS p ON p.entity_id = if(startsWith(o.building_id, 'prp-'), o.building_id, b.parent)
LEFT JOIN layers AS cty ON cty.entity_id = p.parent
LEFT JOIN teams AS tm ON tm.city = cty.name
LEFT JOIN affected AS a ON a.building_id = o.building_id
LEFT JOIN heating AS ht ON ht.building_id = o.building_id
GROUP BY o.building_id
ORDER BY o.building_id
