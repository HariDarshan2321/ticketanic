-- R5 double booking: two paid, live reservations on the same unit with overlapping nights.
-- The earlier arrival comes first in scope_ids, so the case id is stable.
WITH
  f AS (
    SELECT entity_id, attribute, argMax(value, (ts, seq)) AS value
    FROM facts WHERE ts <= {t:DateTime64(3)} GROUP BY entity_id, attribute
  ),
  stays AS (
    SELECT entity_id AS rsv_id,
           anyIf(value, attribute = 'unit') AS unit_id,
           leftUTF8(anyIf(value, attribute = 'arrival'), 10) AS arrival,
           leftUTF8(anyIf(value, attribute = 'departure'), 10) AS departure,
           anyIf(value, attribute = 'guest_name') AS guest_name,
           anyIf(value, attribute = 'channel') AS channel,
           anyIf(value, attribute = 'payment_state') AS payment_state,
           anyIf(value, attribute = 'state') AS state
    FROM f WHERE startsWith(entity_id, 'rsv-') GROUP BY entity_id
    HAVING payment_state = 'paid' AND unit_id != '' AND arrival != '' AND departure != ''
       AND state NOT IN ('cancelled', 'canceled', 'expired', 'no_show', 'post_checkout', 'completed')
       AND departure > toString(toDate({t:DateTime64(3)}, {tz:String}))
  ),
  units AS (
    SELECT entity_id AS unit_id, anyIf(value, attribute = 'name') AS unit_name
    FROM f WHERE startsWith(entity_id, 'unt-') GROUP BY entity_id
  )
SELECT
  'reservation' AS scope,
  [a.rsv_id, b.rsv_id] AS scope_ids,
  [
    (concat(a.guest_name, ': ', a.arrival, ' to ', a.departure, ', paid (', a.channel, ')'),
     'reservations.json', a.rsv_id),
    (concat(b.guest_name, ': ', b.arrival, ' to ', b.departure, ', paid (', b.channel, ')'),
     'reservations.json', b.rsv_id)
  ] AS evidence,
  map(
    'title', concat('Double booking: ', if(u.unit_name != '', u.unit_name, a.unit_id),
                    ' has two paid guests from ', greatest(a.arrival, b.arrival)),
    'unit_id', a.unit_id,
    'overlap', 'both_paid',
    'overlap_from', greatest(a.arrival, b.arrival),
    'priority', 'high'
  ) AS data
FROM stays AS a
INNER JOIN stays AS b ON b.unit_id = a.unit_id
LEFT JOIN units AS u ON u.unit_id = a.unit_id
WHERE (a.arrival, a.rsv_id) < (b.arrival, b.rsv_id)
  AND a.arrival < b.departure AND b.arrival < a.departure
ORDER BY a.unit_id, a.rsv_id, b.rsv_id
