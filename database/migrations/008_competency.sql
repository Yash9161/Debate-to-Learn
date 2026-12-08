-- 008_competency: topic-level evidence details (Phase 7).

-- When a score was entered against a course outcome (CO) and applied to every topic
-- linked to that CO, the CO code is kept so the UI can say "via CO2".
ALTER TABLE topic_evidence ADD COLUMN outcome_code TEXT;

-- The same assessment cannot be recorded twice for the same student and topic.
CREATE UNIQUE INDEX uq_topic_evidence_assessment ON topic_evidence (student_id, topic_id, assessment_name);
CREATE INDEX idx_topic_evidence_topic ON topic_evidence (topic_id);
