-- 1. Cria a tabela de produtos
CREATE TABLE IF NOT EXISTS public.produtos (
    id SERIAL PRIMARY KEY,
    nome VARCHAR(200) NOT NULL,
    descricao TEXT NOT NULL,
    categoria VARCHAR(100) NOT NULL DEFAULT 'Outros',
    tags TEXT NOT NULL DEFAULT '[]',
    justificativa TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- 2. Garante colunas essenciais
ALTER TABLE public.produtos ADD COLUMN IF NOT EXISTS nome VARCHAR(200) DEFAULT '';
ALTER TABLE public.produtos ADD COLUMN IF NOT EXISTS descricao TEXT DEFAULT '';
ALTER TABLE public.produtos ADD COLUMN IF NOT EXISTS categoria VARCHAR(100) DEFAULT 'Outros';
ALTER TABLE public.produtos ADD COLUMN IF NOT EXISTS tags TEXT DEFAULT '[]';
ALTER TABLE public.produtos ADD COLUMN IF NOT EXISTS justificativa TEXT;
ALTER TABLE public.produtos ADD COLUMN IF NOT EXISTS created_at TIMESTAMPTZ DEFAULT NOW();

-- 3. Obrigatoriedade de dados
UPDATE public.produtos SET nome = COALESCE(NULLIF(descricao, ''), 'Produto') WHERE nome IS NULL;
UPDATE public.produtos SET descricao = COALESCE(nome, '') WHERE descricao IS NULL;
UPDATE public.produtos SET categoria = 'Outros' WHERE categoria IS NULL;
UPDATE public.produtos SET tags = '[]' WHERE tags IS NULL;
UPDATE public.produtos SET created_at = NOW() WHERE created_at IS NULL;
ALTER TABLE public.produtos ALTER COLUMN nome SET NOT NULL;
ALTER TABLE public.produtos ALTER COLUMN descricao SET NOT NULL;
ALTER TABLE public.produtos ALTER COLUMN categoria SET NOT NULL;
ALTER TABLE public.produtos ALTER COLUMN tags SET NOT NULL;
ALTER TABLE public.produtos ALTER COLUMN created_at SET NOT NULL;

-- 4. Remove colunas antigas se existirem
ALTER TABLE public.produtos DROP COLUMN IF EXISTS prioridade;
ALTER TABLE public.produtos DROP COLUMN IF EXISTS setor;
ALTER TABLE public.produtos DROP COLUMN IF EXISTS status;
ALTER TABLE public.produtos DROP COLUMN IF EXISTS data_criacao;

-- 5. Cria índice para busca rápida por data
CREATE INDEX IF NOT EXISTS idx_produtos_created_at ON public.produtos (created_at DESC);

-- 6. Permissões de acesso público e recarga de schema
ALTER TABLE public.produtos DISABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS "Allow all on produtos" ON public.produtos;
CREATE POLICY "Allow all on produtos" ON public.produtos
    FOR ALL TO postgres, anon, authenticated, service_role
    USING (true)
    WITH CHECK (true);
GRANT USAGE ON SCHEMA public TO postgres, anon, authenticated, service_role;
GRANT ALL PRIVILEGES ON TABLE public.produtos TO postgres, anon, authenticated, service_role;
GRANT USAGE, SELECT, UPDATE ON ALL SEQUENCES IN SCHEMA public TO postgres, anon, authenticated, service_role;
NOTIFY pgrst, 'reload schema';
NOTIFY pgrst, 'reload config';
