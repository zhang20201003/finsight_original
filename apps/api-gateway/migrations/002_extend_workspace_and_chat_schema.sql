-- FinSight workspace, usage, and chat attachment schema extensions
-- Created: 2026-06-18

-- Existing auth deployments need these columns for user approval flows.
ALTER TABLE users ADD COLUMN IF NOT EXISTS approval_status VARCHAR(20) DEFAULT 'approved';
ALTER TABLE users ADD COLUMN IF NOT EXISTS approval_note VARCHAR(500);
ALTER TABLE users ADD COLUMN IF NOT EXISTS approved_by INTEGER;
ALTER TABLE users ADD COLUMN IF NOT EXISTS approved_at TIMESTAMP;

CREATE INDEX IF NOT EXISTS idx_users_approval_status ON users(approval_status);
CREATE INDEX IF NOT EXISTS idx_users_approved_by ON users(approved_by);

-- Chat history stores normalized attachment metadata as JSON text.
ALTER TABLE chatmessage ADD COLUMN IF NOT EXISTS attachments_json TEXT;

-- Per-user daily quota and activity accounting.
CREATE TABLE IF NOT EXISTS usage_events (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL,
    event_type VARCHAR(40) NOT NULL,
    event_date VARCHAR(10) NOT NULL,
    count INTEGER DEFAULT 1,
    source VARCHAR(80),
    metadata_json TEXT,
    created_at TIMESTAMP DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_usage_events_user_id ON usage_events(user_id);
CREATE INDEX IF NOT EXISTS idx_usage_events_event_type ON usage_events(event_type);
CREATE INDEX IF NOT EXISTS idx_usage_events_event_date ON usage_events(event_date);

-- User-owned artifacts surfaced in the workspace UI.
CREATE TABLE IF NOT EXISTS user_artifacts (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL,
    artifact_type VARCHAR(40) NOT NULL,
    artifact_key VARCHAR(255) NOT NULL,
    title VARCHAR(255) NOT NULL,
    path VARCHAR(500) NOT NULL,
    source VARCHAR(80),
    global_artifact_id VARCHAR(255),
    created_at TIMESTAMP DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_user_artifacts_user_id ON user_artifacts(user_id);
CREATE INDEX IF NOT EXISTS idx_user_artifacts_artifact_type ON user_artifacts(artifact_type);
CREATE INDEX IF NOT EXISTS idx_user_artifacts_artifact_key ON user_artifacts(artifact_key);
CREATE INDEX IF NOT EXISTS idx_user_artifacts_global_artifact_id ON user_artifacts(global_artifact_id);

-- User workspace projects and artifact links.
CREATE TABLE IF NOT EXISTS workspace_projects (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL,
    name VARCHAR(255) NOT NULL,
    company_code VARCHAR(50),
    company_name VARCHAR(255),
    status VARCHAR(20) DEFAULT 'active',
    created_at TIMESTAMP DEFAULT NOW(),
    updated_at TIMESTAMP DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_workspace_projects_user_id ON workspace_projects(user_id);
CREATE INDEX IF NOT EXISTS idx_workspace_projects_company_code ON workspace_projects(company_code);
CREATE INDEX IF NOT EXISTS idx_workspace_projects_status ON workspace_projects(status);

CREATE TABLE IF NOT EXISTS workspace_project_links (
    id SERIAL PRIMARY KEY,
    user_id INTEGER NOT NULL,
    project_id INTEGER NOT NULL,
    artifact_type VARCHAR(40) NOT NULL,
    artifact_key VARCHAR(255) NOT NULL,
    created_at TIMESTAMP DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_workspace_project_links_user_id ON workspace_project_links(user_id);
CREATE INDEX IF NOT EXISTS idx_workspace_project_links_project_id ON workspace_project_links(project_id);
CREATE INDEX IF NOT EXISTS idx_workspace_project_links_artifact_type ON workspace_project_links(artifact_type);
CREATE INDEX IF NOT EXISTS idx_workspace_project_links_artifact_key ON workspace_project_links(artifact_key);
