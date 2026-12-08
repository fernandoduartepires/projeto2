-- Migração, permissões e recarregamento de cache de schema no Supabase (PostgreSQL + PostgREST)
CREATE TABLE IF NOT EXISTS public.produtos (
    id SERIAL PRIMARY KEY,
    nome VARCHAR(200) NOT NULL,
    descricao TEXT NOT NULL,
    categoria VARCHAR(100) NOT NULL DEFAULT 'Outros',
    tags TEXT NOT NULL DEFAULT '[]',
    justificativa TEXT,
    created_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- Índice para busca rápida por data de criação
CREATE INDEX IF NOT EXISTS idx_produtos_created_at ON public.produtos (created_at DESC);

-- Garantir permissões para a API do Supabase (PostgREST) e conexão direta (mesmo se RLS for ativado)
ALTER TABLE public.produtos DISABLE ROW LEVEL SECURITY;
DROP POLICY IF EXISTS "Allow all on produtos" ON public.produtos;
CREATE POLICY "Allow all on produtos" ON public.produtos
    FOR ALL
    TO postgres, anon, authenticated, service_role
    USING (true)
    WITH CHECK (true);
GRANT USAGE ON SCHEMA public TO postgres, anon, authenticated, service_role;
GRANT ALL PRIVILEGES ON TABLE public.produtos TO postgres, anon, authenticated, service_role;
GRANT USAGE, SELECT, UPDATE ON ALL SEQUENCES IN SCHEMA public TO postgres, anon, authenticated, service_role;

-- Recarregar o cache de schema do PostgREST para reconhecer as colunas e políticas imediatamente
NOTIFY pgrst, 'reload schema';
NOTIFY pgrst, 'reload config';
