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
        const texto = document.getElementById('product-input').value.trim();
        if (!texto) return;

        await submitProduct(texto);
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

    document.addEventListener('click', (e) => {
        const tagBtn = e.target.closest('.tag-pill[data-tag]');
        if (tagBtn) {
            quickSearchTag(tagBtn.getAttribute('data-tag'));
        }
    });

    loadRecentProducts(true);
});

async function submitProduct(texto) {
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
            body: JSON.stringify({ texto })
        });

        if (!response.ok) {
            throw new Error(`HTTP error! status: ${response.status}`);
        }

        const payload = await response.json();
        const newProduct = payload.data;
        displayResult(newProduct);
        updateCatalogStats(payload.hash_table);

        document.getElementById('product-input').value = '';

        // Limpa busca ativa para exibir o produto recém-adicionado na vitrine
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
        resultDiv.innerHTML = `
            <div class="error-alert">
                Não foi possível cadastrar o produto agora. Tente novamente em instantes.
            </div>
        `;
    } finally {
        loadingDiv.classList.add('hidden');
        submitBtn.disabled = false;
    }
}

function displayResult(product) {
    const resultDiv = document.getElementById('result-content');
    const theme = getCategoryTheme(product.categoria);
    const tagsHtml = (product.tags || [])
        .map(tag => `<button type="button" class="tag-pill" data-tag="${escapeHtml(tag)}">${escapeHtml(tag)}</button>`)
        .join('');

    resultDiv.innerHTML = `
        <div class="success-card">
            <div class="success-card-header">
                <svg width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
                    <path d="M22 11.08V12a10 10 0 1 1-5.93-9.14"></path>
                    <polyline points="22 4 12 14.01 9 11.01"></polyline>
                </svg>
                <span>Produto adicionado à vitrine!</span>
            </div>
            <h3>${escapeHtml(product.nome)}</h3>
            <p>
                <span class="badge" style="background-color: ${theme.bg}; color: ${theme.text};">${escapeHtml(product.categoria || 'Geral')}</span>
            </p>
            ${product.justificativa ? `<p>${escapeHtml(product.justificativa)}</p>` : ''}
            ${tagsHtml ? `<div class="tags-label">Palavras-chave do produto:</div><div class="tags-list">${tagsHtml}</div>` : ''}
        </div>
    `;
}

async function loadRecentProducts(isInitialLoad = false, isSilentSync = false) {
    const feedDiv = document.getElementById('products-feed');
    const loadBtn = document.getElementById('load-products-btn');
    const loadBtnText = loadBtn ? loadBtn.querySelector('span') : null;

    if (isInitialLoad && currentProducts.length === 0) {
        feedDiv.innerHTML = '<div class="state-box"><p>Carregando produtos da loja...</p></div>';
    } else if (loadBtn && !isSilentSync) {
        if (loadBtnText) loadBtnText.textContent = 'Atualizando...';
        loadBtn.disabled = true;
    }

    try {
        const response = await fetch(`${EFFECTIVE_API_BASE_URL}/produtos`);
        if (!response.ok) {
            throw new Error(`HTTP error! status: ${response.status}`);
        }

        const payload = await response.json();
        currentProducts = payload.data || [];
        updateCatalogStats(payload.hash_table);
        displayProductsFeed(currentProducts);
    } catch (error) {
        console.error('Error loading products:', error);
        const statsEl = document.getElementById('hash-stats');
        if (statsEl && currentProducts.length === 0) {
            statsEl.textContent = 'Vitrine indisponível';
        }
        if (currentProducts.length === 0) {
            feedDiv.innerHTML = `
                <div class="state-box state-box-error">
                    <h3>Vitrine temporariamente indisponível</h3>
                    <p>Não foi possível carregar os produtos no momento. Tente novamente em instantes.</p>
                    <button type="button" class="btn secondary-btn" onclick="loadRecentProducts(true)">Tentar novamente</button>
                </div>
            `;
        }
    } finally {
        if (loadBtn && !isSilentSync) {
            if (loadBtnText) loadBtnText.textContent = 'Atualizar';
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
    feedDiv.innerHTML = '<div class="state-box"><p>Buscando produtos...</p></div>';

    try {
        const response = await fetch(`${EFFECTIVE_API_BASE_URL}/produtos/busca?q=${encodeURIComponent(query)}`);
        if (!response.ok) {
            throw new Error(`HTTP error! status: ${response.status}`);
        }

        const payload = await response.json();
        const results = payload.data || [];
        const searchedTags = payload.tags_buscadas || [];
        updateCatalogStats(payload.hash_table);

        statusDiv.classList.remove('hidden');
        const termsText = searchedTags.map(t => escapeHtml(t)).join(', ');
        statusDiv.innerHTML = `Resultados para <strong>${termsText}</strong> — ${results.length} produto(s) encontrado(s).`;

        displayProductsFeed(results, null, searchedTags);
    } catch (error) {
        console.error('Error searching products:', error);
        feedDiv.innerHTML = `
            <div class="state-box state-box-error">
                <h3>Erro na busca</h3>
                <p>Não foi possível pesquisar os produtos no momento. Tente novamente.</p>
            </div>
        `;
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

function updateCatalogStats(stats) {
    const statsEl = document.getElementById('hash-stats');
    if (!statsEl || !stats) return;
    const total = stats.total_produtos || 0;
    const label = total === 1 ? '1 produto disponível' : `${total} produtos disponíveis`;
    statsEl.textContent = label;
}

function displayProductsFeed(products, highlightId = null, searchedTags = []) {
    const feedDiv = document.getElementById('products-feed');

    if (!products || products.length === 0) {
        feedDiv.innerHTML = activeSearchQuery
            ? '<div class="state-box"><h3>Nenhum produto encontrado</h3><p>Tente buscar por outra palavra-chave ou limpe o filtro para ver toda a vitrine.</p></div>'
            : '<div class="state-box"><h3>Sua vitrine ainda está vazia</h3><p>Adicione o primeiro produto no formulário ao lado para começar.</p></div>';
        return;
    }

    const searchedNorm = new Set((searchedTags || []).map(normalizeTagClient));
    const fragment = document.createDocumentFragment();

    products.forEach(product => {
        const productIdStr = String(product.id);
        const theme = getCategoryTheme(product.categoria);
        const card = document.createElement('article');
        const isNew = highlightId !== null && productIdStr === String(highlightId);

        card.className = isNew ? 'product-card new-product-highlight' : 'product-card';
        card.style.borderTopColor = theme.accent;

        const tagsHtml = (product.tags || []).map(tag => {
            const isMatched = searchedNorm.has(normalizeTagClient(tag));
            const pillClass = isMatched ? 'tag-pill matched' : 'tag-pill';
            return `<button type="button" class="${pillClass}" data-tag="${escapeHtml(tag)}">${escapeHtml(tag)}</button>`;
        }).join('');

        const relevanceHtml = product.relevancia
            ? `<span class="match-badge">Combina com sua busca (${product.relevancia})</span>`
            : '';

        const nome = (product.nome || '').trim();
        const descricao = (product.descricao || '').trim();
        const isTruncatedPrefix = nome.endsWith('...') && descricao.startsWith(nome.slice(0, -3));
        const titleText = isTruncatedPrefix ? descricao : (nome || descricao);
        const showSeparateDesc = !isTruncatedPrefix && descricao && descricao !== nome;

        card.innerHTML = `
            <div>
                <div class="feed-header">
                    <h3 class="product-title">${escapeHtml(titleText)}</h3>
                    <span class="badge" style="background-color: ${theme.bg}; color: ${theme.text};">${escapeHtml(product.categoria || 'Geral')}</span>
                </div>
                ${showSeparateDesc ? `<p class="feed-desc">${escapeHtml(descricao)}</p>` : ''}
            </div>
            <div>
                <div class="tags-list">${tagsHtml}</div>
                <div class="feed-meta">
                    <span>Ref. #${escapeHtml(product.id)}</span>
                    ${relevanceHtml}
                </div>
            </div>
        `;

        fragment.appendChild(card);
    });

    feedDiv.replaceChildren(fragment);
}

function getCategoryTheme(category) {
    const c = String(category || '').toLowerCase();
    if (c.includes('calçado') || c.includes('calcado')) {
        return { accent: '#2563eb', bg: '#dbeafe', text: '#1e40af' };
    }
    if (c.includes('esporte')) {
        return { accent: '#10b981', bg: '#d1fae5', text: '#065f46' };
    }
    if (c.includes('eletrônico') || c.includes('eletronico') || c.includes('informática') || c.includes('informatica')) {
        return { accent: '#7c3aed', bg: '#ede9fe', text: '#5b21b6' };
    }
    if (c.includes('vestuário') || c.includes('vestuario')) {
        return { accent: '#f59e0b', bg: '#fef3c7', text: '#92400e' };
    }
    if (c.includes('casa')) {
        return { accent: '#0d9488', bg: '#ccfbf1', text: '#115e59' };
    }
    if (c.includes('acessório') || c.includes('acessorio')) {
        return { accent: '#ea580c', bg: '#ffedd5', text: '#9a3412' };
    }
    if (c.includes('beleza')) {
        return { accent: '#ec4899', bg: '#fce7f3', text: '#9d174d' };
    }
    return { accent: '#64748b', bg: '#f1f5f9', text: '#334155' };
}
