import unicodedata
from typing import Dict, List, Set, Tuple, Any


def normalize_tag(tag: str) -> str:
    """Normaliza uma tag para chave da Tabela de Dispersão (minúscula, sem '#' e sem acentos)."""
    if not tag:
        return ""
    cleaned = tag.strip().lstrip("#").lower()
    decomposed = unicodedata.normalize("NFKD", cleaned)
    without_accents = "".join(ch for ch in decomposed if not unicodedata.combining(ch))
    return " ".join(without_accents.split())


class TagHashTable:
    """
    Tabela de Dispersão (Hash Table) explícita com encadeamento (chaining)
    e redimensionamento automático (rehash) para indexar produtos por tags.
    """

    def __init__(self, initial_capacity: int = 31, max_load_factor: float = 0.75):
        self._capacity: int = max(7, initial_capacity)
        self._max_load_factor: float = max_load_factor
        self._buckets: List[List[Tuple[str, Set[int]]]] = [[] for _ in range(self._capacity)]
        self._size: int = 0  # Número de chaves (tags) distintas armazenadas

    def _hash(self, key: str) -> int:
        """Função de dispersão polinomial para mapear a tag normalizada a um índice de bucket."""
        h = 0
        for ch in key:
            h = (h * 31 + ord(ch)) % self._capacity
        return h

    def _rehash(self) -> None:
        """Dobra (aproximadamente) a capacidade da tabela quando o fator de carga excede o limite."""
        old_buckets = self._buckets
        self._capacity = self._capacity * 2 + 1
        self._buckets = [[] for _ in range(self._capacity)]
        self._size = 0

        for bucket in old_buckets:
            for key, product_ids in bucket:
                idx = self._hash(key)
                self._buckets[idx].append((key, set(product_ids)))
                self._size += 1

    def put(self, tag: str, product_id: int) -> None:
        """Associa um ID de produto a uma tag na Tabela de Dispersão."""
        key = normalize_tag(tag)
        if not key:
            return

        if (self._size + 1) / self._capacity > self._max_load_factor:
            self._rehash()

        idx = self._hash(key)
        bucket = self._buckets[idx]

        for existing_key, product_ids in bucket:
            if existing_key == key:
                product_ids.add(product_id)
                return

        bucket.append((key, {product_id}))
        self._size += 1

    def remove(self, tag: str, product_id: int) -> None:
        """Remove a associação de um ID de produto com uma tag na Tabela de Dispersão."""
        key = normalize_tag(tag)
        if not key:
            return

        idx = self._hash(key)
        bucket = self._buckets[idx]
        for i, (existing_key, product_ids) in enumerate(bucket):
            if existing_key == key:
                product_ids.discard(product_id)
                if not product_ids:
                    bucket.pop(i)
                    self._size -= 1
                return

    def get(self, tag: str) -> List[int]:
        """Busca O(1) média pelos IDs de produtos associados à tag informada."""
        key = normalize_tag(tag)
        if not key:
            return []

        idx = self._hash(key)
        bucket = self._buckets[idx]
        for existing_key, product_ids in bucket:
            if existing_key == key:
                return sorted(product_ids)
        return []

    def clear(self) -> None:
        self._buckets = [[] for _ in range(self._capacity)]
        self._size = 0

    def stats(self) -> Dict[str, Any]:
        occupied_buckets = []
        for idx, bucket in enumerate(self._buckets):
            if bucket:
                occupied_buckets.append({
                    "bucket": idx,
                    "tags": [
                        {"tag": k, "produto_ids": sorted(ids)}
                        for k, ids in bucket
                    ]
                })

        return {
            "total_buckets": self._capacity,
            "buckets_ocupados": len(occupied_buckets),
            "total_tags": self._size,
            "fator_carga": round(self._size / self._capacity, 3) if self._capacity else 0.0,
            "buckets": occupied_buckets[:25]
        }


class ProdutoHashTable:
    """
    Estrutura de catálogo em memória baseada em Tabela de Dispersão:
    - Indexa cada produto por ID (em buckets de hash)
    - Indexa cada tag normalizada -> conjunto de IDs de produtos
    """

    def __init__(self, initial_capacity: int = 31):
        self._tag_index = TagHashTable(initial_capacity=initial_capacity)
        self._product_capacity = max(17, initial_capacity)
        self._product_buckets: List[List[Tuple[int, Dict[str, Any]]]] = [
            [] for _ in range(self._product_capacity)
        ]
        self._product_count = 0

    def _product_hash(self, product_id: int) -> int:
        return abs(int(product_id)) % self._product_capacity

    def _store_product(self, produto: Dict[str, Any]) -> None:
        pid = int(produto["id"])
        idx = self._product_hash(pid)
        bucket = self._product_buckets[idx]
        for i, (existing_id, _) in enumerate(bucket):
            if existing_id == pid:
                bucket[i] = (pid, produto)
                return
        bucket.append((pid, produto))
        self._product_count += 1

    def _get_product(self, product_id: int) -> Dict[str, Any] | None:
        idx = self._product_hash(product_id)
        for existing_id, prod in self._product_buckets[idx]:
            if existing_id == product_id:
                return prod
        return None

    def insert(self, produto: Dict[str, Any]) -> None:
        """Armazena o produto na tabela e o indexa por todas as suas tags."""
        if not produto or produto.get("id") is None:
            return

        pid = int(produto["id"])
        self._store_product(produto)

        for tag in produto.get("tags", []):
            self._tag_index.put(tag, pid)

        # Também indexa a categoria como tag auxiliar para ampliar a busca
        if produto.get("categoria"):
            self._tag_index.put(produto["categoria"], pid)

    def remove(self, product_id: int) -> bool:
        """Remove um produto e suas associações de tags da Tabela de Dispersão."""
        pid = int(product_id)
        idx = self._product_hash(pid)
        bucket = self._product_buckets[idx]

        removed_product = None
        for i, (existing_id, prod) in enumerate(bucket):
            if existing_id == pid:
                removed_product = prod
                bucket.pop(i)
                self._product_count = max(0, self._product_count - 1)
                break

        if removed_product is None:
            return False

        for tag in removed_product.get("tags", []):
            self._tag_index.remove(tag, pid)

        if removed_product.get("categoria"):
            self._tag_index.remove(removed_product["categoria"], pid)

        return True

    def clear(self) -> None:
        self._tag_index.clear()
        self._product_buckets = [[] for _ in range(self._product_capacity)]
        self._product_count = 0

    def rebuild(self, produtos: List[Dict[str, Any]]) -> None:
        """Reconstrói a Tabela de Dispersão a partir da lista persistida no banco."""
        self.clear()
        for produto in produtos:
            self.insert(produto)

    def search_by_tags(self, query: str) -> Tuple[List[Dict[str, Any]], List[str]]:
        """
        Busca produtos na Tabela de Dispersão usando uma ou mais tags (separadas por vírgula ou espaço).
        Retorna os produtos ordenados pela quantidade de tags correspondentes (relevância) e ID.
        """
        raw_tokens = [t.strip() for t in query.replace(",", " ").split() if t.strip()]
        normalized_terms: List[str] = []
        seen_terms: Set[str] = set()
        for token in raw_tokens:
            norm = normalize_tag(token)
            if norm and norm not in seen_terms:
                seen_terms.add(norm)
                normalized_terms.append(norm)

        if not normalized_terms:
            return [], []

        score_by_id: Dict[int, int] = {}
        matched_tags_by_id: Dict[int, List[str]] = {}

        for term in normalized_terms:
            matched_ids = self._tag_index.get(term)
            for pid in matched_ids:
                score_by_id[pid] = score_by_id.get(pid, 0) + 1
                matched_tags_by_id.setdefault(pid, []).append(term)

        results: List[Dict[str, Any]] = []
        for pid, score in score_by_id.items():
            prod = self._get_product(pid)
            if prod is not None:
                enriched = dict(prod)
                enriched["tags_correspondentes"] = matched_tags_by_id.get(pid, [])
                enriched["relevancia"] = score
                results.append(enriched)

        results.sort(key=lambda item: (-item["relevancia"], -int(item.get("id") or 0)))
        return results, normalized_terms

    def get_info(self) -> Dict[str, Any]:
        info = self._tag_index.stats()
        info["total_produtos"] = self._product_count
        return info
