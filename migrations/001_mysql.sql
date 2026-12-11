-- Applied only inside this project's independently owned database.
CREATE TABLE IF NOT EXISTS project_metadata (
  name VARCHAR(64) PRIMARY KEY,
  value VARCHAR(255) NOT NULL
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS sessions (
  session_id CHAR(36) PRIMARY KEY,
  state_json JSON NOT NULL,
  revision BIGINT UNSIGNED NOT NULL DEFAULT 0,
  expires_at DOUBLE NOT NULL,
  created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
  updated_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
  INDEX ix_sessions_expiry (expires_at)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS turns (
  request_id CHAR(36) PRIMARY KEY,
  session_id CHAR(36) NOT NULL,
  user_message TEXT NOT NULL,
  result_json JSON NOT NULL,
  created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
  INDEX ix_turns_session (session_id, created_at, request_id),
  CONSTRAINT fk_turn_session FOREIGN KEY (session_id) REFERENCES sessions(session_id)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS source_versions (
  doc_id VARCHAR(32) NOT NULL,
  version_id VARCHAR(128) NOT NULL,
  metadata_json JSON NOT NULL,
  created_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6),
  PRIMARY KEY (doc_id, version_id)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS turn_sources (
  request_id CHAR(36) NOT NULL,
  doc_id VARCHAR(32) NOT NULL,
  version_id VARCHAR(128) NOT NULL,
  section_id VARCHAR(128) NOT NULL,
  PRIMARY KEY (request_id, doc_id, version_id, section_id),
  CONSTRAINT fk_reference_turn FOREIGN KEY (request_id) REFERENCES turns(request_id),
  CONSTRAINT fk_reference_version FOREIGN KEY (doc_id, version_id) REFERENCES source_versions(doc_id, version_id)
) ENGINE=InnoDB;

CREATE TABLE IF NOT EXISTS feedback (
  request_id CHAR(36) PRIMARY KEY,
  rating ENUM('helpful', 'unhelpful') NOT NULL,
  comment VARCHAR(2000) NOT NULL DEFAULT '',
  updated_at DATETIME(6) NOT NULL DEFAULT CURRENT_TIMESTAMP(6) ON UPDATE CURRENT_TIMESTAMP(6),
  CONSTRAINT fk_feedback_turn FOREIGN KEY (request_id) REFERENCES turns(request_id)
) ENGINE=InnoDB;
