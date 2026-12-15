from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel
from typing import Optional
import os
import re
import json
import urllib.request
import urllib.error
from models.produto_model import (
    save_produto,
    get_recent_produtos,
    delete_produto,
    search_produtos_por_tags,
    get_hash_table_info,
)
from models.hash_table import normalize_tag

router = APIRouter()


class ProdutoRequest(BaseModel):
    texto: Optional[str] = None
    nome: Optional[str] = None
    descricao: Optional[str] = None


_STOPWORDS = {
    "a", "o", "as", "os", "um", "uma", "uns", "umas", "de", "do", "da", "dos", "das",
    "em", "no", "na", "nos", "nas", "para", "por", "com", "sem", "sob", "sobre",
    "e", "ou", "que", "se", "ao", "aos", "a", "as", "pelo", "pela", "este", "esta",
    "isso", "muito", "mais", "menos", "bom", "boa", "otimo", "ideal", "alta", "baixo",
    "produto", "item", "novo", "nova", "uso", "cor", "tamanho",
}

_CLOTHING_KEYWORDS = [
    "camisa", "camiseta", "calca", "calça", "jeans", "jaqueta", "casaco", "moletom",
    "moleton", "vestido", "saia", "short", "shorts", "bermuda", "blusa", "blusinha",
    "sueter", "suéter", "trico", "tricô", "cardigan", "blazer", "terno", "paleto",
    "paletó", "regata", "cropped", "body", "macacao", "macacão", "jardineira",
    "pijama", "camisola", "robe", "lingerie", "cueca", "calcinha", "sutia", "sutiã",
    "top fitness", "top cropped", "legging", "meia", "meias", "biquini", "biquíni",
    "maio", "maiô", "sunga", "agasalho", "sobretudo", "colete", "poncho", "roupa",
    "roupas", "vestuario", "vestuário", "vestimenta", "traje", "uniforme", "farda",
    "quimono", "kimono", "polo", "hoodie", "parka", "trench", "capa de chuva",
    "fantasia", "corta vento", "corta-vento",
]

_CATEGORY_RULES = [
    ("Vestuário", _CLOTHING_KEYWORDS, ["vestuário", "roupa"]),
    ("Calçados", ["tênis", "tenis", "sapato", "sandália", "sandalia", "bota", "chinelo", "sapatilha", "chuteira", "calçado", "calcado"], ["calçado"]),
    ("Esporte e Lazer", ["corrida", "correr", "academia", "treino", "musculação", "futebol", "bicicleta", "ciclismo", "natação", "esporte", "fitness", "caminhada", "asfalto"], ["esporte"]),
    ("Eletrônicos", ["smartphone", "celular", "fone", "bluetooth", "tv", "caixa de som", "carregador", "câmera", "camera", "smartwatch", "eletrônico", "eletronico"], ["eletrônico"]),
    ("Informática", ["notebook", "laptop", "teclado", "mouse", "monitor", "ssd", "placa", "pc", "computador", "impressora", "usb", "gamer"], ["informática"]),
    ("Casa e Decoração", ["sofá", "sofa", "cadeira", "mesa", "luminária", "luminaria", "panela", "cafeteira", "cozinha", "cama", "almofada", "casa", "lençol", "lencol", "toalha"], ["casa"]),
    ("Acessórios", ["mochila", "bolsa", "carteira", "óculos", "oculos", "relógio", "relogio", "cinto", "boné", "bone"], ["acessório"]),
    ("Beleza e Saúde", ["perfume", "shampoo", "creme", "protetor", "hidratante", "maquiagem", "escova", "vitamina"], ["beleza"]),
]

_COLOR_KEYWORDS = {
    "azul", "preto", "preta", "branco", "branca", "vermelho", "vermelha",
    "verde", "amarelo", "amarela", "rosa", "roxo", "roxa", "cinza",
    "marrom", "laranja", "bege", "prata", "dourado", "dourada",
}


def _get_clean_env(target_key: str) -> str:
    val = os.environ.get(target_key, "")
    if not val:
        for k, v in os.environ.items():
            if k.strip().upper() == target_key.upper():
                val = v
                break
    return val.strip().strip('"').strip("'")


def _clean_tag_list(raw_tags) -> list:
    if not isinstance(raw_tags, list):
        return []
    result = []
    seen = set()
    for item in raw_tags:
        tag_str = str(item).strip().lstrip("#").lower()
        norm = normalize_tag(tag_str)
        if norm and len(norm) >= 2 and norm not in seen:
            seen.add(norm)
            result.append(tag_str)
    return result[:8]


def _keyword_matches(normalized_text: str, normalized_tokens: set, kw: str) -> bool:
    norm_kw = normalize_tag(kw)
    if " " in norm_kw:
        return bool(re.search(rf"(?:^|\s){re.escape(norm_kw)}(?:\s|$)", normalized_text))
    return norm_kw in normalized_tokens


def fallback_smart_tagging(texto_produto: str, descricao: str = "") -> dict:
    """Geração inteligente local de tags caso a chave do Gemini não esteja configurada ou falhe."""
    combined = f"{texto_produto} {descricao}".strip().lower()
    normalized_text = normalize_tag(combined)
    tokens = re.findall(r"[a-zA-ZÀ-ÿ0-9]+", combined)
    normalized_tokens = {normalize_tag(t) for t in tokens}

    detected_category = "Outros"
    tags = []
    seen_norm = set()

    def add_tag(t: str):
        clean = t.strip().lstrip("#").lower()
        norm = normalize_tag(clean)
        if norm and len(norm) >= 2 and norm not in _STOPWORDS and norm not in seen_norm:
            seen_norm.add(norm)
            tags.append(clean)

    is_vestimenta = any(
        _keyword_matches(normalized_text, normalized_tokens, kw)
        for kw in _CLOTHING_KEYWORDS
    )

    # 1. Regras semânticas de categoria e tags base
    for cat_name, keywords, base_tags in _CATEGORY_RULES:
        for kw in keywords:
            if _keyword_matches(normalized_text, normalized_tokens, kw):
                if detected_category == "Outros":
                    detected_category = cat_name
                for bt in base_tags:
                    add_tag(bt)
                add_tag(kw)

    # 2. Cores detectadas (prioridade alta para busca visual, ex: azul)
    for tok in tokens:
        if normalize_tag(tok) in _COLOR_KEYWORDS:
            add_tag(tok)

    # 3. Termos relevantes do nome e da descrição
    for tok in tokens:
        if len(tags) >= 7:
            break
        add_tag(tok)

    if not tags:
        tags = ["geral", "catalogo"]

    tags = tags[:7]

    if not is_vestimenta:
        return {
            "is_vestimenta": False,
            "categoria": detected_category,
            "tags": tags,
            "justificativa": (
                "O produto informado não parece ser uma vestimenta "
                "(apenas peças de roupa e vestuário são aceitas)."
            ),
        }

    justificativa = (
        f"Classificado em '{detected_category}' com {len(tags)} palavras-chave "
        f"identificadas a partir do nome e descrição do produto."
    )

    return {
        "is_vestimenta": True,
        "categoria": detected_category,
        "tags": tags,
        "justificativa": justificativa,
    }


def _call_gemini_rest(api_key: str, model_name: str, prompt: str) -> dict:
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent?key={api_key}"
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {"temperature": 0.2},
    }
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=15) as resp:
        body = json.loads(resp.read().decode("utf-8"))
        text = body["candidates"][0]["content"]["parts"][0]["text"].strip()
        if text.startswith("```json"):
            text = text[7:]
        elif text.startswith("```"):
            text = text[3:]
        if text.endswith("```"):
            text = text[:-3]
        return json.loads(text.strip())


def _parse_bool_flag(value) -> Optional[bool]:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        norm = value.strip().lower()
        if norm in ("true", "sim", "yes", "1"):
            return True
        if norm in ("false", "nao", "não", "no", "0"):
            return False
    return None


def analyze_product_with_gemini(texto_produto: str, descricao: str = "") -> dict:
    combined_input = f"{texto_produto} {descricao}".strip() if descricao and descricao.strip() != texto_produto.strip() else texto_produto.strip()
    api_key = _get_clean_env("GEMINI_API_KEY")
    if not api_key:
        print("Warning: GEMINI_API_KEY environment variable not set. Using smart fallback.")
        return fallback_smart_tagging(combined_input)

    prompt = f"""
    Você é um assistente de catalogação e validação para uma loja de roupas (e-commerce de vestimentas).
    O usuário informou o nome e a descrição do produto juntos no texto abaixo.
    Faça o seguinte:
    1. Verifique se o produto descrito é uma VESTIMENTA (peça de roupa/vestuário para vestir no corpo, como camisa, camiseta, calça, vestido, jaqueta, casaco, moletom, saia, short, bermuda, blusa, blazer, terno, regata, macacão, pijama, roupa íntima, meia, biquíni, agasalho, etc.).
       - Se NÃO for uma vestimenta (por exemplo: eletrônicos, informática, móveis, eletrodomésticos, alimentos, bebidas, ferramentas, livros, cosméticos, veículos, calçados, objetos de decoração, etc.), defina "is_vestimenta": false e explique em 1 frase na "justificativa" por que não é uma vestimenta.
       - Se FOR uma vestimenta, defina "is_vestimenta": true.
    2. Defina a 'categoria' principal (ex: Vestuário, Esporte e Lazer, Moda Íntima, Moda Praia, ou outra adequada).
    3. Gere uma lista de 4 a 7 'tags' relevantes, curtas, em português, em minúsculas e sem '#' (ex: ["vestuário", "camiseta", "algodão", "azul", "corrida"]).
    4. Escreva uma 'justificativa' curta (1 frase em português).

    Produto (nome e descrição): "{combined_input}"

    Responda APENAS com um objeto JSON no seguinte formato (sem markdown ```json):
    {{
        "is_vestimenta": true,
        "categoria": "Vestuário",
        "tags": ["tag1", "tag2", "tag3", "tag4"],
        "justificativa": "Breve justificativa de 1 frase em português"
    }}
    """

    candidate_models = [
        _get_clean_env("GEMINI_MODEL"),
        "gemini-2.5-flash",
        "gemini-2.0-flash",
        "gemini-1.5-flash",
        "gemini-flash-latest",
    ]
    candidate_models = [m for m in candidate_models if m]

    for model_name in candidate_models:
        try:
            result = _call_gemini_rest(api_key, model_name, prompt)
            is_vestimenta = _parse_bool_flag(result.get("is_vestimenta"))
            cleaned_tags = _clean_tag_list(result.get("tags", []))

            if is_vestimenta is False:
                return {
                    "is_vestimenta": False,
                    "categoria": str(result.get("categoria") or "Outros").strip(),
                    "tags": cleaned_tags,
                    "justificativa": str(result.get("justificativa") or "O item informado não é uma vestimenta.").strip(),
                }

            if is_vestimenta is True and cleaned_tags and result.get("categoria"):
                return {
                    "is_vestimenta": True,
                    "categoria": str(result["categoria"]).strip(),
                    "tags": cleaned_tags,
                    "justificativa": str(result.get("justificativa") or "Tags geradas automaticamente por IA.").strip(),
                }
        except Exception as e:
            print(f"Aviso ao chamar Gemini REST '{model_name}': {e}")

    print("Usando gerador inteligente de tags de fallback.")
    return fallback_smart_tagging(combined_input)


def _extract_nome_e_descricao(produto: ProdutoRequest) -> tuple[str, str]:
    texto = (produto.texto or "").strip()
    if texto:
        if len(texto) <= 200:
            return texto, texto
        first_line = texto.splitlines()[0].strip()
        if 0 < len(first_line) <= 200:
            return first_line, texto
        return f"{texto[:197].rstrip()}...", texto

    nome = (produto.nome or "").strip()
    descricao = (produto.descricao or "").strip()
    combined = nome or descricao
    if not combined:
        return "", ""
    if not nome:
        nome = combined[:200] if len(combined) <= 200 else f"{combined[:197].rstrip()}..."
    if not descricao:
        descricao = nome
    return nome[:200], descricao


@router.post("/produtos")
def create_produto(produto: ProdutoRequest):
    nome, descricao = _extract_nome_e_descricao(produto)
    if not nome or not descricao:
        raise HTTPException(status_code=400, detail="Informe o nome e a descrição do produto.")

    analysis = analyze_product_with_gemini(nome, descricao)

    if not analysis.get("is_vestimenta", False):
        motivo = (analysis.get("justificativa") or "").strip()
        if motivo and "não é uma vestimenta" in motivo.lower():
            detail = motivo
        elif motivo:
            detail = f"Este produto não é uma vestimenta. {motivo}"
        else:
            detail = "Este produto não é uma vestimenta."
        raise HTTPException(status_code=422, detail=detail)

    try:
        saved_product = save_produto(
            nome=nome,
            descricao=descricao,
            categoria=analysis.get("categoria", "Outros"),
            tags=analysis.get("tags", []),
            justificativa=analysis.get("justificativa", "Sem justificativa"),
        )
        return {
            "status": "success",
            "data": saved_product,
            "hash_table": get_hash_table_info(),
        }
    except Exception as e:
        print(f"Database error: {e}")
        raise HTTPException(status_code=500, detail="Error saving to database")


@router.get("/produtos")
def read_produtos():
    try:
        produtos = get_recent_produtos()
        return {
            "status": "success",
            "data": produtos,
            "hash_table": get_hash_table_info(),
        }
    except Exception as e:
        print(f"Database error: {e}")
        raise HTTPException(status_code=500, detail="Error fetching from database")


@router.get("/produtos/busca")
def search_produtos(q: str = Query(default="", description="Uma ou mais tags separadas por espaço ou vírgula")):
    try:
        query_text = q.strip()
        if not query_text:
            produtos = get_recent_produtos()
            return {
                "status": "success",
                "query": "",
                "tags_buscadas": [],
                "data": produtos,
                "hash_table": get_hash_table_info(),
            }

        resultados, searched_tags = search_produtos_por_tags(query_text)
        return {
            "status": "success",
            "query": query_text,
            "tags_buscadas": searched_tags,
            "data": resultados,
            "hash_table": get_hash_table_info(),
        }
    except Exception as e:
        print(f"Search error: {e}")
        raise HTTPException(status_code=500, detail="Error searching products by tags")


@router.delete("/produtos/{produto_id}")
def remove_produto(produto_id: int):
    try:
        deleted = delete_produto(produto_id)
        if not deleted:
            raise HTTPException(status_code=404, detail="Produto não encontrado.")
        return {
            "status": "success",
            "deleted_id": produto_id,
            "hash_table": get_hash_table_info(),
        }
    except HTTPException:
        raise
    except Exception as e:
        print(f"Database error deleting product: {e}")
        raise HTTPException(status_code=500, detail="Error deleting from database")


@router.get("/hash-table")
def read_hash_table_stats():
    try:
        return {
            "status": "success",
            "data": get_hash_table_info(),
        }
    except Exception as e:
        print(f"Hash table stats error: {e}")
        raise HTTPException(status_code=500, detail="Error reading hash table stats")
