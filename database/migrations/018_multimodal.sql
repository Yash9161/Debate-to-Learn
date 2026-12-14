-- 018_multimodal: evidence from an NPTEL / free course's introduction video (speech, frames, thumbnail),
-- uploaded media, and the settings for fusing it into recommendations.
--
-- Rules kept here:
--   * Nothing is invented: a media row exists only when a person uploaded a file or a source was read,
--     and analysis output (transcript, frame vectors) is stored only after a model really produced it.
--   * Every row records where it came from (source + source_url) and when.
--   * Transcripts from NPTEL's own site are text the course team published; transcripts made here by the
--     speech model are marked 'speech_model' so they are never mistaken for official text.

CREATE TABLE course_media (
    id                  INTEGER PRIMARY KEY,
    course_id           INTEGER NOT NULL REFERENCES nptel_courses (id) ON DELETE CASCADE,
    kind                TEXT    NOT NULL CHECK (kind IN ('video', 'audio', 'image', 'transcript', 'youtube')),
    source              TEXT    NOT NULL CHECK (source IN ('upload', 'nptel_site', 'youtube_api')),
    source_url          TEXT,
    youtube_video_id    TEXT    CHECK (youtube_video_id IS NULL OR length(youtube_video_id) BETWEEN 6 AND 20),
    title               TEXT,
    description         TEXT,
    stored_path         TEXT,                       -- under UPLOAD_DIR/media, never derived from user input
    original_filename   TEXT,
    mime_type           TEXT,
    size_bytes          INTEGER CHECK (size_bytes IS NULL OR size_bytes >= 0),
    sha256              TEXT,
    duration_seconds    REAL,
    status              TEXT    NOT NULL DEFAULT 'pending'
                                CHECK (status IN ('pending', 'processing', 'analysed', 'failed')),
    error               TEXT,
    transcript_text     TEXT,
    transcript_source   TEXT    CHECK (transcript_source IS NULL OR transcript_source IN ('nptel_site', 'upload', 'speech_model', 'youtube_description')),
    transcript_language TEXT,
    speech_model        TEXT,
    vision_model        TEXT,
    analysed_seconds    REAL,                       -- how much of the video was analysed (only the introduction)
    visual_labels_json  TEXT,                       -- zero-shot description of the frames, e.g. [{"label": "slides", "share": 0.6}]
    key_terms_json      TEXT,                       -- most distinctive words of the transcript (TF-IDF)
    collected_at        TEXT    NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%SZ', 'now')),
    analysed_at         TEXT,
    created_by          INTEGER REFERENCES users (id) ON DELETE SET NULL,
    CHECK (kind <> 'youtube' OR youtube_video_id IS NOT NULL)
);
CREATE INDEX ix_course_media_course ON course_media (course_id);
CREATE UNIQUE INDEX uq_course_media_youtube ON course_media (course_id, youtube_video_id) WHERE youtube_video_id IS NOT NULL;

-- Transcript pieces (about one minute of speech each) embedded with the text model, for topic matching.
CREATE TABLE media_segments (
    id          INTEGER PRIMARY KEY,
    media_id    INTEGER NOT NULL REFERENCES course_media (id) ON DELETE CASCADE,
    seq         INTEGER NOT NULL CHECK (seq >= 0),
    start_sec   REAL,
    end_sec     REAL,
    text        TEXT    NOT NULL CHECK (length(trim(text)) > 0),
    UNIQUE (media_id, seq)
);

-- Key frames (or the thumbnail / an uploaded image) with their image-model vector.
CREATE TABLE media_frames (
    id          INTEGER PRIMARY KEY,
    media_id    INTEGER NOT NULL REFERENCES course_media (id) ON DELETE CASCADE,
    seq         INTEGER NOT NULL CHECK (seq >= 0),
    at_sec      REAL,
    image_path  TEXT,                               -- small JPEG under UPLOAD_DIR/media/frames
    model_name  TEXT    NOT NULL,
    dim         INTEGER NOT NULL CHECK (dim > 0),
    vector      BLOB    NOT NULL,
    UNIQUE (media_id, seq)
);

INSERT INTO config_settings (key, value_json, value_type, description) VALUES
 ('multimodal.weight',              '0.15', 'float', 'Weight of the intro-video evidence (speech + images) in the recommendation score. A course with no analysed video leaves this factor out instead of guessing; its score is then the same as without multimodal evidence.'),
 ('multimodal.speech_share',        '0.6',  'float', 'Within the video evidence, the share given to what is said (speech or transcript); the rest goes to what is shown (frames).'),
 ('multimodal.clip_floor',          '0.18', 'float', 'Image-text similarity at or below this counts as no visual match (image models give low raw values). Heuristic, uncalibrated.'),
 ('multimodal.clip_ceiling',        '0.32', 'float', 'Image-text similarity at or above this counts as a full visual match. Heuristic, uncalibrated.'),
 ('multimodal.analyse_seconds',     '300',  'int',   'Only the first this-many seconds of an introduction video are analysed.'),
 ('multimodal.frame_every_seconds', '20',   'int',   'One key frame is taken every this-many seconds of the analysed part.'),
 ('multimodal.trend_min_points',    '3',    'int',   'Dated assessments needed in a topic before its score history (trend) is used.'),
 ('multimodal.trend_max_boost',     '0.25', 'float', 'A falling score history can raise a gap topic''s weight in the video evidence by at most this share.'),
 ('multimodal.max_upload_mb',       '300',  'int',   'Largest intro video or audio file accepted for upload, in MB.');
