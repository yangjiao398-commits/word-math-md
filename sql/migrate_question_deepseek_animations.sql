-- DeepSeek solution animations, one saved scene per question.
-- Apply with: python scripts/apply_sql.py sql/migrate_question_deepseek_animations.sql

CREATE TABLE IF NOT EXISTS question_deepseek_animations (
  question_id UUID PRIMARY KEY REFERENCES questions(id) ON DELETE CASCADE,
  title TEXT NOT NULL DEFAULT '',
  scene JSONB NOT NULL,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

ALTER TABLE question_deepseek_animations ENABLE ROW LEVEL SECURITY;
