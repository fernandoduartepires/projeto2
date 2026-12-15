import os
import sys
import types
import unittest

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
BACKEND_DIR = os.path.join(PROJECT_ROOT, "backend")
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

from models.hash_table import ProdutoHashTable, TagHashTable, normalize_tag  # noqa: E402


def _load_controller_module():
    """Carrega produto_controller usando FastAPI real quando disponível ou stubs leves para testes unitários."""
    try:
        import fastapi  # noqa: F401
        import pydantic  # noqa: F401
        import sqlalchemy  # noqa: F401
        import importlib
        return importlib.import_module("controllers.produto_controller"), True
    except ModuleNotFoundError:
        fa = types.ModuleType("fastapi")
        fa.APIRouter = lambda: types.SimpleNamespace(
            post=lambda *a, **k: (lambda f: f),
            get=lambda *a, **k: (lambda f: f),
            put=lambda *a, **k: (lambda f: f),
            patch=lambda *a, **k: (lambda f: f),
            delete=lambda *a, **k: (lambda f: f),
        )

        class _HTTPException(Exception):
            def __init__(self, status_code: int, detail: str):
                super().__init__(detail)
                self.status_code = status_code
                self.detail = detail

        fa.HTTPException = _HTTPException
        fa.Query = lambda *a, **k: None

        pd = types.ModuleType("pydantic")
        pd.BaseModel = object

        pm = types.ModuleType("models.produto_model")
        store = {}
        ht = ProdutoHashTable()

        def save_produto(nome, descricao, categoria, tags, justificativa):
            pid = max(store.keys(), default=0) + 1
            item = {
                "id": pid,
                "nome": nome,
                "descricao": descricao,
                "categoria": categoria,
                "tags": list(tags),
                "justificativa": justificativa,
            }
            store[pid] = item
            ht.insert(item)
            return item

        def get_recent_produtos(limit=100):
            return list(reversed(list(store.values())))[:limit]

        def update_produto(produto_id, nome, descricao, categoria, tags, justificativa):
            if produto_id not in store:
                return None
            item = {
                "id": produto_id,
                "nome": nome,
                "descricao": descricao,
                "categoria": categoria,
                "tags": list(tags),
                "justificativa": justificativa,
            }
            store[produto_id] = item
            ht.upsert(item)
            return item

        def delete_produto(produto_id):
            if produto_id not in store:
                return False
            del store[produto_id]
            ht.remove(produto_id)
            return True

        pm.save_produto = save_produto
        pm.get_recent_produtos = get_recent_produtos
        pm.update_produto = update_produto
        pm.delete_produto = delete_produto
        pm.search_produtos_por_tags = ht.search_by_tags
        pm.get_hash_table_info = ht.get_info

        sys.modules["fastapi"] = fa
        sys.modules["pydantic"] = pd
        sys.modules["models.produto_model"] = pm

        import importlib
        mod = importlib.import_module("controllers.produto_controller")
        return mod, False


class TestTagHashTable(unittest.TestCase):
    def test_normalize_tag_removes_accents_hash_and_case(self):
        self.assertEqual(normalize_tag("  #Calçado  "), "calcado")
        self.assertEqual(normalize_tag("TÊNIS   Azul"), "tenis azul")

    def test_put_get_rehash_and_remove(self):
        table = TagHashTable(initial_capacity=7, max_load_factor=0.6)
        for idx in range(20):
            table.put(f"tag{idx}", idx)

        self.assertGreater(table._capacity, 7)
        self.assertEqual(table.get("tag5"), [5])

        table.remove("tag5", 5)
        self.assertEqual(table.get("tag5"), [])
        self.assertEqual(table.stats()["total_tags"], 19)


class TestProdutoHashTable(unittest.TestCase):
    def setUp(self):
        self.ht = ProdutoHashTable()
        self.ht.insert({
            "id": 1,
            "nome": "Tênis azul para corrida em asfalto",
            "descricao": "Tênis azul para corrida em asfalto",
            "categoria": "Calçados",
            "tags": ["calcado", "tenis", "corrida", "azul"],
        })
        self.ht.insert({
            "id": 2,
            "nome": "Camisa preta de algodão",
            "descricao": "Camisa preta confortável para uso diário",
            "categoria": "Vestuário",
            "tags": ["vestuario", "camisa", "preta", "algodao"],
        })

    def test_exact_and_plural_search(self):
        exact, _ = self.ht.search_by_tags("corrida")
        self.assertEqual([p["id"] for p in exact], [1])

        plural, _ = self.ht.search_by_tags("camisas")
        self.assertEqual([p["id"] for p in plural], [2])

    def test_partial_and_text_fallback_search(self):
        partial, _ = self.ht.search_by_tags("algod")
        self.assertEqual([p["id"] for p in partial], [2])

        text_hit, _ = self.ht.search_by_tags("asfalto")
        self.assertEqual([p["id"] for p in text_hit], [1])

    def test_upsert_replaces_old_tags_and_remove_cleans_index(self):
        self.ht.upsert({
            "id": 1,
            "nome": "Tênis vermelho para trilha",
            "descricao": "Tênis vermelho para trilha",
            "categoria": "Calçados",
            "tags": ["calcado", "tenis", "vermelho", "trilha"],
        })

        old_results, _ = self.ht.search_by_tags("azul")
        self.assertEqual(old_results, [])
        new_results, _ = self.ht.search_by_tags("trilha")
        self.assertEqual([p["id"] for p in new_results], [1])

        self.assertTrue(self.ht.remove(1))
        self.assertFalse(self.ht.remove(1))
        self.assertEqual(self.ht.get_info()["total_produtos"], 1)


class TestProdutoController(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.pc, cls.has_real_fastapi = _load_controller_module()

    def test_fallback_smart_tagging(self):
        res = self.pc.fallback_smart_tagging("Tênis azul para corrida em asfalto")
        self.assertEqual(res["categoria"], "Calçados")
        self.assertIn("azul", res["tags"])
        self.assertIn("corrida", res["tags"])
        self.assertNotIn("Tabela de Dispersão", res["justificativa"])

    def test_extract_nome_e_descricao_unified_and_long_text(self):
        req_cls = self.pc.ProdutoRequest
        req_short = req_cls()
        req_short.texto = "Camiseta branca básica"
        req_short.nome = None
        req_short.descricao = None
        self.assertEqual(
            self.pc._extract_nome_e_descricao(req_short),
            ("Camiseta branca básica", "Camiseta branca básica"),
        )

        long_desc = "Jaqueta impermeável " + ("x" * 220)
        req_long = req_cls()
        req_long.texto = long_desc
        req_long.nome = None
        req_long.descricao = None
        nome, desc = self.pc._extract_nome_e_descricao(req_long)
        self.assertLessEqual(len(nome), 200)
        self.assertTrue(nome.endswith("..."))
        self.assertEqual(desc, long_desc)

    def test_crud_flow_when_in_memory_stubbed(self):
        if self.has_real_fastapi:
            self.skipTest("Executado via stub apenas quando FastAPI não está instalado.")

        req = self.pc.ProdutoRequest()
        req.texto = "Tênis azul para corrida em asfalto"
        req.nome = None
        req.descricao = None
        created = self.pc.create_produto(req)
        pid = created["data"]["id"]

        edit_req = self.pc.ProdutoRequest()
        edit_req.texto = "Mochila preta impermeável para notebook"
        edit_req.nome = None
        edit_req.descricao = None
        updated = self.pc.edit_produto(pid, edit_req)
        self.assertEqual(updated["data"]["nome"], "Mochila preta impermeável para notebook")

        deleted = self.pc.remove_produto(pid)
        self.assertEqual(deleted["deleted_id"], pid)
        with self.assertRaises(self.pc.HTTPException):
            self.pc.remove_produto(pid)


if __name__ == "__main__":
    unittest.main()
