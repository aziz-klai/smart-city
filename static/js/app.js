/* Smart City — interactions de base (modales, confirmation, recherche instantanée) */
document.addEventListener('click', function (e) {
  var open = e.target.closest('[data-open]');
  if (open) {
    e.preventDefault();
    var m = document.getElementById(open.dataset.open);
    if (m) {
      var t = m.querySelector('[data-modal-title]');
      if (t && open.dataset.title) t.textContent = open.dataset.title;
      m.classList.add('open');
    }
  }
  var close = e.target.closest('[data-close]');
  if (close) { e.preventDefault(); close.closest('.modal').classList.remove('open'); }
  if (e.target.classList.contains('modal')) e.target.classList.remove('open');

  var del = e.target.closest('[data-confirm]');
  if (del && !window.confirm(del.dataset.confirm)) e.preventDefault();

  var chip = e.target.closest('[data-fill]');
  if (chip) {
    var target = document.querySelector(chip.dataset.fill);
    if (target) { target.value = chip.textContent.trim(); target.focus(); }
  }
});

document.addEventListener('keydown', function (e) {
  if (e.key === 'Escape') document.querySelectorAll('.modal.open').forEach(function (m) { m.classList.remove('open'); });
});

/* Filtrage asynchrone commun : actualise les résultats sans recharger la page. */
(function () {
  var contentSelector = '#page-content';
  var activeRequest = null;
  var searchTimer;

  function focusedControl() {
    var active = document.activeElement;
    if (!active || !active.name || !active.matches('input, select, textarea')) return null;
    return {
      name: active.name,
      type: active.type,
      start: typeof active.selectionStart === 'number' ? active.selectionStart : null,
      end: typeof active.selectionEnd === 'number' ? active.selectionEnd : null
    };
  }

  function restoreFocus(state, content) {
    if (!state) return;
    var control = Array.prototype.find.call(
      content.querySelectorAll('input, select, textarea'),
      function (item) { return item.name === state.name && item.type === state.type; }
    );
    if (!control) return;
    control.focus({ preventScroll: true });
    if (state.start !== null && typeof control.setSelectionRange === 'function') {
      control.setSelectionRange(state.start, state.end);
    }
  }

  function showFilterError(content) {
    var message = content.querySelector('[data-filter-error]');
    if (!message) {
      message = document.createElement('div');
      message.className = 'alert error';
      message.dataset.filterError = '';
      message.setAttribute('role', 'alert');
      content.prepend(message);
    }
    message.textContent = 'Impossible d’actualiser les résultats. Vérifiez votre connexion et réessayez.';
  }

  function loadContent(url, historyMode) {
    var content = document.querySelector(contentSelector);
    var target = new URL(url, window.location.href);
    if (!content || target.origin !== window.location.origin) return;

    if (activeRequest) activeRequest.abort();
    activeRequest = new AbortController();
    var request = activeRequest;
    var focusState = focusedControl();
    content.setAttribute('aria-busy', 'true');

    fetch(target.href, {
      credentials: 'same-origin',
      headers: { 'X-Requested-With': 'XMLHttpRequest' },
      signal: request.signal
    }).then(function (response) {
      if (!response.ok) throw new Error('Filter request failed: ' + response.status);
      return response.text().then(function (html) {
        return { response: response, html: html };
      });
    }).then(function (result) {
      if (activeRequest !== request) return;
      var parsed = new DOMParser().parseFromString(result.html, 'text/html');
      var updatedContent = parsed.querySelector(contentSelector);
      if (!updatedContent) {
        window.location.assign(result.response.url);
        return;
      }

      content.innerHTML = updatedContent.innerHTML;
      content.removeAttribute('aria-busy');
      document.title = parsed.title;
      if (historyMode === 'push') {
        window.history.pushState({}, '', result.response.url);
      } else if (historyMode === 'replace') {
        window.history.replaceState({}, '', result.response.url);
      }
      restoreFocus(focusState, content);
    }).catch(function (error) {
      if (error.name === 'AbortError' || activeRequest !== request) return;
      content.removeAttribute('aria-busy');
      showFilterError(content);
      console.error(error);
    });
  }

  function filterUrl(form) {
    var target = new URL(form.action || window.location.href, window.location.href);
    target.search = new URLSearchParams(new FormData(form)).toString();
    return target.href;
  }

  function isIgnoredControl(control) {
    return control.matches('[data-async-ignore]');
  }

  function scheduleFilter(form, historyMode) {
    window.clearTimeout(searchTimer);
    searchTimer = window.setTimeout(function () {
      loadContent(filterUrl(form), historyMode);
    }, 300);
  }

  document.addEventListener('submit', function (event) {
    var form = event.target.closest('form[data-async-filter]');
    if (!form || (event.submitter && event.submitter.hasAttribute('formaction'))) return;
    event.preventDefault();
    window.clearTimeout(searchTimer);
    loadContent(filterUrl(form), 'push');
  });

  document.addEventListener('input', function (event) {
    var form = event.target.closest('form[data-async-filter]');
    if (!form || isIgnoredControl(event.target)) return;
    if (!event.target.matches('input:not([type="hidden"]):not([type="submit"]):not([type="button"]):not([type="reset"]):not([type="file"]), textarea')) return;
    scheduleFilter(form, 'replace');
  });

  document.addEventListener('click', function (event) {
    var link = event.target.closest('a[href]');
    if (!link || link.target || link.hasAttribute('download')) return;
    var inFilterForm = link.closest('form[data-async-filter]');
    var inPagination = link.closest('#page-content .pagination, #page-content .pager');
    var isFilterReset = link.matches('[data-async-filter-reset]');
    if (!inFilterForm && !inPagination && !isFilterReset) return;

    var target = new URL(link.href, window.location.href);
    if (target.origin !== window.location.origin || target.hash === '#' || link.getAttribute('href') === '#') return;
    event.preventDefault();
    window.clearTimeout(searchTimer);
    loadContent(target.href, 'push');
  });

  window.addEventListener('popstate', function () {
    loadContent(window.location.href, 'none');
  });
})();

/* Nom du fichier choisi dans la zone de dépôt */
document.querySelectorAll('.drop input[type=file]').forEach(function (inp) {
  inp.addEventListener('change', function () {
    var label = inp.closest('.drop').querySelector('[data-file-name]');
    if (label && inp.files.length) label.textContent = inp.files[0].name;
  });
});
