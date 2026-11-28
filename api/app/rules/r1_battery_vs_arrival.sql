-- R1 battery vs arrival: a weak vendor lock on a unit where a guest arrives today (the night
-- counts as the day before) close to or after the start of night cover, when only one person
-- is on the phone and nobody is on site.
WITH
  f AS (
    SELECT entity_id, attribute,
           argMax(value, (ts, seq)) AS value,
           argMax(source_file, (ts, seq)) AS file,
           argMax(source_id, (ts, seq)) AS src
    FROM facts WHERE ts <= {t:DateTime64(3)} GROUP BY entity_id, attribute
  ),
  locks AS (
    SELECT entity_id AS lock_id,
           anyIf(value, attribute = 'provider') AS provider,
           toInt32OrNull(anyIf(value, attribute = 'battery')) AS battery,
           anyIf(value, attribute = 'unit') AS unit_id,
           anyIf(file, attribute = 'battery') AS battery_file,
           anyIf(src, attribute = 'battery') AS battery_src
    FROM f WHERE startsWith(entity_id, 'sml-') GROUP BY entity_id
  ),
  stays AS (
    SELECT entity_id AS rsv_id,
           anyIf(value, attribute = 'unit') AS unit_id,
           anyIf(value, attribute = 'arrival') AS arrival,
           anyIf(value, attribute = 'eta') AS eta,
           anyIf(value, attribute = 'check_in_time') AS check_in_time,
           anyIf(value, attribute = 'state') AS state,
           anyIf(value, attribute = 'guest_name') AS guest_name
    FROM f WHERE startsWith(entity_id, 'rsv-') GROUP BY entity_id
  ),
  units AS (
    SELECT entity_id AS unit_id, anyIf(value, attribute = 'name') AS unit_name
    FROM f WHERE startsWith(entity_id, 'unt-') GROUP BY entity_id
  ),
  night AS (
    SELECT argMin(n.entity_id, (n.value, if(k.kind = 'Employee', 0, 1))) AS person_id,
           min(n.value) AS start,
           argMin(e.value, (n.value, if(k.kind = 'Employee', 0, 1))) AS stop,
           argMin(nm.name, (n.value, if(k.kind = 'Employee', 0, 1))) AS person_name
    FROM (SELECT entity_id, value FROM f WHERE attribute = 'night_cover_start') AS n
    LEFT JOIN (SELECT entity_id, value AS kind FROM f WHERE attribute = 'kind') AS k
      ON k.entity_id = n.entity_id
    LEFT JOIN (SELECT entity_id, value FROM f WHERE attribute = 'night_cover_end') AS e
      ON e.entity_id = n.entity_id
    LEFT JOIN (SELECT entity_id, value AS name FROM f WHERE attribute = 'name') AS nm
      ON nm.entity_id = n.entity_id
  ),
  joined AS (
    SELECT l.lock_id AS lock_id, l.provider AS provider, l.battery AS battery,
           l.unit_id AS unit_id, l.battery_file AS battery_file, l.battery_src AS battery_src,
           s.rsv_id AS rsv_id, s.guest_name, s.state, u.unit_name,
           if(s.eta != '', s.eta, s.check_in_time) AS arrival_time,
           night.person_id, night.person_name, night.start AS night_start,
           toUInt32OrNull(splitByChar(':', if(s.eta != '', s.eta, s.check_in_time))[1]) * 60
             + toUInt32OrNull(splitByChar(':', if(s.eta != '', s.eta, s.check_in_time))[2])
             AS arrival_min,
           toUInt32OrNull(splitByChar(':', night.start)[1]) * 60
             + toUInt32OrNull(splitByChar(':', night.start)[2]) AS night_min
    FROM locks AS l
    INNER JOIN stays AS s ON s.unit_id = l.unit_id
    LEFT JOIN units AS u ON u.unit_id = l.unit_id
    CROSS JOIN night
    WHERE l.provider = {provider:String}
      AND l.battery IS NOT NULL AND l.battery < {battery_below:Int32}
      -- the operational day rolls over when night cover ends, not at midnight
      AND s.arrival = toString(toDate(toTimeZone({t:DateTime64(3)}, {tz:String})
            - toIntervalMinute(toUInt32OrZero(splitByChar(':', night.stop)[1]) * 60
                               + toUInt32OrZero(splitByChar(':', night.stop)[2]))))
      AND s.state NOT IN ('cancelled', 'canceled', 'checked_in', 'completed')
      AND night.start != ''
  )
SELECT
  'reservation' AS scope,
  [rsv_id] AS scope_ids,
  [
    (concat('Lock battery ', toString(battery), ' % (', provider, ')'), battery_file, battery_src),
    (concat('Arrival today about ', arrival_time, ', self check-in'), 'reservations.json', rsv_id),
    (concat('Night cover from ', night_start, ': ', person_name, ' on the phone, nobody on site'),
     'people.json', person_id)
  ] AS evidence,
  map(
    'battery', toString(battery), 'lock_provider', provider, 'unit_id', unit_id, 'lock_id', lock_id, 'arrival_time', arrival_time,
    'guest_name', guest_name, 'unit_name', unit_name, 'night_start', night_start,
    'night_person', person_name,
    'title', concat(arrival_time, ' today: ', guest_name, ' may be locked out of ', unit_name),
    'deadline', formatDateTime(toDateTime('2000-01-01 00:00:00') + toIntervalMinute(night_min - 60), '%H:%i')
  ) AS data
FROM joined
WHERE arrival_min IS NOT NULL AND night_min IS NOT NULL
  AND night_min >= 60 AND arrival_min >= night_min - 60
ORDER BY rsv_id
