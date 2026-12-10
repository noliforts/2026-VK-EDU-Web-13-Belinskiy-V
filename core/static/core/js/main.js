function getCookie(name) {
    let cookieValue = null;
    if (document.cookie && document.cookie !== '') {
        const cookies = document.cookie.split(';');
        for (let i = 0; i < cookies.length; i++) {
            const cookie = cookies[i].trim();
            if (cookie.substring(0, name.length + 1) === (name + '=')) {
                cookieValue = decodeURIComponent(cookie.substring(name.length + 1));
                break;
            }
        }
    }
    return cookieValue;
}

function escapeHtml(str) {
    const div = document.createElement('div');
    div.textContent = str == null ? '' : String(str);
    return div.innerHTML;
}

async function parseErrorMessage(response, fallbackMessage) {
    const contentType = response.headers.get('content-type') || '';
    if (contentType.includes('application/json')) {
        const data = await response.json();
        return data.error || fallbackMessage;
    }
    if (response.status === 403) return 'Доступ запрещён (или устарел CSRF-токен). Обновите страницу.';
    if (response.status === 404) return 'Объект не найден.';
    if (response.status >= 500) return 'Ошибка сервера. Попробуйте позже.';
    return `${fallbackMessage} (HTTP ${response.status})`;
}

function buildAnswerCardElement(data, opts) {
    const card = document.createElement('div');
    card.className = 'question';
    card.id = `answer-${data.id}`;

    const ratingHtml = opts.isAuthenticated
        ? `<a href="#" class="vote-btn" data-vote="like">+</a>
           <span class="rating-value">${escapeHtml(data.rating)}</span>
           <a href="#" class="vote-btn" data-vote="dislike">−</a>`
        : `<span class="vote-disabled" title="Войдите, чтобы проголосовать">+</span>
           <span class="rating-value">${escapeHtml(data.rating)}</span>
           <span class="vote-disabled" title="Войдите, чтобы проголосовать">−</span>`;

    let correctHtml = '';
    if (opts.isQuestionAuthor) {
        const checkedAttr = data.is_correct ? ' checked' : '';
        correctHtml = `<label>
            <input type="checkbox" class="correct-answer-checkbox" data-question-id="${escapeHtml(opts.questionId)}" data-answer-id="${escapeHtml(data.id)}"${checkedAttr}>
            Верный ответ
        </label>`;
    } else if (data.is_correct) {
        correctHtml = '<div><b>✓ Верный ответ</b></div>';
    }

    card.innerHTML = `
        <div class="question-bar"></div>
        <div class="question-date">${escapeHtml(data.date)}</div>
        <div class="question-row">
            <div class="question-left">
                <img src="${escapeHtml(data.author_avatar)}" alt="avatar">
                <div><b>${escapeHtml(data.author_name)}</b></div>
                <div class="rank">${escapeHtml(data.author_rank)}</div>
                <div class="rating" data-target="answer" data-id="${escapeHtml(data.id)}">
                    ${ratingHtml}
                </div>
            </div>
            <div class="question-body">
                <p>${escapeHtml(data.text)}</p>
                ${correctHtml}
            </div>
        </div>
    `;
    return card;
}

document.addEventListener('DOMContentLoaded', () => {
    const csrftoken = getCookie('csrftoken');

    // 1. AJAX Лайки и дизлайки (через делегирование для работы и на динамических ответах из WS)
    document.addEventListener('click', async (e) => {
        const btn = e.target.closest('.vote-btn');
        if (!btn) return;
        e.preventDefault();

        const ratingContainer = btn.closest('.rating');
        if (!ratingContainer) return;

        const target = ratingContainer.dataset.target || 'question';
        const itemId = ratingContainer.dataset.id;
        const voteType = btn.dataset.vote;

        const url = target === 'question'
            ? `/question/${itemId}/vote/`
            : `/answer/${itemId}/vote/`;

        try {
            const formData = new FormData();
            formData.append('type', voteType);

            const response = await fetch(url, {
                method: 'POST',
                headers: { 'X-CSRFToken': csrftoken },
                body: formData,
            });

            if (response.status === 401) {
                alert('Войдите на сайт, чтобы голосовать!');
                return;
            }
            if (!response.ok) {
                alert(await parseErrorMessage(response, 'Ошибка при сохранении оценки.'));
                return;
            }

            const data = await response.json();
            if (data.status === 'ok') {
                const valSpan = ratingContainer.querySelector('.rating-value');
                if (valSpan) valSpan.textContent = data.new_rating;
                const wasActive = btn.classList.contains('active');
                ratingContainer.querySelectorAll('.vote-btn').forEach(b => b.classList.remove('active'));
                if (!wasActive) btn.classList.add('active');
            } else {
                alert(data.error || 'Ошибка при сохранении оценки.');
            }
        } catch (err) {
            console.error(err);
            alert('Не удалось отправить голос. Проверьте соединение.');
        }
    });

    // 2. AJAX Выбор правильного ответа
    document.addEventListener('change', async (e) => {
        const checkbox = e.target.closest('.correct-answer-checkbox');
        if (!checkbox) return;

        const questionId = checkbox.dataset.questionId;
        const answerId = checkbox.dataset.answerId;
        const url = `/question/${questionId}/correct_answer/`;

        try {
            const formData = new FormData();
            formData.append('answer_id', answerId);

            const response = await fetch(url, {
                method: 'POST',
                headers: { 'X-CSRFToken': csrftoken },
                body: formData,
            });

            if (response.status === 401) {
                alert('Войдите на сайт!');
                checkbox.checked = !checkbox.checked;
                return;
            }
            if (response.status === 403) {
                alert(await parseErrorMessage(response, 'Только автор вопроса может выбирать верный ответ!'));
                checkbox.checked = !checkbox.checked;
                return;
            }
            if (!response.ok) {
                alert(await parseErrorMessage(response, 'Ошибка при изменении статуса ответа.'));
                checkbox.checked = !checkbox.checked;
                return;
            }

            const data = await response.json();
            if (data.status === 'ok') {
                document.querySelectorAll('.correct-answer-checkbox').forEach((cb) => {
                    if (cb !== checkbox) cb.checked = false;
                });
                checkbox.checked = data.is_correct;
            } else {
                alert(data.error || 'Ошибка при изменении статуса ответа.');
                checkbox.checked = !checkbox.checked;
            }
        } catch (err) {
            console.error(err);
            alert('Ошибка соединения.');
            checkbox.checked = !checkbox.checked;
        }
    });

    // 3. Полнотекстовый поиск с подсказками и debounce (300 мс)
    const searchInput = document.getElementById('search-input');
    const suggestionsList = document.getElementById('search-suggestions');
    if (searchInput && suggestionsList) {
        let debounceTimer = null;
        let abortController = null;

        const hideSuggestions = () => {
            suggestionsList.hidden = true;
            suggestionsList.innerHTML = '';
        };

        searchInput.addEventListener('input', () => {
            clearTimeout(debounceTimer);
            const query = searchInput.value.trim();
            if (query.length < 2) {
                if (abortController) abortController.abort();
                hideSuggestions();
                return;
            }

            debounceTimer = setTimeout(async () => {
                if (abortController) abortController.abort();
                abortController = new AbortController();

                try {
                    const resp = await fetch(`/api/search/?q=${encodeURIComponent(query)}`, {
                        signal: abortController.signal,
                    });
                    if (!resp.ok) return;
                    const payload = await resp.json();
                    const items = payload.results || [];
                    if (!items.length) {
                        suggestionsList.innerHTML = '<li class="search-empty">Ничего не найдено</li>';
                    } else {
                        suggestionsList.innerHTML = items
                            .map((item) => `<li><a href="${escapeHtml(item.url)}">${escapeHtml(item.title)}</a></li>`)
                            .join('');
                    }
                    suggestionsList.hidden = false;
                } catch (err) {
                    if (err.name !== 'AbortError') console.error(err);
                }
            }, 300);
        });

        document.addEventListener('click', (e) => {
            if (!e.target.closest('.search-box')) hideSuggestions();
        });

        searchInput.addEventListener('keydown', (e) => {
            if (e.key === 'Escape') hideSuggestions();
        });
    }

    // 4. Real-time обновление ответов через Centrifugo
    const answersList = document.getElementById('answers-list');
    if (answersList && window.Centrifuge) {
        const wsUrl = answersList.dataset.wsUrl;
        const wsToken = answersList.dataset.wsToken;
        const wsChannel = answersList.dataset.wsChannel;
        const currentPage = parseInt(answersList.dataset.currentPage || '1', 10);
        const questionId = answersList.dataset.questionId;
        const isQuestionAuthor = answersList.dataset.isQuestionAuthor === 'true';
        const isAuthenticated = answersList.dataset.isAuthenticated === 'true';

        if (wsUrl && wsChannel) {
            const centrifuge = new window.Centrifuge(wsUrl, wsToken ? { token: wsToken } : {});
            const sub = centrifuge.newSubscription(wsChannel);

            sub.on('publication', (ctx) => {
                const data = ctx.data;
                if (!data || !data.id) return;

                const countEl = document.getElementById('question-answers-count');
                if (countEl && data.answers_count != null) {
                    countEl.textContent = data.answers_count;
                }

                if (currentPage === 1) {
                    if (document.getElementById(`answer-${data.id}`)) return;
                    const emptyMsg = document.getElementById('no-answers-msg');
                    if (emptyMsg) emptyMsg.remove();

                    const card = buildAnswerCardElement(data, {
                        questionId,
                        isQuestionAuthor,
                        isAuthenticated,
                    });
                    answersList.prepend(card);
                } else {
                    alert(`К вопросу добавлен новый ответ от ${data.author_name}! Перейдите на первую страницу ответов, чтобы прочитать его.`);
                }
            });

            sub.subscribe();
            centrifuge.connect();
        }
    }
});
