-- E9 unread chats: every conversation with unread guest messages is a case above the water
-- line (a guest wrote). Thank-you-only messages are filtered out after the query.
WITH
  f AS (
    SELECT entity_type, entity_id, attribute, argMax(value, (ts, seq)) AS value
    FROM facts WHERE ts <= {t:DateTime64(3)} GROUP BY entity_type, entity_id, attribute
  ),
  convs AS (
    SELECT entity_id AS conversation_id,
           anyIf(value, attribute = 'reservation') AS rsv_id,
           anyIf(value, attribute = 'has_unread') AS unread
    FROM f WHERE entity_type = 'conversation' GROUP BY entity_id
  ),
  last_guest AS (
    SELECT JSONExtractString(payload, 'conversation_id') AS conversation_id,
           argMax(source_id, (ts, seq)) AS message_id,
           argMax(source_file, (ts, seq)) AS message_file,
           argMax(JSONExtractString(payload, 'text'), (ts, seq)) AS text,
           max(ts) AS at,
           arrayStringConcat(arrayMap(x -> x.2, arrayReverseSort(x -> x.1,
             groupArray((ts, JSONExtractString(payload, 'text'))))), char(31)) AS recent
    FROM events WHERE kind = 'guest_msg' AND ts <= {t:DateTime64(3)}
    GROUP BY conversation_id
  ),
  guests AS (
    SELECT entity_id AS rsv_id, anyIf(value, attribute = 'guest_name') AS guest_name
    FROM f WHERE entity_type = 'reservation' GROUP BY entity_id
  ),
  team AS (
    -- the team that answers guests owns unread chats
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
  [if(c.rsv_id != '', c.rsv_id, c.conversation_id)] AS scope_ids,
  [
    (concat('Guest wrote: ', leftUTF8(g.text, 140)), g.message_file, g.message_id),
    (concat('Unread since ', formatDateTime(g.at, '%a %H:%i', 'Europe/Berlin')),
     'conversations.json', c.conversation_id)
  ] AS evidence,
  map(
    'lane', 'above',
    'owner_team', team.name,
    'message_id', g.message_id,
    'text', g.text,
    'recent', g.recent,
    'title', concat(if(gs.guest_name != '', gs.guest_name, 'Guest'), ': ',
                    if(lengthUTF8(g.text) > 70, concat(leftUTF8(g.text, 70), '…'), g.text))
  ) AS data
FROM convs AS c
INNER JOIN last_guest AS g ON g.conversation_id = c.conversation_id
LEFT JOIN guests AS gs ON gs.rsv_id = c.rsv_id
CROSS JOIN team
WHERE c.unread = 'true'
ORDER BY g.at, c.conversation_id
-- simdjson needs CPU features a Rosetta-run local server lacks; the fallback parser is fine here.
SETTINGS allow_simdjson = 0
