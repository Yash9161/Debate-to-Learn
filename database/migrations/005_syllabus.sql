-- 005_syllabus: uploaded-file metadata and extraction output for syllabus versions.
-- Extraction output is a DRAFT (CLAUDE.md rule 3): faculty review it before approval.

ALTER TABLE syllabus_versions ADD COLUMN original_filename TEXT;
ALTER TABLE syllabus_versions ADD COLUMN file_sha256 TEXT;
ALTER TABLE syllabus_versions ADD COLUMN file_size INTEGER;
ALTER TABLE syllabus_versions ADD COLUMN page_count INTEGER;
-- Plain text read from the PDF, shown beside the editor so faculty can check or copy from it.
ALTER TABLE syllabus_versions ADD COLUMN extracted_text TEXT;
-- JSON list of warnings produced by the extractor (e.g. "Unit 3 has no topics").
ALTER TABLE syllabus_versions ADD COLUMN extraction_notes TEXT
    CHECK (extraction_notes IS NULL OR json_valid(extraction_notes));

CREATE INDEX idx_syllabus_versions_course ON syllabus_versions (course_id);

INSERT INTO config_settings (key, value_json, value_type, description) VALUES
 ('syllabus.max_pdf_pages', '60', 'int', 'Uploaded syllabus PDFs with more pages than this are rejected.'),
 ('syllabus.min_text_chars', '40', 'int',
  'If a PDF yields fewer characters of text than this, it is treated as scanned/image-only and extraction fails.');
