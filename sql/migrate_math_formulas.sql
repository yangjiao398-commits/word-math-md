-- High-school math formula library. Formula text is stored as LaTeX.

CREATE TABLE IF NOT EXISTS math_formulas (
  id UUID PRIMARY KEY DEFAULT gen_random_uuid(),
  formula_code TEXT NOT NULL UNIQUE,
  formula_latex TEXT NOT NULL,
  title TEXT NOT NULL DEFAULT '',
  knowledge_code TEXT NOT NULL REFERENCES knowledge_points(code),
  semester TEXT NOT NULL DEFAULT '',
  sort_order INT NOT NULL DEFAULT 0,
  extra JSONB NOT NULL DEFAULT '{}'::jsonb,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE INDEX IF NOT EXISTS math_formulas_semester ON math_formulas (semester, sort_order);
CREATE INDEX IF NOT EXISTS math_formulas_knowledge ON math_formulas (knowledge_code, sort_order);

ALTER TABLE math_formulas ENABLE ROW LEVEL SECURITY;
