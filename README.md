# Catálogo de Produtos com Tags Automáticas (IA + Tabela de Dispersão)

Aplicação web de e-commerce que recebe o **nome** e a **descrição** de produtos, utiliza Inteligência Artificial (**Google Gemini**, com fallback local inteligente) para gerar **tags relevantes** e categorizar o item automaticamente, armazena os produtos em uma **Tabela de Dispersão (Hash Table)** indexada por tags e permite **buscas rápidas por tags**.

## Arquitetura MVC
O projeto segue a mesma arquitetura Model-View-Controller do `projeto1`:
- **Models (`backend/models/`)**:
  - `hash_table.py`: Implementação explícita da **Tabela de Dispersão (Hash Table)** com função de dispersão polinomial, tratamento de colisões por encadeamento (chaining), normalização de tags (sem acentos/minúsculas) e redimensionamento automático (rehash), além de busca rápida por múltiplas tags.
  - `produto_model.py`: Gerencia a persistência no banco de dados (Supabase PostgreSQL / REST API ou SQLite local) e mantém a Tabela de Dispersão sincronizada em memória.
- **Controllers (`backend/controllers/`)**:
  - `produto_controller.py`: Integração com a API do Google Gemini (e fallback local por palavras-chave), rotas de cadastro (`POST /api/produtos`), listagem (`GET /api/produtos`), busca por tags (`GET /api/produtos/busca?q=...`) e estatísticas da Tabela de Dispersão (`GET /api/hash-table`).
- **Views (`frontend/`)**:
  - Interface web responsiva em HTML, CSS e Vanilla JS para cadastrar produtos, visualizar as tags geradas pela IA e pesquisar produtos por tags em tempo real.

## Tecnologias Utilizadas
- **Backend:** Python, FastAPI, SQLAlchemy, Uvicorn
- **IA:** Google Generative AI (Gemini) + Fallback local inteligente
- **Estrutura de Dados:** Tabela de Dispersão (Hash Table) indexada por tags
- **Banco de Dados:** Supabase (PostgreSQL) ou SQLite (`local_catalogo.db`)
- **Frontend:** Vanilla HTML, CSS, JavaScript

## Como rodar localmente

1. (Opcional) Configure as variáveis de ambiente (`GEMINI_API_KEY`, `DATABASE_URL`). Sem elas, o projeto funciona localmente usando SQLite e o gerador de tags local.
2. Navegue até a pasta `backend` e instale as dependências:
   ```bash
   pip install -r requirements.txt
   ```
3. Inicie o servidor FastAPI:
   ```bash
   uvicorn main:app --reload
   ```
4. Abra o arquivo `frontend/index.html` em um navegador (ou use o Live Server).
