-- Shared contract (docs/TASKS.md section 1.2). Change only through a reviewed PR.
CREATE TABLE IF NOT EXISTS events (
  ts DateTime64(3, 'Europe/Berlin'), seq UInt64, kind LowCardinality(String),
  entity_ids Array(String), payload String, source_file String, source_id String, actor String
) ENGINE = MergeTree ORDER BY (ts, seq);

CREATE TABLE IF NOT EXISTS facts (
  entity_type LowCardinality(String), entity_id String, attribute String, value String,
  ts DateTime64(3, 'Europe/Berlin'), seq UInt64, source_file String, source_id String, confidence Float32
) ENGINE = MergeTree ORDER BY (entity_id, attribute, ts, seq);

CREATE TABLE IF NOT EXISTS case_events (
  case_id String, ts DateTime64(3, 'Europe/Berlin'), seq UInt64, type LowCardinality(String),
  data String, actor String
) ENGINE = MergeTree ORDER BY (case_id, ts, seq);

CREATE TABLE IF NOT EXISTS cards (
  card_id String, version UInt32, yaml String, status LowCardinality(String),
  approved_by String, ts DateTime64(3, 'Europe/Berlin'), seq UInt64
) ENGINE = MergeTree ORDER BY (card_id, version);

CREATE TABLE IF NOT EXISTS kb_revisions (
  entry_id String, revision UInt32, title String, body String, links Array(String),
  status LowCardinality(String), approved_by String, evidence Array(String),
  ts DateTime64(3, 'Europe/Berlin'), seq UInt64
) ENGINE = MergeTree ORDER BY (entry_id, revision);

CREATE TABLE IF NOT EXISTS messages (
  conversation_id String, reservation_id String, ts DateTime64(3, 'Europe/Berlin'), seq UInt64,
  sender LowCardinality(String), channel LowCardinality(String), text String
) ENGINE = MergeTree ORDER BY (conversation_id, ts, seq);

CREATE TABLE IF NOT EXISTS assistant_memory (
  user_id String, ts DateTime64(3, 'Europe/Berlin'), seq UInt64,
  kind LowCardinality(String), text String, source_case_id String, deleted UInt8
) ENGINE = MergeTree ORDER BY (user_id, seq, ts);
