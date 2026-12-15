import os
import re
import json
import urllib.request
import urllib.error
from sqlalchemy import create_engine, Column, Integer, String, Text, DateTime, text
from sqlalchemy.orm import declarative_base, sessionmaker
from sqlalchemy.sql import func
from models.hash_table import ProdutoHashTable


def _get_clean_env(target_key: str) -> str:
    val = os.environ.get(target_key, "")
    if not val:
        for k, v in os.environ.items():
            if k.strip().upper() == target_key.upper():
                val = v
                break
    val = val.strip().strip('"').strip("'").strip("`").strip()
    if val.upper().startswith(f"{target_key.upper()}="):
        val = val.split("=", 1)[1].strip().strip('"').strip("'").strip("`")
    return val


def _find_postgres_url() -> str:
    candidates = [
        _get_clean_env("DATABASE_URL"),
        _get_clean_env("SUPABASE_DB_URL"),
        _get_clean_env("POSTGRES_URL"),
    ]
    for _, v in os.environ.items():
        cleaned = v.strip().strip('"').strip("'").strip("`")
        if cleaned.startswith("postgresql") or cleaned.startswith("postgres://"):
            candidates.append(cleaned)

    for url in candidates:
        if not url:
            continue
        if url.startswith("postgres://"):
            url = url.replace("postgres://", "postgresql://", 1)
        url = re.sub(r":\[([^\]]+)\]@", r":\1@", url)
        if url.startswith("postgresql"):
            return url
    return ""


def _parse_tags(raw_tags) -> list:
    if isinstance(raw_tags, list):
        return [str(t).strip() for t in raw_tags if str(t).strip()]
    if isinstance(raw_tags, str):
        stripped = raw_tags.strip()
        if not stripped:
            return []
        try:
            parsed = json.loads(stripped)
            if isinstance(parsed, list):
                return [str(t).strip() for t in parsed if str(t).strip()]
        except json.JSONDecodeError:
            pass
        return [t.strip() for t in stripped.split(",") if t.strip()]
    return []


# Configurações de ambiente
raw_db_url = _find_postgres_url()
SUPABASE_URL = _get_clean_env("SUPABASE_URL").rstrip("/")
if SUPABASE_URL.endswith("/rest/v1"):
    SUPABASE_URL = SUPABASE_URL[:-8].rstrip("/")
SUPABASE_KEY = _get_clean_env("SUPABASE_KEY")

DB_TYPE = "sqlite"
DB_DIAGNOSTIC = "init"
DATABASE_URL = "sqlite:///./local_catalogo.db"
engine = None

if raw_db_url:
    base_pg_url = re.sub(r"^postgresql(\+[a-z0-9_]+)?://", "postgresql://", raw_db_url)
    driver_urls = [
        raw_db_url,
        base_pg_url.replace("postgresql://", "postgresql+psycopg2://", 1),
        base_pg_url.replace("postgresql://", "postgresql+psycopg://", 1),
    ]
    seen_urls = []
    for u in driver_urls:
        if u not in seen_urls:
            seen_urls.append(u)

    for candidate_url in seen_urls:
        try:
            test_engine = create_engine(
                candidate_url,
                pool_pre_ping=True,
                pool_recycle=180,
                connect_args={"connect_timeout": 10},
            )
            with test_engine.connect() as conn:
                conn.execute(text("SELECT 1"))
            engine = test_engine
            DATABASE_URL = candidate_url
            DB_TYPE = "supabase_postgres"
            DB_DIAGNOSTIC = "connected_via_database_url"
            print("Connected successfully to Supabase PostgreSQL via DATABASE_URL.")
            break
        except Exception as e:
            DB_DIAGNOSTIC = f"postgres_error: {str(e)}"
            print(f"Warning: Failed connecting via DATABASE_URL candidate ({e}).")

if engine is None and SUPABASE_URL.startswith("http") and SUPABASE_KEY:
    DB_TYPE = "supabase_rest"
    if DB_DIAGNOSTIC == "init":
        DB_DIAGNOSTIC = "connected_via_supabase_rest"
    print("Using Supabase REST API (SUPABASE_URL + SUPABASE_KEY) for persistence.")

if engine is None:
    engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False})

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()

# Instância principal da Tabela de Dispersão (Hash Table) para indexação e busca por tags
catalog_hash_table = ProdutoHashTable(initial_capacity=31)


class Produto(Base):
    __tablename__ = "produtos"

    id = Column(Integer, primary_key=True, index=True)
    nome = Column(String(200), nullable=False)
    descricao = Column(Text, nullable=False)
    categoria = Column(String(100), nullable=False)
    tags = Column(Text, nullable=False)
    justificativa = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())


def _serialize_produto_row(row: dict) -> dict:
    return {
        "id": row.get("id"),
        "nome": row.get("nome") or "",
        "descricao": row.get("descricao") or "",
        "categoria": row.get("categoria") or "Outros",
        "tags": _parse_tags(row.get("tags")),
        "justificativa": row.get("justificativa") or "",
        "created_at": str(row.get("created_at") or ""),
    }


def _supabase_headers(extra: dict = None) -> dict:
    headers = {
        "apikey": SUPABASE_KEY,
        "Content-Type": "application/json",
        "Accept": "application/json",
    }
    if SUPABASE_KEY.startswith("eyJ"):
        headers["Authorization"] = f"Bearer {SUPABASE_KEY}"
    if extra:
        headers.update(extra)
    return headers


def _save_via_supabase_rest(nome: str, descricao: str, categoria: str, tags: list, justificativa: str) -> dict:
    url = f"{SUPABASE_URL}/rest/v1/produtos"
    payload = {
        "nome": nome,
        "descricao": descricao,
        "categoria": categoria,
        "tags": json.dumps(tags, ensure_ascii=False),
        "justificativa": justificativa,
    }
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers=_supabase_headers({"Prefer": "return=representation"}),
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            rows = json.loads(resp.read().decode("utf-8"))
            row = rows[0] if isinstance(rows, list) and rows else payload
            return _serialize_produto_row(row)
    except urllib.error.HTTPError as http_err:
        err_body = http_err.read().decode("utf-8", errors="ignore")
        print(f"Supabase REST POST HTTPError ({http_err.code}): {err_body}")
        raise


def _get_via_supabase_rest(limit: int = 100) -> list:
    url = f"{SUPABASE_URL}/rest/v1/produtos?select=*&order=id.desc&limit={limit}"
    req = urllib.request.Request(
        url,
        headers=_supabase_headers(),
        method="GET",
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            rows = json.loads(resp.read().decode("utf-8"))
            return [_serialize_produto_row(r) for r in rows]
    except urllib.error.HTTPError as http_err:
        err_body = http_err.read().decode("utf-8", errors="ignore")
        print(f"Supabase REST GET HTTPError ({http_err.code}): {err_body}")
        raise


def _delete_via_supabase_rest(produto_id: int) -> bool:
    url = f"{SUPABASE_URL}/rest/v1/produtos?id=eq.{int(produto_id)}"
    req = urllib.request.Request(
        url,
        headers=_supabase_headers({"Prefer": "return=representation"}),
        method="DELETE",
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            rows = json.loads(resp.read().decode("utf-8"))
            return isinstance(rows, list) and len(rows) > 0
    except urllib.error.HTTPError as http_err:
        err_body = http_err.read().decode("utf-8", errors="ignore")
        print(f"Supabase REST DELETE HTTPError ({http_err.code}): {err_body}")
        raise


def _update_via_supabase_rest(
    produto_id: int, nome: str, descricao: str, categoria: str, tags: list, justificativa: str
) -> dict | None:
    url = f"{SUPABASE_URL}/rest/v1/produtos?id=eq.{int(produto_id)}"
    payload = {
        "nome": nome,
        "descricao": descricao,
        "categoria": categoria,
        "tags": json.dumps(tags, ensure_ascii=False),
        "justificativa": justificativa,
    }
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers=_supabase_headers({"Prefer": "return=representation"}),
        method="PATCH",
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            rows = json.loads(resp.read().decode("utf-8"))
            if isinstance(rows, list) and rows:
                return _serialize_produto_row(rows[0])
            return None
    except urllib.error.HTTPError as http_err:
        err_body = http_err.read().decode("utf-8", errors="ignore")
        print(f"Supabase REST PATCH HTTPError ({http_err.code}): {err_body}")
        raise


def init_db():
    try:
        if DB_TYPE != "supabase_rest":
            Base.metadata.create_all(bind=engine)
        print(f"Database initialized successfully ({DB_TYPE}).")
        sync_hash_table()
    except Exception as e:
        print(f"Warning during init_db ({DB_TYPE}): {e}")


def sync_hash_table(limit: int = 500) -> list:
    """Carrega os produtos persistidos no banco e popula a Tabela de Dispersão."""
    produtos = get_recent_produtos(limit=limit, sync_table=False)
    catalog_hash_table.rebuild(produtos)
    return produtos


def update_produto(
    produto_id: int, nome: str, descricao: str, categoria: str, tags: list, justificativa: str
) -> dict | None:
    clean_tags = _parse_tags(tags)

    if DB_TYPE == "supabase_rest":
        updated = _update_via_supabase_rest(produto_id, nome, descricao, categoria, clean_tags, justificativa)
        if updated:
            catalog_hash_table.upsert(updated)
        return updated

    db = SessionLocal()
    try:
        produto = db.query(Produto).filter(Produto.id == produto_id).first()
        if produto is None:
            return None
        produto.nome = nome
        produto.descricao = descricao
        produto.categoria = categoria
        produto.tags = json.dumps(clean_tags, ensure_ascii=False)
        produto.justificativa = justificativa
        db.commit()
        db.refresh(produto)
        updated = {
            "id": produto.id,
            "nome": produto.nome or "",
            "descricao": produto.descricao or "",
            "categoria": produto.categoria or "Outros",
            "tags": _parse_tags(produto.tags),
            "justificativa": produto.justificativa or "",
            "created_at": str(produto.created_at or ""),
        }
        catalog_hash_table.upsert(updated)
        return updated
    except Exception as e:
        db.rollback()
        if SUPABASE_URL.startswith("http") and SUPABASE_KEY:
            print(f"SQLAlchemy update failed ({e}), falling back to Supabase REST API.")
            updated = _update_via_supabase_rest(produto_id, nome, descricao, categoria, clean_tags, justificativa)
            if updated:
                catalog_hash_table.upsert(updated)
            return updated
        raise
    finally:
        db.close()


def save_produto(nome: str, descricao: str, categoria: str, tags: list, justificativa: str) -> dict:
    clean_tags = _parse_tags(tags)

    if DB_TYPE == "supabase_rest":
        saved = _save_via_supabase_rest(nome, descricao, categoria, clean_tags, justificativa)
        catalog_hash_table.insert(saved)
        return saved

    db = SessionLocal()
    try:
        novo_produto = Produto(
            nome=nome,
            descricao=descricao,
            categoria=categoria,
            tags=json.dumps(clean_tags, ensure_ascii=False),
            justificativa=justificativa,
        )
        db.add(novo_produto)
        db.commit()
        db.refresh(novo_produto)
        saved = {
            "id": novo_produto.id,
            "nome": novo_produto.nome or "",
            "descricao": novo_produto.descricao or "",
            "categoria": novo_produto.categoria or "Outros",
            "tags": _parse_tags(novo_produto.tags),
            "justificativa": novo_produto.justificativa or "",
            "created_at": str(novo_produto.created_at or ""),
        }
        catalog_hash_table.insert(saved)
        return saved
    except Exception as e:
        db.rollback()
        if SUPABASE_URL.startswith("http") and SUPABASE_KEY:
            print(f"SQLAlchemy save failed ({e}), falling back to Supabase REST API.")
            saved = _save_via_supabase_rest(nome, descricao, categoria, clean_tags, justificativa)
            catalog_hash_table.insert(saved)
            return saved
        raise
    finally:
        db.close()


def get_recent_produtos(limit: int = 100, sync_table: bool = True) -> list:
    if DB_TYPE == "supabase_rest":
        items = _get_via_supabase_rest(limit)
        if sync_table:
            catalog_hash_table.rebuild(items)
        return items

    db = SessionLocal()
    try:
        produtos = db.query(Produto).order_by(Produto.id.desc()).limit(limit).all()
        items = [
            {
                "id": p.id,
                "nome": p.nome or "",
                "descricao": p.descricao or "",
                "categoria": p.categoria or "Outros",
                "tags": _parse_tags(p.tags),
                "justificativa": p.justificativa or "",
                "created_at": str(p.created_at or ""),
            }
            for p in produtos
        ]
        if sync_table:
            catalog_hash_table.rebuild(items)
        return items
    except Exception as e:
        if SUPABASE_URL.startswith("http") and SUPABASE_KEY:
            print(f"SQLAlchemy fetch failed ({e}), falling back to Supabase REST API.")
            items = _get_via_supabase_rest(limit)
            if sync_table:
                catalog_hash_table.rebuild(items)
            return items
        raise
    finally:
        db.close()


def delete_produto(produto_id: int) -> bool:
    if DB_TYPE == "supabase_rest":
        deleted = _delete_via_supabase_rest(produto_id)
        if deleted:
            catalog_hash_table.remove(produto_id)
        return deleted

    db = SessionLocal()
    try:
        produto = db.query(Produto).filter(Produto.id == produto_id).first()
        if produto is None:
            return False
        db.delete(produto)
        db.commit()
        catalog_hash_table.remove(produto_id)
        return True
    except Exception as e:
        db.rollback()
        if SUPABASE_URL.startswith("http") and SUPABASE_KEY:
            print(f"SQLAlchemy delete failed ({e}), falling back to Supabase REST API.")
            deleted = _delete_via_supabase_rest(produto_id)
            if deleted:
                catalog_hash_table.remove(produto_id)
            return deleted
        raise
    finally:
        db.close()


def search_produtos_por_tags(query: str) -> tuple:
    """Garante a indexação em memória e realiza a busca rápida via Tabela de Dispersão."""
    if catalog_hash_table.get_info().get("total_produtos", 0) == 0:
        sync_hash_table()
    return catalog_hash_table.search_by_tags(query)


def get_hash_table_info() -> dict:
    if catalog_hash_table.get_info().get("total_produtos", 0) == 0:
        try:
            sync_hash_table()
        except Exception:
            pass
    return catalog_hash_table.get_info()
