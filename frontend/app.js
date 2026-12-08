const API_BASE_URL = 'https://SUA-URL-DO-RENDER.onrender.com/api';

function getEffectiveApiBaseUrl() {
    const raw = (API_BASE_URL || '').trim().replace(/\/+$/, '');
    if (raw && !raw.includes('SUA-URL-DO-RENDER')) {
        return raw.endsWith('/api') ? raw : `${raw}/api`;
    }
    return 'http://127.0.0.1:8000/api';
}

const EFFECTIVE_API_BASE_URL = getEffectiveApiBaseUrl();

let currentProducts = [];
let activeSearchQuery = '';

function escapeHtml(text) {
    return String(text || '')
        .replace(/&/g, '&amp;')
        .replace(/</g, '&lt;')
        .replace(/>/g, '&gt;')
        .replace(/"/g, '&quot;')
        .replace(/'/g, '&#39;');
}

function normalizeTagClient(tag) {
    return String(tag || '')
        .trim()
        .replace(/^#+/, '')
        .toLowerCase()
        .normalize('NFD')
        .replace(/[\u0300-\u036f]/g, '');
}

document.addEventListener('DOMContentLoaded', () => {
    const productForm = document.getElementById('product-form');
    const loadProductsBtn = document.getElementById('load-products-btn');
    const searchForm = document.getElementById('search-form');
    const clearSearchBtn = document.getElementById('clear-search-btn');

    productForm.addEventListener('submit', async (e) => {
        e.preventDefault();
        const nome = document.getElementById('product-name').value.trim();
        const descricao = document.getElementById('product-description').value.trim();
        if (!nome || !descricao) return;

        await submitProduct(nome, descricao);
    });

    loadProductsBtn.addEventListener('click', () => {
        if (activeSearchQuery) {
            searchProductsByTags(activeSearchQuery);
        } else {
            loadRecentProducts(false);
        }
    });

    searchForm.addEventListener('submit', async (e) => {
        e.preventDefault();
        const query = document.getElementById('search-input').value.trim();
        if (!query) {
            clearSearch();
            return;
        }
        await searchProductsByTags(query);
    });

    clearSearchBtn.addEventListener('click', clearSearch);

    loadRecentProducts(true);
});

async function submitProduct(nome, descricao) {
    const resultDiv = document.getElementById('result-content');
    const loadingDiv = document.getElementById('loading');
    const submitBtn = document.querySelector('#product-form button[type="submit"]');

    loadingDiv.classList.remove('hidden');
    resultDiv.innerHTML = '';
    submitBtn.disabled = true;

    try {
        const response = await fetch(`${EFFECTIVE_API_BASE_URL}/produtos`, {
            method: 'POST',
            headers: {
                'Content-Type': 'application/json'
            },
            body: JSON.stringify({ nome, descricao })
        });

        if (!response.ok) {
            throw new Error(`HTTP error! status: ${response.status}`);
        }

        const payload = await response.json();
        const newProduct = payload.data;
        displayResult(newProduct);
        updateHashStats(payload.hash_table);

        document.getElementById('product-name').value = '';
        document.getElementById('product-description').value = '';

        // Limpa busca ativa para exibir o produto recém-indexado no catálogo
        activeSearchQuery = '';
        document.getElementById('search-input').value = '';
        document.getElementById('clear-search-btn').classList.add('hidden');
        document.getElementById('search-status').classList.add('hidden');

        if (newProduct) {
            currentProducts = [
                newProduct,
                ...currentProducts.filter(p => String(p.id) !== String(newProduct.id))
            ];
            displayProductsFeed(currentProducts, newProduct.id);
        }

        loadRecentProducts(false, true);
    } catch (error) {
        console.error('Error submitting product:', error);
        resultDiv.innerHTML = `<p style="color: red;">Erro ao cadastrar produto. Verifique se a API está em execução.</p>`;
    } finally {
        loadingDiv.classList.add('hidden');
        submitBtn.disabled = false;
    }
}

function displayResult(product) {
    const resultDiv = document.getElementById('result-content');
    const categoryColor = getCategoryColor(product.categoria);
    const tagsHtml = (product.tags || [])
        .map(tag => `<span class="tag-pill" onclick="quickSearchTag('${escapeHtml(tag)}')">#${escapeHtml(tag)}</span>`)
        .join('');

    resultDiv.innerHTML = `
        <div class="product-card" style="border-left-color: ${categoryColor}">
            <h3>Produto Indexado com Sucesso</h3>
            <p><strong>Produto:</strong> ${escapeHtml(product.nome)}</p>
            <p><strong>Categoria:</strong> <span class="badge" style="background-color: ${categoryColor}">${escapeHtml(product.categoria)}</span></p>
            <p><strong>Tags geradas pela IA:</strong></p>
            <div class="tags-list">${tagsHtml}</div>
            <p style="margin-top: 0.75rem;"><strong>Justificativa:</strong> ${escapeHtml(product.justificativa)}</p>
            <hr>
            <p><small>ID na Hash Table: #${escapeHtml(product.id ?? 'N/A')}</small></p>
        </div>
    `;
}

async function loadRecentProducts(isInitialLoad = false, isSilentSync = false) {
    const feedDiv = document.getElementById('products-feed');
    const loadBtn = document.getElementById('load-products-btn');

    if (isInitialLoad && currentProducts.length === 0) {
        feedDiv.innerHTML = '<p>Carregando catálogo...</p>';
    } else if (loadBtn && !isSilentSync) {
        loadBtn.textContent = 'Atualizando...';
        loadBtn.disabled = true;
    }

    try {
        const response = await fetch(`${EFFECTIVE_API_BASE_URL}/produtos`);
        if (!response.ok) {
            throw new Error(`HTTP error! status: ${response.status}`);
        }

        const payload = await response.json();
        currentProducts = payload.data || [];
        updateHashStats(payload.hash_table);
        displayProductsFeed(currentProducts);
    } catch (error) {
        console.error('Error loading products:', error);
        if (currentProducts.length === 0) {
            feedDiv.innerHTML = `<p style="color: red;">Erro ao carregar produtos. Verifique se o backend está ativo.</p>`;
        }
    } finally {
        if (loadBtn && !isSilentSync) {
            loadBtn.textContent = 'Atualizar';
            loadBtn.disabled = false;
        }
    }
}

async function searchProductsByTags(query) {
    const feedDiv = document.getElementById('products-feed');
    const clearBtn = document.getElementById('clear-search-btn');
    const statusDiv = document.getElementById('search-status');

    activeSearchQuery = query;
    clearBtn.classList.remove('hidden');
    feedDiv.innerHTML = '<p>Buscando na Tabela de Dispersão...</p>';

    try {
        const response = await fetch(`${EFFECTIVE_API_BASE_URL}/produtos/busca?q=${encodeURIComponent(query)}`);
        if (!response.ok) {
            throw new Error(`HTTP error! status: ${response.status}`);
        }

        const payload = await response.json();
        const results = payload.data || [];
        const searchedTags = payload.tags_buscadas || [];
        updateHashStats(payload.hash_table);

        statusDiv.classList.remove('hidden');
        statusDiv.innerHTML = `Busca por tags: <strong>${searchedTags.map(t => '#' + escapeHtml(t)).join(', ')}</strong> — ${results.length} produto(s) encontrado(s).`;

        displayProductsFeed(results, null, searchedTags);
    } catch (error) {
        console.error('Error searching products:', error);
        feedDiv.innerHTML = `<p style="color: red;">Erro ao buscar produtos por tags.</p>`;
    }
}

function quickSearchTag(tag) {
    const searchInput = document.getElementById('search-input');
    searchInput.value = tag;
    searchProductsByTags(tag);
}

function clearSearch() {
    activeSearchQuery = '';
    document.getElementById('search-input').value = '';
    document.getElementById('clear-search-btn').classList.add('hidden');
    document.getElementById('search-status').classList.add('hidden');
    loadRecentProducts(false);
}

function updateHashStats(stats) {
    const statsEl = document.getElementById('hash-stats');
    if (!statsEl || !stats) return;
    statsEl.textContent = `Hash Table: ${stats.total_produtos || 0} produto(s) | ${stats.total_tags || 0} tag(s) | ${stats.buckets_ocupados || 0}/${stats.total_buckets || 0} buckets ocupados`;
}

function displayProductsFeed(products, highlightId = null, searchedTags = []) {
    const feedDiv = document.getElementById('products-feed');

    if (!products || products.length === 0) {
        feedDiv.innerHTML = activeSearchQuery
            ? '<p>Nenhum produto encontrado para as tags pesquisadas.</p>'
            : '<p>Nenhum produto cadastrado ainda. Cadastre o primeiro ao lado!</p>';
        return;
    }

    const searchedNorm = new Set((searchedTags || []).map(normalizeTagClient));
    const fragment = document.createDocumentFragment();

    products.forEach(product => {
        const productIdStr = String(product.id);
        const categoryColor = getCategoryColor(product.categoria);
        const card = document.createElement('div');
        const isNew = highlightId !== null && productIdStr === String(highlightId);

        card.className = isNew ? 'product-card feed-card new-product-highlight' : 'product-card feed-card';
        card.style.borderLeftColor = categoryColor;

        const tagsHtml = (product.tags || []).map(tag => {
            const isMatched = searchedNorm.has(normalizeTagClient(tag));
            const pillClass = isMatched ? 'tag-pill matched' : 'tag-pill';
            return `<button type="button" class="${pillClass}" onclick="quickSearchTag('${escapeHtml(tag)}')">#${escapeHtml(tag)}</button>`;
        }).join('');

        const relevanceHtml = product.relevancia
            ? `<span>🎯 ${product.relevancia} tag(s) compatível(eis)</span>`
            : '';

        card.innerHTML = `
            <div class="feed-header">
                <span class="product-title">${escapeHtml(product.nome)}</span>
                <span class="badge" style="background-color: ${categoryColor}">${escapeHtml(product.categoria || 'Outros')}</span>
            </div>
            <p class="feed-desc">${escapeHtml(product.descricao)}</p>
            <div class="tags-list">${tagsHtml}</div>
            <div class="feed-meta">
                <span>ID: #${escapeHtml(product.id)}</span>
                ${relevanceHtml}
            </div>
        `;

        fragment.appendChild(card);
    });

    feedDiv.replaceChildren(fragment);
}

function getCategoryColor(category) {
    const c = String(category || '').toLowerCase();
    if (c.includes('calçado') || c.includes('calcado')) return '#2980b9';
    if (c.includes('esporte')) return '#27ae60';
    if (c.includes('eletrônico') || c.includes('eletronico') || c.includes('informática') || c.includes('informatica')) return '#8e44ad';
    if (c.includes('vestuário') || c.includes('vestuario')) return '#e67e22';
    if (c.includes('casa')) return '#16a085';
    if (c.includes('acessório') || c.includes('acessorio')) return '#d35400';
    if (c.includes('beleza')) return '#e84393';
    return '#607d8b';
}
