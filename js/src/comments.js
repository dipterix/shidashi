/**
 * Shidashi UI Commenting & Tagging Controller
 *
 * VS Code / Claude Code plan-review style commenting for Shiny UIs:
 * - Drag-select any UI content -> floating "Comment" button -> inline composer
 * - Element Picker mode (Alt+Shift+C or toolbar) for plots, threeBrain
 *   WebGPU/WebGL2 canvases, tables, cards, and Shiny widgets
 * - Choose existing tags or create new tags inline
 * - Non-destructive highlights (CSS Custom Highlight API + overlay fallback)
 * - Edit & re-save any saved comment at any time (inline popover or panel)
 * - Extracts visible UI content (HTML + Markdown), selection screenshot.png,
 *   visible figure attachments, visible tables, and covered Shiny elements
 */

import $ from 'jquery';
import {
  buildCssSelector,
  captureCanvasesBatch,
  captureSelectionScreenshot,
  extractVisibleContent,
  extractVisibleFigures,
  extractVisibleTables,
  getEffectiveRect,
  isElementVisible,
  targetCoversElement,
} from './dom-capture.js';

// Inline SVGs (zero Font Awesome or Bootstrap JS runtime dependency)
const ICONS = {
  comment:
    '<svg viewBox="0 0 16 16" width="14" height="14" fill="currentColor" aria-hidden="true"><path d="M2.678 11.894a1 1 0 0 1 .287.801 11 11 0 0 1-.398 2c1.395-.323 2.247-.697 2.634-.893a1 1 0 0 1 .71-.074A8 8 0 0 0 8 14c3.996 0 7-2.807 7-6s-3.004-6-7-6-7 2.808-7 6c0 1.468.617 2.83 1.678 3.894m-.493 3.905a22 22 0 0 1-.713.129c-.2.032-.352-.176-.273-.362a10 10 0 0 0 .244-.637l.003-.01c.248-.72.45-1.548.524-2.319C.743 11.37 0 9.76 0 8c0-3.866 3.582-7 8-7s8 3.134 8 7-3.582 7-8 7a9 9 0 0 1-2.347-.306c-.52.263-1.639.742-3.468 1.105"/></svg>',
  picker:
    '<svg viewBox="0 0 16 16" width="14" height="14" fill="currentColor" aria-hidden="true"><path d="M8.5 1a.5.5 0 0 0-1 0v1.025A6 6 0 0 0 2.025 7.5H1a.5.5 0 0 0 0 1h1.025A6 6 0 0 0 7.5 13.975V15a.5.5 0 0 0 1 0v-1.025A6 6 0 0 0 13.975 8.5H15a.5.5 0 0 0 0-1h-1.025A6 6 0 0 0 8.5 2.025zm-1 2.05V4.5a.5.5 0 0 0 1 0V3.05a5 5 0 0 1 4.45 4.45H11.5a.5.5 0 0 0 0 1h1.45a5 5 0 0 1-4.45 4.45V11.5a.5.5 0 0 0-1 0v1.45a5 5 0 0 1-4.45-4.45H4.5a.5.5 0 0 0 0-1H3.05A5 5 0 0 1 7.5 3.05"/><circle cx="8" cy="8" r="1.5"/></svg>',
  close:
    '<svg viewBox="0 0 16 16" width="14" height="14" fill="currentColor" aria-hidden="true"><path d="M2.146 2.854a.5.5 0 1 1 .708-.708L8 7.293l5.146-5.147a.5.5 0 0 1 .708.708L8.707 8l5.147 5.146a.5.5 0 0 1-.708.708L8 8.707l-5.146 5.147a.5.5 0 0 1-.708-.708L7.293 8z"/></svg>',
  edit:
    '<svg viewBox="0 0 16 16" width="12" height="12" fill="currentColor" aria-hidden="true"><path d="M12.146.146a.5.5 0 0 1 .708 0l3 3a.5.5 0 0 1 0 .708l-10 10a.5.5 0 0 1-.168.11l-5 2a.5.5 0 0 1-.65-.65l2-5a.5.5 0 0 1 .11-.168zM11.207 2.5 13.5 4.793 14.793 3.5 12.5 1.207zm1.586 3L10.5 3.207 4 9.707V10h.5a.5.5 0 0 1 .5.5v.5h.5a.5.5 0 0 1 .5.5v.5h.293z"/></svg>',
  check:
    '<svg viewBox="0 0 16 16" width="12" height="12" fill="currentColor" aria-hidden="true"><path d="M13.854 3.646a.5.5 0 0 1 0 .708l-7 7a.5.5 0 0 1-.708 0l-3.5-3.5a.5.5 0 1 1 .708-.708L6.5 10.293l6.646-6.647a.5.5 0 0 1 .708 0"/></svg>',
  trash:
    '<svg viewBox="0 0 16 16" width="12" height="12" fill="currentColor" aria-hidden="true"><path d="M5.5 5.5A.5.5 0 0 1 6 6v6a.5.5 0 0 1-1 0V6a.5.5 0 0 1 .5-.5m2.5 0a.5.5 0 0 1 .5.5v6a.5.5 0 0 1-1 0V6a.5.5 0 0 1 .5-.5m3 .5a.5.5 0 0 0-1 0v6a.5.5 0 0 0 1 0z"/><path d="M14.5 3a1 1 0 0 1-1 1H13v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V4h-.5a1 1 0 0 1-1-1V2a1 1 0 0 1 1-1H6a1 1 0 0 1 1-1h2a1 1 0 0 1 1 1h3.5a1 1 0 0 1 1 1zM4.118 4 4 4.059V13a1 1 0 0 0 1 1h6a1 1 0 0 0 1-1V4.059L11.882 4zM2.5 3h11V2h-11z"/></svg>',
  jump:
    '<svg viewBox="0 0 16 16" width="12" height="12" fill="currentColor" aria-hidden="true"><path fill-rule="evenodd" d="M8.636 3.5a.5.5 0 0 0-.5-.5H1.5A1.5 1.5 0 0 0 0 4.5v10A1.5 1.5 0 0 0 1.5 16h10a1.5 1.5 0 0 0 1.5-1.5V7.864a.5.5 0 0 0-1 0V14.5a.5.5 0 0 1-.5.5h-10a.5.5 0 0 1-.5-.5v-10a.5.5 0 0 1 .5-.5h6.636a.5.5 0 0 0 .5-.5"/><path fill-rule="evenodd" d="M16 .5a.5.5 0 0 0-.5-.5h-5a.5.5 0 0 0 0 1h3.793L6.146 9.146a.5.5 0 1 0 .708.708L15 1.707V5.5a.5.5 0 0 0 1 0z"/></svg>',
};

function escapeHtml(str) {
  const div = document.createElement('div');
  div.textContent = str == null ? '' : String(str);
  return div.innerHTML;
}

function normalizeTag(tag) {
  return String(tag || '').replace(/\s+/g, ' ').trim().slice(0, 64);
}

/**
 * Deterministic pleasant hue for a tag badge.
 */
function tagHue(tag) {
  let h = 2166136261;
  const s = String(tag || '').toLowerCase();
  for (let i = 0; i < s.length; i++) {
    h ^= s.charCodeAt(i);
    h = Math.imul(h, 16777619);
  }
  return Math.abs(h) % 360;
}

/**
 * Build W3C-style text quote anchor { prefix, exact, suffix } within container.
 */
function buildTextQuote(range, container) {
  if (!(range instanceof Range)) return null;
  const exact = range.toString().trim();
  if (!exact) return null;
  const full = (container?.textContent || '').replace(/\s+/g, ' ');
  const needle = exact.replace(/\s+/g, ' ').slice(0, 200);
  const idx = full.indexOf(needle);
  if (idx === -1) {
    return { prefix: '', exact: needle, suffix: '' };
  }
  return {
    prefix: full.slice(Math.max(0, idx - 32), idx),
    exact: needle,
    suffix: full.slice(idx + needle.length, idx + needle.length + 32),
  };
}

/**
 * Try to find a DOM Range matching `textQuote` inside `container`.
 */
function locateTextQuoteRange(container, textQuote) {
  if (!container || !textQuote || !textQuote.exact) return null;
  const target = textQuote.exact;
  const walker = document.createTreeWalker(container, NodeFilter.SHOW_TEXT, null);
  const segments = [];
  let joined = '';
  let node;
  while ((node = walker.nextNode())) {
    if (!node.parentElement || !isElementVisible(node.parentElement)) continue;
    const raw = node.nodeValue || '';
    if (!raw) continue;
    segments.push({ node, start: joined.length, end: joined.length + raw.length });
    joined += raw;
  }
  if (!joined) return null;

  // Try exact match first, then normalized whitespace match
  let matchIdx = -1;
  if (textQuote.prefix) {
    const withPrefix = textQuote.prefix + target;
    const pIdx = joined.indexOf(withPrefix);
    if (pIdx !== -1) matchIdx = pIdx + textQuote.prefix.length;
  }
  if (matchIdx === -1) {
    matchIdx = joined.indexOf(target);
  }
  if (matchIdx === -1) return null;

  const matchEnd = matchIdx + target.length;
  let startSeg = null;
  let endSeg = null;
  for (const seg of segments) {
    if (!startSeg && seg.end > matchIdx) startSeg = seg;
    if (seg.start < matchEnd) endSeg = seg;
  }
  if (!startSeg || !endSeg) return null;

  try {
    const range = document.createRange();
    range.setStart(startSeg.node, Math.max(0, matchIdx - startSeg.start));
    range.setEnd(
      endSeg.node,
      Math.min(endSeg.node.nodeValue.length, matchEnd - endSeg.start)
    );
    return range;
  } catch (e) {
    return null;
  }
}

/**
 * Extract all visible Shiny inputs and outputs covered by `target` (Range or Element),
 * plus password input IDs on the page so the server can redact sensitive inputs.
 */
function extractCoveredShinyElements(target) {
  const inputsMap = new Map();
  const outputsMap = new Map();

  const relationOf = (el) => {
    if (!(target instanceof Range)) {
      if (target === el) return 'exact';
      if (target.contains(el)) return 'contains';
      if (el.contains(target)) return 'inside';
      return 'intersects';
    }
    const anc =
      target.commonAncestorContainer.nodeType === Node.ELEMENT_NODE
        ? target.commonAncestorContainer
        : target.commonAncestorContainer.parentElement;
    if (el === anc) return 'exact';
    if (anc && el.contains(anc)) return 'inside';
    return 'intersects';
  };

  const findLabel = (inputEl, containerEl) => {
    if (inputEl.id) {
      const explicit = document.querySelector(`label[for="${CSS.escape(inputEl.id)}"]`);
      if (explicit) return (explicit.textContent || '').trim();
    }
    const container = containerEl || inputEl.closest('.shiny-input-container');
    if (container) {
      const lbl = container.querySelector('label.control-label, label.form-label, label');
      if (lbl) return (lbl.textContent || '').trim();
    }
    return inputEl.getAttribute('aria-label') || inputEl.getAttribute('title') || '';
  };

  const getBindingName = (el, key) => {
    try {
      const b = $(el).data(key);
      if (b && b.name) return String(b.name);
    } catch (e) {
      /* ignore */
    }
    return '';
  };

  const recordInput = (inputEl, containerEl) => {
    if (!inputEl || inputEl.closest('.shidashi-comment-ui')) return;
    // The hidden <input> inside slider/selectize has a visible .shiny-input-container
    const visibleHost =
      (containerEl && isElementVisible(containerEl)) || isElementVisible(inputEl);
    if (!visibleHost) return;

    const domId = inputEl.id || '';
    const key = domId || buildCssSelector(inputEl);
    if (inputsMap.has(key)) return;

    const isPassword =
      inputEl.tagName === 'INPUT' &&
      (inputEl.getAttribute('type') || '').toLowerCase() === 'password';

    const binding =
      getBindingName(inputEl, 'shiny-input-binding') ||
      (inputEl.getAttribute('role') === 'tablist' ? 'shidashi.cardTabset' : '');

    inputsMap.set(key, {
      dom_id: domId,
      kind: 'input',
      relation: relationOf(containerEl || inputEl),
      binding,
      tag_name: inputEl.tagName.toLowerCase(),
      label: findLabel(inputEl, containerEl),
      css_selector: buildCssSelector(inputEl),
      is_password: isPassword,
    });
  };

  // Inspect containers + bound inputs + shidashi tablists
  document
    .querySelectorAll('.shiny-input-container, .shiny-bound-input, .card-tabs [role="tablist"][id]')
    .forEach((el) => {
      if (el.closest('.shidashi-comment-ui')) return;
      if (!targetCoversElement(target, el)) return;
      if (el.classList.contains('shiny-input-container')) {
        if (!isElementVisible(el)) return;
        const bound = el.querySelectorAll('.shiny-bound-input');
        if (bound.length > 0) {
          bound.forEach((b) => recordInput(b, el));
        } else {
          const inner = el.querySelector('input[id], select[id], textarea[id], button[id]');
          if (inner) recordInput(inner, el);
        }
      } else {
        recordInput(el, el.closest('.shiny-input-container'));
      }
    });

  // Inspect Shiny outputs (visible only)
  const outputSelector = [
    '.shiny-bound-output',
    '.shiny-plot-output',
    '.shiny-image-output',
    '.shiny-html-output',
    '.shiny-text-output',
    '.shiny-table-output',
    '.html-widget',
    '.threejs-brain-canvas',
    '.shidashi-progress-output',
    '.shidashi-clipboard-output',
  ].join(', ');

  document.querySelectorAll(outputSelector).forEach((el) => {
    if (el.closest('.shidashi-comment-ui')) return;
    if (!isElementVisible(el)) return;
    if (!targetCoversElement(target, el)) return;

    // For .threejs-brain-canvas nested inside an .html-widget output, prefer the id-bearing output
    const domId = el.id || el.closest('[id].shiny-bound-output, [id].html-widget')?.id || '';
    const key = domId || buildCssSelector(el);
    if (outputsMap.has(key)) return;

    const binding =
      getBindingName(el, 'shiny-output-binding') ||
      (el.classList.contains('threejs-brain-canvas') || el.querySelector('.threejs-brain-canvas')
        ? 'threeBrain.threejsBrainOutput'
        : el.classList.contains('shiny-plot-output')
          ? 'shiny.plotOutput'
          : el.classList.contains('shiny-html-output')
            ? 'shiny.htmlOutput'
            : el.classList.contains('shiny-text-output')
              ? 'shiny.textOutput'
              : el.classList.contains('html-widget')
                ? 'htmlwidget'
                : '');

    const preview = (el.innerText || el.textContent || '')
      .replace(/\s+/g, ' ')
      .trim()
      .slice(0, 300);

    outputsMap.set(key, {
      dom_id: domId,
      kind: 'output',
      relation: relationOf(el),
      binding,
      tag_name: el.tagName.toLowerCase(),
      css_selector: buildCssSelector(el),
      text_preview: preview,
      recalculating: el.classList.contains('recalculating'),
      has_error: el.classList.contains('shiny-output-error'),
    });
  });

  // Collect all password input IDs on page so server redacts them in all-inputs snapshot
  const passwordInputIds = [];
  document.querySelectorAll('input[type="password"][id]').forEach((el) => {
    if (el.id) passwordInputIds.push(el.id);
  });

  return {
    inputs: Array.from(inputsMap.values()),
    outputs: Array.from(outputsMap.values()),
    password_input_ids: passwordInputIds,
  };
}

function extractUiContext(anchorEl) {
  const card = anchorEl?.closest?.('.card');
  const cardTitle =
    card?.getAttribute('data-title') ||
    card?.querySelector('.card-title, .card-header')?.textContent?.trim() ||
    null;

  let activeTab = null;
  const tabPane = anchorEl?.closest?.('.tab-pane');
  if (tabPane && tabPane.id) {
    const tabLink = document.querySelector(
      `[aria-controls="${CSS.escape(tabPane.id)}"], [href="#${CSS.escape(tabPane.id)}"]`
    );
    if (tabLink) activeTab = (tabLink.textContent || '').trim();
  }

  return {
    url_search: window.location.search || '',
    theme: document.body.classList.contains('dark-mode') ? 'dark' : 'light',
    card_title: cardTitle ? cardTitle.slice(0, 120) : null,
    active_tab: activeTab ? activeTab.slice(0, 120) : null,
  };
}

// ============================================================================
// ShidashiComments Controller
// ============================================================================

export class ShidashiComments {
  constructor(app = null) {
    this._app = app;
    this._enabled = false;
    this._listenersBound = false;
    this._config = {
      allow_element_picker: true,
      capture_screenshot: true,
      capture_images: true,
      capture_tables: true,
      exclude_selectors: [],
      max_html_chars: 20000,
      ignore_editable: true,
    };
    this._tags = [];
    this._comments = [];

    // Active interaction state
    this._pendingTarget = null; // cloned Range or Element
    this._pendingMode = null; // 'range' | 'element'
    this._pickerActive = false;
    this._pickerHoverEl = null;
    this._panelOpen = false;
    this._panelFilter = { search: '', status: 'all', tag: '' };
    this._editingInPanelId = null;
    this._confirmDeleteId = null;
    this._selectionTimer = null;
    this._relayoutFrame = null;

    // DOM nodes created on demand
    this._floatBtn = null;
    this._popover = null;
    this._toolbar = null;
    this._panel = null;
    this._overlayLayer = null;
    this._pickerOverlay = null;
    this._pickerBadge = null;

    // Bound event handlers (for clean unbind on disable)
    this._onMouseUp = (e) => this._scheduleSelectionCheck(e);
    this._onKeyUp = (e) => this._handleKeyUp(e);
    this._onKeyDown = (e) => this._handleKeyDown(e);
    this._onSelectionChange = () => this._scheduleSelectionCheck();
    this._onMouseDownDoc = (e) => this._handleDocumentMouseDown(e);
    this._onRelayout = () => this._scheduleRelayout();
    this._onPickerMove = (e) => this._handlePickerMove(e);
    this._onPickerClick = (e) => this._handlePickerClick(e);
  }

  // ---------- Shiny transport helpers ----------

  _sendInput(name, value) {
    const send = (shiny) => {
      if (shiny && typeof shiny.setInputValue === 'function') {
        shiny.setInputValue(name, value, { priority: 'event' });
      }
    };
    if (this._app && typeof this._app.ensureShiny === 'function') {
      this._app.ensureShiny(send);
    } else if (window.Shiny) {
      send(window.Shiny);
    }
  }

  notifyReady() {
    this._sendInput('@shidashi_comments_ready@', {
      timestamp: Date.now(),
      has_shidashi: !!this._app,
    });
  }

  // ---------- Server message handlers ----------

  configure(params = {}) {
    const enable = params.enabled !== false;
    this._config = {
      allow_element_picker: params.allow_element_picker !== false,
      capture_screenshot: params.capture_screenshot !== false,
      capture_images: params.capture_images !== false,
      capture_tables: params.capture_tables !== false,
      exclude_selectors: Array.isArray(params.exclude_selectors)
        ? params.exclude_selectors
        : [],
      max_html_chars: Number(params.max_html_chars) || 20000,
      ignore_editable: params.ignore_editable !== false,
    };

    if (Array.isArray(params.tags)) {
      this._tags = this._dedupeTags(params.tags);
    }
    if (Array.isArray(params.comments)) {
      this._comments = params.comments;
    }

    if (enable) {
      this.enable();
    } else {
      this.disable();
    }
  }

  sync(params = {}) {
    if (Array.isArray(params.tags)) {
      this._tags = this._dedupeTags(params.tags);
    }
    if (Array.isArray(params.comments)) {
      this._comments = params.comments;
    }
    if (!this._enabled) return;

    this._updateToolbarBadge();
    this._renderHighlights();
    if (this._panelOpen) {
      this._renderPanel();
    }
  }

  enable() {
    if (!this._enabled) {
      this._enabled = true;
      this._mountUi();
      this._bindListeners();
    }
    this._updateToolbarVisibility();
    this._updateToolbarBadge();
    this._renderHighlights();
    if (this._panelOpen) this._renderPanel();
  }

  disable() {
    this._enabled = false;
    this._exitPickerMode();
    this._hideFloatButton();
    this._closePopover();
    this._closePanel();
    this._unbindListeners();
    this._unmountUi();
  }

  _dedupeTags(tags) {
    const seen = new Set();
    const out = [];
    for (const raw of tags) {
      const t = normalizeTag(raw);
      if (!t) continue;
      const key = t.toLowerCase();
      if (seen.has(key)) continue;
      seen.add(key);
      out.push(t);
    }
    return out;
  }

  // ---------- Lifecycle & DOM mounting ----------

  _mountUi() {
    if (!this._overlayLayer) {
      this._overlayLayer = document.createElement('div');
      this._overlayLayer.className = 'shidashi-comment-ui shidashi-comment-overlays';
      document.body.appendChild(this._overlayLayer);
    }

    if (!this._floatBtn) {
      const btn = document.createElement('button');
      btn.type = 'button';
      btn.className = 'shidashi-comment-ui shidashi-comment-float-btn';
      btn.innerHTML = `${ICONS.comment}<span>Comment</span>`;
      btn.style.display = 'none';
      // mousedown preventDefault preserves browser text selection!
      btn.addEventListener('mousedown', (e) => {
        e.preventDefault();
        e.stopPropagation();
      });
      btn.addEventListener('click', (e) => {
        e.preventDefault();
        e.stopPropagation();
        this._openCreatePopoverFromPending();
      });
      document.body.appendChild(btn);
      this._floatBtn = btn;
    }

    if (!this._toolbar) {
      this._toolbar = document.createElement('div');
      this._toolbar.className = 'shidashi-comment-ui shidashi-comment-toolbar';
      this._toolbar.innerHTML = `
        <button type="button" class="shidashi-comment-tool-btn shidashi-comment-picker-btn"
                title="Comment on UI element (Alt+Shift+C)" aria-label="Pick element to comment">
          ${ICONS.picker}
        </button>
        <button type="button" class="shidashi-comment-tool-btn shidashi-comment-panel-btn"
                title="Show comments" aria-label="Toggle comments panel">
          ${ICONS.comment}
          <span class="shidashi-comment-count-badge">0</span>
        </button>
      `;

      this._toolbar
        .querySelector('.shidashi-comment-picker-btn')
        .addEventListener('click', (e) => {
          e.preventDefault();
          e.stopPropagation();
          this._togglePickerMode();
        });
      this._toolbar
        .querySelector('.shidashi-comment-panel-btn')
        .addEventListener('click', (e) => {
          e.preventDefault();
          e.stopPropagation();
          this._togglePanel();
        });

      const backToTop = document.querySelector('.shidashi-back-to-top');
      if (backToTop) {
        this._toolbar.classList.add('shidashi-comment-toolbar--docked');
        backToTop.insertBefore(this._toolbar, backToTop.firstChild);
      } else {
        this._toolbar.classList.add('shidashi-comment-toolbar--floating');
        document.body.appendChild(this._toolbar);
      }
    }

    if (!this._panel) {
      this._panel = document.createElement('aside');
      this._panel.className = 'shidashi-comment-ui shidashi-comments-panel';
      this._panel.setAttribute('aria-label', 'UI Comments');
      document.body.appendChild(this._panel);
    }
  }

  _unmountUi() {
    this._clearCssHighlights();
    [this._overlayLayer, this._floatBtn, this._popover, this._toolbar, this._panel, this._pickerOverlay, this._pickerBadge].forEach(
      (el) => {
        if (el && el.parentNode) el.parentNode.removeChild(el);
      }
    );
    this._overlayLayer = null;
    this._floatBtn = null;
    this._popover = null;
    this._toolbar = null;
    this._panel = null;
    this._pickerOverlay = null;
    this._pickerBadge = null;
  }

  _bindListeners() {
    if (this._listenersBound) return;
    this._listenersBound = true;
    document.addEventListener('mouseup', this._onMouseUp, true);
    document.addEventListener('keyup', this._onKeyUp, true);
    document.addEventListener('keydown', this._onKeyDown, true);
    document.addEventListener('selectionchange', this._onSelectionChange);
    document.addEventListener('mousedown', this._onMouseDownDoc, true);
    window.addEventListener('scroll', this._onRelayout, true);
    window.addEventListener('resize', this._onRelayout);
    $(document).on('shiny:value.shidashiComments shiny:visualchange.shidashiComments', this._onRelayout);
  }

  _unbindListeners() {
    if (!this._listenersBound) return;
    this._listenersBound = false;
    document.removeEventListener('mouseup', this._onMouseUp, true);
    document.removeEventListener('keyup', this._onKeyUp, true);
    document.removeEventListener('keydown', this._onKeyDown, true);
    document.removeEventListener('selectionchange', this._onSelectionChange);
    document.removeEventListener('mousedown', this._onMouseDownDoc, true);
    window.removeEventListener('scroll', this._onRelayout, true);
    window.removeEventListener('resize', this._onRelayout);
    $(document).off('.shidashiComments');
  }

  _updateToolbarVisibility() {
    if (!this._toolbar) return;
    const pickerBtn = this._toolbar.querySelector('.shidashi-comment-picker-btn');
    if (pickerBtn) {
      pickerBtn.style.display = this._config.allow_element_picker ? '' : 'none';
    }
  }

  _updateToolbarBadge() {
    if (!this._toolbar) return;
    const badge = this._toolbar.querySelector('.shidashi-comment-count-badge');
    if (!badge) return;
    const openCount = this._comments.filter((c) => c.status !== 'resolved').length;
    badge.textContent = String(openCount);
    badge.classList.toggle('is-empty', openCount === 0);
  }

  // ---------- Selection detection ----------

  _isExcludedNode(node) {
    const el = node?.nodeType === Node.ELEMENT_NODE ? node : node?.parentElement;
    if (!el) return true;
    if (el.closest('.shidashi-comment-ui')) return true;
    if (el.closest('[data-shidashi-no-comment]')) return true;
    for (const sel of this._config.exclude_selectors || []) {
      try {
        if (sel && el.closest(sel)) return true;
      } catch (e) {
        /* ignore invalid selector */
      }
    }
    if (this._config.ignore_editable) {
      const tag = el.tagName;
      if (tag === 'INPUT' || tag === 'TEXTAREA' || el.isContentEditable) {
        return true;
      }
    }
    return false;
  }

  _scheduleSelectionCheck() {
    if (!this._enabled || this._pickerActive) return;
    clearTimeout(this._selectionTimer);
    this._selectionTimer = setTimeout(() => this._checkSelection(), 80);
  }

  _checkSelection() {
    if (!this._enabled || this._pickerActive) return;
    // Don't disturb an active composer popover
    if (this._popover) return;

    const sel = window.getSelection();
    if (!sel || sel.isCollapsed || sel.rangeCount === 0) {
      this._hideFloatButton();
      return;
    }

    const range = sel.getRangeAt(0);
    if (this._isExcludedNode(range.commonAncestorContainer)) {
      this._hideFloatButton();
      return;
    }

    const text = sel.toString().trim();
    const rect = range.getBoundingClientRect();
    if ((!text && rect.width < 8) || (rect.width === 0 && rect.height === 0)) {
      this._hideFloatButton();
      return;
    }

    this._pendingTarget = range.cloneRange();
    this._pendingMode = 'range';
    this._showFloatButtonAt(rect);
  }

  _showFloatButtonAt(rect) {
    if (!this._floatBtn) return;
    this._floatBtn.style.display = 'inline-flex';
    const bw = this._floatBtn.offsetWidth || 96;
    const bh = this._floatBtn.offsetHeight || 30;
    const margin = 8;

    let left = rect.right - bw;
    if (left < margin) left = rect.left;
    left = Math.max(margin, Math.min(window.innerWidth - bw - margin, left));

    let top = rect.top - bh - margin;
    if (top < margin) {
      top = Math.min(window.innerHeight - bh - margin, rect.bottom + margin);
    }

    this._floatBtn.style.left = `${Math.round(left)}px`;
    this._floatBtn.style.top = `${Math.round(top)}px`;
  }

  _hideFloatButton() {
    if (this._floatBtn) {
      this._floatBtn.style.display = 'none';
    }
  }

  _handleKeyUp(e) {
    if (!this._enabled) return;
    if (e.shiftKey || e.key === 'Shift') {
      this._scheduleSelectionCheck();
    }
  }

  _handleKeyDown(e) {
    if (!this._enabled) return;
    if (e.key === 'Escape') {
      if (this._pickerActive) {
        e.preventDefault();
        this._exitPickerMode();
      } else if (this._popover) {
        e.preventDefault();
        this._closePopover();
      }
      return;
    }
    if (
      this._config.allow_element_picker &&
      e.altKey &&
      e.shiftKey &&
      (e.key === 'C' || e.key === 'c')
    ) {
      e.preventDefault();
      this._togglePickerMode();
    }
  }

  _handleDocumentMouseDown(e) {
    if (this._popover && !this._popover.contains(e.target)) {
      // Allow clicking toolbar buttons without interfering
      if (!e.target.closest('.shidashi-comment-ui')) {
        this._closePopover();
      }
    }
  }

  // ---------- Element Picker Mode ----------

  _togglePickerMode() {
    if (this._pickerActive) {
      this._exitPickerMode();
    } else {
      this._enterPickerMode();
    }
  }

  _enterPickerMode() {
    if (!this._config.allow_element_picker || this._pickerActive) return;
    this._pickerActive = true;
    this._hideFloatButton();
    this._closePopover();
    document.body.classList.add('shidashi-comment-picking');
    this._toolbar
      ?.querySelector('.shidashi-comment-picker-btn')
      ?.classList.add('active');

    if (!this._pickerOverlay) {
      this._pickerOverlay = document.createElement('div');
      this._pickerOverlay.className = 'shidashi-comment-ui shidashi-comment-picker-outline';
      this._pickerOverlay.style.display = 'none';
      document.body.appendChild(this._pickerOverlay);
    }
    if (!this._pickerBadge) {
      this._pickerBadge = document.createElement('div');
      this._pickerBadge.className = 'shidashi-comment-ui shidashi-comment-picker-badge';
      this._pickerBadge.style.display = 'none';
      document.body.appendChild(this._pickerBadge);
    }

    document.addEventListener('mousemove', this._onPickerMove, true);
    document.addEventListener('click', this._onPickerClick, true);
  }

  _exitPickerMode() {
    if (!this._pickerActive) return;
    this._pickerActive = false;
    this._pickerHoverEl = null;
    document.body.classList.remove('shidashi-comment-picking');
    this._toolbar
      ?.querySelector('.shidashi-comment-picker-btn')
      ?.classList.remove('active');
    if (this._pickerOverlay) this._pickerOverlay.style.display = 'none';
    if (this._pickerBadge) this._pickerBadge.style.display = 'none';
    document.removeEventListener('mousemove', this._onPickerMove, true);
    document.removeEventListener('click', this._onPickerClick, true);
  }

  _resolvePickerTarget(rawEl) {
    if (!rawEl || rawEl.nodeType !== Node.ELEMENT_NODE) return null;
    if (rawEl.closest('.shidashi-comment-ui')) return null;
    for (const sel of this._config.exclude_selectors || []) {
      try {
        if (sel && rawEl.closest(sel)) return null;
      } catch (e) {
        /* ignore */
      }
    }
    const preferred = rawEl.closest(
      '.threejs-brain-canvas, .shiny-bound-output, .shiny-input-container, .dataTables_wrapper, table, .info-box, .card'
    );
    if (preferred && isElementVisible(preferred)) return preferred;
    return isElementVisible(rawEl) ? rawEl : null;
  }

  _pickerLabelFor(el) {
    if (!el) return '';
    if (el.classList.contains('threejs-brain-canvas') || el.querySelector('.threejs-brain-canvas')) {
      const id = el.id || el.closest('[id]')?.id || '';
      return id ? `threeBrain: ${id}` : 'threeBrain canvas';
    }
    if (el.classList.contains('shiny-bound-output')) {
      return el.id ? `output: ${el.id}` : 'shiny output';
    }
    if (el.classList.contains('shiny-input-container')) {
      const inp = el.querySelector('.shiny-bound-input[id], [id]');
      return inp?.id ? `input: ${inp.id}` : 'shiny input';
    }
    if (el.tagName === 'TABLE' || el.classList.contains('dataTables_wrapper')) {
      return el.id ? `table: ${el.id}` : 'table';
    }
    if (el.classList.contains('card')) {
      const t = el.getAttribute('data-title') || el.querySelector('.card-title')?.textContent?.trim();
      return t ? `card: ${t.slice(0, 32)}` : 'card';
    }
    return el.id ? `${el.tagName.toLowerCase()}#${el.id}` : el.tagName.toLowerCase();
  }

  _handlePickerMove(e) {
    if (!this._pickerActive) return;
    const target = this._resolvePickerTarget(e.target);
    this._pickerHoverEl = target;
    if (!target) {
      if (this._pickerOverlay) this._pickerOverlay.style.display = 'none';
      if (this._pickerBadge) this._pickerBadge.style.display = 'none';
      return;
    }

    const r = getEffectiveRect(target);
    this._pickerOverlay.style.display = 'block';
    this._pickerOverlay.style.left = `${r.left}px`;
    this._pickerOverlay.style.top = `${r.top}px`;
    this._pickerOverlay.style.width = `${r.width}px`;
    this._pickerOverlay.style.height = `${r.height}px`;

    this._pickerBadge.textContent = this._pickerLabelFor(target);
    this._pickerBadge.style.display = 'block';
    this._pickerBadge.style.left = `${Math.max(8, Math.min(window.innerWidth - 200, r.left))}px`;
    this._pickerBadge.style.top = `${Math.max(8, r.top - 24)}px`;
  }

  _handlePickerClick(e) {
    if (!this._pickerActive) return;
    if (e.target.closest('.shidashi-comment-toolbar')) return;
    e.preventDefault();
    e.stopPropagation();

    const target = this._resolvePickerTarget(e.target);
    this._exitPickerMode();
    if (!target) return;

    this._pendingTarget = target;
    this._pendingMode = 'element';
    this._openCreatePopoverFromPending();
  }

  // ---------- Inline Composer / Editor Popover ----------

  _openCreatePopoverFromPending() {
    if (!this._pendingTarget) return;
    this._hideFloatButton();

    const target = this._pendingTarget;
    const mode = this._pendingMode || (target instanceof Range ? 'range' : 'element');
    const rect = target instanceof Range ? target.getBoundingClientRect() : getEffectiveRect(target);
    const covered = extractCoveredShinyElements(target);

    let snippet = '';
    if (target instanceof Range) {
      snippet = target.toString().replace(/\s+/g, ' ').trim();
    } else {
      snippet = this._pickerLabelFor(target) +
        (target.innerText ? ': ' + target.innerText.replace(/\s+/g, ' ').trim() : '');
    }
    if (snippet.length > 140) snippet = snippet.slice(0, 140) + '...';

    // Show temporary highlight while composing
    this._renderPendingHighlight(target);

    this._openComposerPopover({
      mode: 'create',
      anchorRect: rect,
      snippet,
      coveredInputs: covered.inputs,
      coveredOutputs: covered.outputs,
      initialComment: '',
      initialTags: [],
      initialStatus: 'open',
      onSave: async ({ comment, tags }) => {
        await this._submitNewComment(target, mode, comment, tags);
      },
    });
  }

  _openViewOrEditPopover(summary, anchorRect, startInEdit = false) {
    this._closePopover();
    this._hideFloatButton();

    if (startInEdit) {
      this._openComposerPopover({
        mode: 'edit',
        commentId: summary.id,
        anchorRect,
        snippet: summary.selection_preview || summary.anchor?.css_selector || summary.id,
        coveredInputs: (summary.covered_input_ids || []).map((id) => ({ dom_id: id })),
        coveredOutputs: (summary.covered_output_ids || []).map((id) => ({ dom_id: id })),
        initialComment: summary.comment || '',
        initialTags: Array.isArray(summary.tags) ? [...summary.tags] : [],
        initialStatus: summary.status || 'open',
        onSave: async ({ comment, tags, status }) => {
          this._sendInput('@shidashi_comment_action@', {
            action: 'update',
            id: summary.id,
            comment,
            tags,
            status,
          });
          this._closePopover();
        },
      });
      return;
    }

    // Inline view popover with Edit / Resolve / Delete actions
    const pop = document.createElement('div');
    pop.className = 'shidashi-comment-ui shidashi-comment-popover';

    const tagBadges = (summary.tags || [])
      .map((t) => this._renderTagBadgeHtml(t))
      .join('');
    const isResolved = summary.status === 'resolved';
    const edited = summary.updated_at && summary.updated_at !== summary.created_at;

    pop.innerHTML = `
      <div class="shidashi-comment-pop-header">
        <span class="shidashi-comment-pop-title">
          ${ICONS.comment}
          <span>${isResolved ? 'Resolved Comment' : 'Comment'}</span>
        </span>
        <button type="button" class="shidashi-comment-icon-btn" data-action="close" title="Close">${ICONS.close}</button>
      </div>
      <div class="shidashi-comment-pop-body">
        ${summary.selection_preview ? `<div class="shidashi-comment-quote">${escapeHtml(summary.selection_preview)}</div>` : ''}
        <div class="shidashi-comment-view-text">${escapeHtml(summary.comment || '')}</div>
        ${tagBadges ? `<div class="shidashi-comment-tags-row">${tagBadges}</div>` : ''}
        <div class="shidashi-comment-meta-line">
          <span>${escapeHtml(this._formatTime(summary.updated_at || summary.created_at))}${edited ? ' (edited)' : ''}</span>
          <span><code>${escapeHtml(summary.id)}</code></span>
        </div>
      </div>
      <div class="shidashi-comment-pop-footer">
        <button type="button" class="shidashi-comment-btn shidashi-comment-btn--ghost" data-action="edit">${ICONS.edit} Edit</button>
        <button type="button" class="shidashi-comment-btn shidashi-comment-btn--ghost" data-action="toggle-status">
          ${ICONS.check} ${isResolved ? 'Reopen' : 'Resolve'}
        </button>
        <button type="button" class="shidashi-comment-btn shidashi-comment-btn--danger" data-action="delete">${ICONS.trash} Delete</button>
      </div>
    `;

    pop.querySelector('[data-action="close"]').addEventListener('click', () => this._closePopover());
    pop.querySelector('[data-action="edit"]').addEventListener('click', () => {
      this._openViewOrEditPopover(summary, anchorRect, true);
    });
    pop.querySelector('[data-action="toggle-status"]').addEventListener('click', () => {
      this._sendInput('@shidashi_comment_action@', {
        action: 'update',
        id: summary.id,
        comment: summary.comment,
        tags: summary.tags || [],
        status: isResolved ? 'open' : 'resolved',
      });
      this._closePopover();
    });
    pop.querySelector('[data-action="delete"]').addEventListener('click', (e) => {
      const btn = e.currentTarget;
      if (btn.dataset.confirmed === '1') {
        this._sendInput('@shidashi_comment_action@', {
          action: 'delete',
          id: summary.id,
        });
        this._closePopover();
      } else {
        btn.dataset.confirmed = '1';
        btn.textContent = 'Confirm Delete';
      }
    });

    document.body.appendChild(pop);
    this._popover = pop;
    this._positionPopover(pop, anchorRect);
  }

  _openComposerPopover({
    mode,
    anchorRect,
    snippet,
    coveredInputs,
    coveredOutputs,
    initialComment,
    initialTags,
    initialStatus,
    onSave,
  }) {
    this._closePopover();

    const pop = document.createElement('div');
    pop.className = 'shidashi-comment-ui shidashi-comment-popover';

    const coveredPills = [
      ...(coveredInputs || []).map(
        (x) => `<span class="shidashi-comment-el-pill is-input" title="Covered Shiny input">in: ${escapeHtml(x.dom_id || x.css_selector)}</span>`
      ),
      ...(coveredOutputs || []).map(
        (x) => `<span class="shidashi-comment-el-pill is-output" title="Covered Shiny output">out: ${escapeHtml(x.dom_id || x.css_selector)}</span>`
      ),
    ].join('');

    pop.innerHTML = `
      <div class="shidashi-comment-pop-header">
        <span class="shidashi-comment-pop-title">
          ${ICONS.comment}
          <span>${mode === 'edit' ? 'Edit Comment' : 'Add Comment'}</span>
        </span>
        <button type="button" class="shidashi-comment-icon-btn" data-action="close" title="Cancel (Esc)">${ICONS.close}</button>
      </div>
      <div class="shidashi-comment-pop-body">
        ${snippet ? `<div class="shidashi-comment-quote">${escapeHtml(snippet)}</div>` : ''}
        ${coveredPills ? `<div class="shidashi-comment-el-pills">${coveredPills}</div>` : ''}
        <textarea class="shidashi-comment-textarea" rows="3" placeholder="Enter your comment... (Ctrl/⌘+Enter to save)"></textarea>
        <div class="shidashi-comment-tag-editor"></div>
        ${
          mode === 'edit'
            ? `<div class="shidashi-comment-status-row">
                <label class="shidashi-comment-status-label">
                  <input type="checkbox" class="shidashi-comment-resolved-chk" ${initialStatus === 'resolved' ? 'checked' : ''}>
                  <span>Resolved</span>
                </label>
                <span class="shidashi-comment-snapshot-note">Original UI snapshot &amp; inputs preserved</span>
              </div>`
            : ''
        }
      </div>
      <div class="shidashi-comment-pop-footer">
        <span class="shidashi-comment-status-msg"></span>
        <button type="button" class="shidashi-comment-btn shidashi-comment-btn--ghost" data-action="cancel">Cancel</button>
        <button type="button" class="shidashi-comment-btn shidashi-comment-btn--primary" data-action="save">
          ${mode === 'edit' ? 'Save Changes' : 'Save Comment'}
        </button>
      </div>
    `;

    const textarea = pop.querySelector('.shidashi-comment-textarea');
    textarea.value = initialComment || '';

    const tagEditor = this._mountTagEditor(
      pop.querySelector('.shidashi-comment-tag-editor'),
      initialTags || []
    );

    const saveBtn = pop.querySelector('[data-action="save"]');
    const statusMsg = pop.querySelector('.shidashi-comment-status-msg');
    const resolvedChk = pop.querySelector('.shidashi-comment-resolved-chk');

    const updateSaveEnabled = () => {
      saveBtn.disabled = !textarea.value.trim();
    };
    textarea.addEventListener('input', updateSaveEnabled);
    updateSaveEnabled();

    let saving = false;
    const doSave = async () => {
      if (saving) return;
      const comment = textarea.value.trim();
      if (!comment) return;
      // Commit any half-typed tag in the tag input before saving
      tagEditor.commitPendingInput();
      const tags = tagEditor.getTags();
      const status = resolvedChk ? (resolvedChk.checked ? 'resolved' : 'open') : 'open';

      saving = true;
      saveBtn.disabled = true;
      statusMsg.textContent = mode === 'edit' ? 'Saving...' : 'Capturing & saving...';
      try {
        await onSave({ comment, tags, status });
      } catch (err) {
        console.error('[shidashi comments] save failed:', err);
        statusMsg.textContent = 'Failed to save comment.';
        saving = false;
        saveBtn.disabled = false;
      }
    };

    textarea.addEventListener('keydown', (e) => {
      if ((e.metaKey || e.ctrlKey) && e.key === 'Enter') {
        e.preventDefault();
        doSave();
      }
    });

    pop.querySelector('[data-action="close"]').addEventListener('click', () => this._closePopover());
    pop.querySelector('[data-action="cancel"]').addEventListener('click', () => this._closePopover());
    saveBtn.addEventListener('click', doSave);

    document.body.appendChild(pop);
    this._popover = pop;
    this._positionPopover(pop, anchorRect);
    textarea.focus();
  }

  _positionPopover(pop, rect) {
    const pw = pop.offsetWidth || 360;
    const ph = pop.offsetHeight || 240;
    const margin = 12;

    let left = rect.left;
    if (left + pw + margin > window.innerWidth) {
      left = window.innerWidth - pw - margin;
    }
    left = Math.max(margin, left);

    let top = rect.bottom + 8;
    if (top + ph + margin > window.innerHeight) {
      top = rect.top - ph - 8;
    }
    if (top < margin) {
      top = Math.max(margin, Math.min(window.innerHeight - ph - margin, 24));
    }

    pop.style.left = `${Math.round(left)}px`;
    pop.style.top = `${Math.round(top)}px`;
  }

  _closePopover() {
    if (this._popover && this._popover.parentNode) {
      this._popover.parentNode.removeChild(this._popover);
    }
    this._popover = null;
    this._pendingTarget = null;
    this._pendingMode = null;
    this._clearPendingHighlight();
  }

  // ---------- Tag Picker & Creator Widget ----------

  _renderTagBadgeHtml(tag, removable = false) {
    const hue = tagHue(tag);
    return `<span class="shidashi-comment-tag" style="--shidashi-tag-hue:${hue}" data-tag="${escapeHtml(tag)}">${escapeHtml(tag)}${
      removable
        ? `<button type="button" class="shidashi-comment-tag-remove" aria-label="Remove tag ${escapeHtml(tag)}">&times;</button>`
        : ''
    }</span>`;
  }

  _mountTagEditor(container, initialTags = []) {
    const selected = this._dedupeTags(initialTags);
    container.innerHTML = `
      <div class="shidashi-comment-tag-input-box">
        <div class="shidashi-comment-selected-tags"></div>
        <input type="text" class="shidashi-comment-tag-input" placeholder="Choose or create tags..." autocomplete="off">
      </div>
      <div class="shidashi-comment-tag-dropdown" style="display:none;"></div>
    `;

    const chipsEl = container.querySelector('.shidashi-comment-selected-tags');
    const inputEl = container.querySelector('.shidashi-comment-tag-input');
    const dropdownEl = container.querySelector('.shidashi-comment-tag-dropdown');

    const hasTag = (t) =>
      selected.some((s) => s.toLowerCase() === t.toLowerCase());

    const addTag = (raw) => {
      const t = normalizeTag(raw);
      if (!t || hasTag(t)) return;
      selected.push(t);
      if (!this._tags.some((x) => x.toLowerCase() === t.toLowerCase())) {
        this._tags.push(t);
      }
      renderChips();
      inputEl.value = '';
      renderDropdown();
    };

    const removeTag = (t) => {
      const idx = selected.findIndex((s) => s.toLowerCase() === t.toLowerCase());
      if (idx !== -1) {
        selected.splice(idx, 1);
        renderChips();
        renderDropdown();
      }
    };

    const renderChips = () => {
      chipsEl.innerHTML = selected.map((t) => this._renderTagBadgeHtml(t, true)).join('');
      chipsEl.querySelectorAll('.shidashi-comment-tag-remove').forEach((btn) => {
        btn.addEventListener('click', (e) => {
          e.preventDefault();
          e.stopPropagation();
          const tag = btn.closest('.shidashi-comment-tag')?.dataset.tag;
          if (tag) removeTag(tag);
        });
      });
    };

    const renderDropdown = () => {
      const q = normalizeTag(inputEl.value);
      const ql = q.toLowerCase();
      const candidates = this._tags.filter(
        (t) => !hasTag(t) && (!ql || t.toLowerCase().includes(ql))
      );
      const exactMatch =
        q &&
        (hasTag(q) || this._tags.some((t) => t.toLowerCase() === ql));

      let html = '';
      for (const t of candidates.slice(0, 12)) {
        html += `<button type="button" class="shidashi-comment-tag-option" data-tag="${escapeHtml(t)}">${this._renderTagBadgeHtml(t)}</button>`;
      }
      if (q && !exactMatch) {
        html += `<button type="button" class="shidashi-comment-tag-option is-create" data-create="${escapeHtml(q)}">+ Create tag <strong>${escapeHtml(q)}</strong></button>`;
      }

      if (!html) {
        dropdownEl.style.display = 'none';
        return;
      }

      dropdownEl.innerHTML = html;
      dropdownEl.style.display = 'block';
      dropdownEl.querySelectorAll('.shidashi-comment-tag-option').forEach((opt) => {
        opt.addEventListener('mousedown', (e) => {
          e.preventDefault();
          const tag = opt.dataset.tag || opt.dataset.create;
          if (tag) addTag(tag);
          inputEl.focus();
        });
      });
    };

    inputEl.addEventListener('focus', renderDropdown);
    inputEl.addEventListener('input', renderDropdown);
    inputEl.addEventListener('blur', () => {
      setTimeout(() => {
        dropdownEl.style.display = 'none';
      }, 150);
    });
    inputEl.addEventListener('keydown', (e) => {
      if (e.key === 'Enter' || e.key === ',') {
        e.preventDefault();
        const val = normalizeTag(inputEl.value.replace(/,$/, ''));
        if (val) addTag(val);
      } else if (e.key === 'Backspace' && !inputEl.value && selected.length > 0) {
        selected.pop();
        renderChips();
        renderDropdown();
      }
    });

    renderChips();
    return {
      getTags: () => [...selected],
      commitPendingInput: () => {
        const val = normalizeTag(inputEl.value);
        if (val) addTag(val);
      },
    };
  }

  // ---------- Capture & Submit New Comment ----------

  async _submitNewComment(target, mode, comment, tags) {
    const anchorEl =
      target instanceof Range
        ? target.commonAncestorContainer.nodeType === Node.ELEMENT_NODE
          ? target.commonAncestorContainer
          : target.commonAncestorContainer.parentElement
        : target;

    const cssSelector = buildCssSelector(anchorEl);
    const outer = anchorEl?.outerHTML || '';
    const openingTag = outer ? outer.slice(0, outer.indexOf('>') + 1) : '';
    const textQuote = target instanceof Range ? buildTextQuote(target, anchorEl) : null;

    // 1. Visible HTML, Markdown, and text
    const content = extractVisibleContent(target, {
      maxHtmlChars: this._config.max_html_chars,
      maxTextChars: 10000,
    });

    // 2. Covered Shiny inputs & outputs
    const shinyElements = extractCoveredShinyElements(target);

    // 3. Batch-capture visible canvases ONCE (handles threeBrain WebGPU & WebGL2!)
    const canvasScope =
      anchorEl?.closest('.threejs-brain-canvas, .card, .shiny-bound-output') ||
      anchorEl ||
      document.body;
    const candidateCanvases = [];
    if (canvasScope?.tagName === 'CANVAS') {
      candidateCanvases.push(canvasScope);
    } else if (canvasScope?.querySelectorAll) {
      candidateCanvases.push(...canvasScope.querySelectorAll('canvas'));
    }
    const captureNotes = [];
    const canvasMap =
      this._config.capture_screenshot || this._config.capture_images
        ? await captureCanvasesBatch(candidateCanvases, captureNotes)
        : new Map();

    // 4. Cropped selection screenshot (compositing GPU canvases from canvasMap)
    let screenshot = null;
    if (this._config.capture_screenshot) {
      screenshot = await captureSelectionScreenshot(target, canvasMap, {
        padding: 16,
        maxWidth: 1600,
        maxHeight: 1600,
      });
    }

    // 5. Visible figure attachments (capture_images = TRUE)
    let figures = [];
    if (this._config.capture_images) {
      figures = await extractVisibleFigures(target, canvasMap, { maxFigures: 5 });
    }

    // 6. Visible tables (capture_tables = TRUE)
    let tables = [];
    if (this._config.capture_tables) {
      tables = extractVisibleTables(target, { maxTables: 5, maxRows: 500, maxCols: 100 });
    }

    const uiContext = extractUiContext(anchorEl);

    // Clear browser text selection & close composer
    try {
      window.getSelection()?.removeAllRanges();
    } catch (e) {
      /* ignore */
    }
    this._closePopover();

    this._sendInput('@shidashi_comment_action@', {
      action: 'add',
      comment,
      tags,
      status: 'open',
      selection: {
        mode,
        text: content.text,
        html: content.html,
        markdown: content.markdown,
        css_selector: cssSelector,
        opening_tag: openingTag,
        text_quote: textQuote,
      },
      screenshot,
      figures,
      tables,
      shiny_elements: {
        inputs: shinyElements.inputs,
        outputs: shinyElements.outputs,
      },
      password_input_ids: shinyElements.password_input_ids,
      ui_context: uiContext,
      capture_notes: captureNotes,
    });
  }

  // ---------- Non-destructive Highlights ----------

  _clearCssHighlights() {
    if (window.CSS && window.CSS.highlights) {
      window.CSS.highlights.delete('shidashi-comment-saved');
      window.CSS.highlights.delete('shidashi-comment-pending');
    }
  }

  _renderPendingHighlight(target) {
    this._clearPendingHighlight();
    if (!this._overlayLayer) return;

    if (target instanceof Range && window.CSS && window.CSS.highlights && typeof window.Highlight === 'function') {
      try {
        window.CSS.highlights.set('shidashi-comment-pending', new window.Highlight(target));
        return;
      } catch (e) {
        /* fall through to rect overlay */
      }
    }

    const rects =
      target instanceof Range
        ? Array.from(target.getClientRects())
        : [getEffectiveRect(target)];
    for (const r of rects) {
      if (r.width <= 0 || r.height <= 0) continue;
      const box = document.createElement('div');
      box.className = 'shidashi-comment-hl-box is-pending';
      box.style.left = `${r.left + window.scrollX}px`;
      box.style.top = `${r.top + window.scrollY}px`;
      box.style.width = `${r.width}px`;
      box.style.height = `${r.height}px`;
      this._overlayLayer.appendChild(box);
    }
  }

  _clearPendingHighlight() {
    if (window.CSS && window.CSS.highlights) {
      window.CSS.highlights.delete('shidashi-comment-pending');
    }
    this._overlayLayer
      ?.querySelectorAll('.shidashi-comment-hl-box.is-pending')
      .forEach((el) => el.remove());
  }

  _locateCommentAnchor(summary) {
    const anchor = summary.anchor || {};
    let el = null;
    if (anchor.css_selector) {
      try {
        el = document.querySelector(anchor.css_selector);
      } catch (e) {
        el = null;
      }
    }
    if (!el || !isElementVisible(el)) return null;

    if (anchor.text_quote && anchor.text_quote.exact) {
      const range = locateTextQuoteRange(el, anchor.text_quote);
      if (range) {
        const r = range.getBoundingClientRect();
        if (r.width > 0 && r.height > 0) {
          return { kind: 'range', range, rect: r, el };
        }
      }
    }
    const r = getEffectiveRect(el);
    if (r.width <= 0 || r.height <= 0) return null;
    return { kind: 'element', rect: r, el };
  }

  _scheduleRelayout() {
    if (!this._enabled || this._relayoutFrame) return;
    this._relayoutFrame = requestAnimationFrame(() => {
      this._relayoutFrame = null;
      this._renderHighlights();
    });
  }

  _renderHighlights() {
    if (!this._overlayLayer) return;
    // Remove previous saved highlights/pins (keep any pending highlight)
    this._overlayLayer
      .querySelectorAll('.shidashi-comment-hl-box:not(.is-pending), .shidashi-comment-pin')
      .forEach((el) => el.remove());

    const rangesForHighlightApi = [];
    const useHighlightApi =
      !!(window.CSS && window.CSS.highlights && typeof window.Highlight === 'function');

    for (const summary of this._comments) {
      if (summary.status === 'resolved') continue;
      const located = this._locateCommentAnchor(summary);
      if (!located) continue;

      if (located.kind === 'range' && useHighlightApi) {
        rangesForHighlightApi.push(located.range);
      } else {
        const rects =
          located.kind === 'range'
            ? Array.from(located.range.getClientRects())
            : [located.rect];
        for (const r of rects) {
          if (r.width <= 0 || r.height <= 0) continue;
          const box = document.createElement('div');
          box.className = 'shidashi-comment-hl-box';
          box.style.left = `${r.left + window.scrollX}px`;
          box.style.top = `${r.top + window.scrollY}px`;
          box.style.width = `${r.width}px`;
          box.style.height = `${r.height}px`;
          this._overlayLayer.appendChild(box);
        }
      }

      // Clickable pin at top-right of the located highlight to view/edit inline
      const pin = document.createElement('button');
      pin.type = 'button';
      pin.className = 'shidashi-comment-pin';
      pin.title = `${summary.comment || 'View comment'} (click to view or edit)`;
      pin.innerHTML = ICONS.comment;
      pin.style.left = `${Math.max(4, located.rect.right + window.scrollX - 10)}px`;
      pin.style.top = `${Math.max(4, located.rect.top + window.scrollY - 10)}px`;
      pin.addEventListener('click', (e) => {
        e.preventDefault();
        e.stopPropagation();
        const curLoc = this._locateCommentAnchor(summary);
        this._openViewOrEditPopover(
          summary,
          curLoc ? curLoc.rect : located.rect,
          false
        );
      });
      this._overlayLayer.appendChild(pin);
    }

    if (useHighlightApi) {
      if (rangesForHighlightApi.length > 0) {
        window.CSS.highlights.set(
          'shidashi-comment-saved',
          new window.Highlight(...rangesForHighlightApi)
        );
      } else {
        window.CSS.highlights.delete('shidashi-comment-saved');
      }
    }
  }

  _jumpToComment(summary) {
    const located = this._locateCommentAnchor(summary);
    if (!located) {
      if (this._app && typeof this._app.createNotification === 'function') {
        this._app.createNotification({
          title: 'Element not currently visible',
          body: `Selector <code>${escapeHtml(summary.anchor?.css_selector || '')}</code> is hidden or not in the current view.`,
          autohide: true,
          delay: 3000,
          class: 'bg-warning',
        });
      }
      return;
    }

    located.el.scrollIntoView({ behavior: 'smooth', block: 'center', inline: 'nearest' });
    setTimeout(() => {
      const updated = this._locateCommentAnchor(summary) || located;
      const r = updated.rect;
      const flash = document.createElement('div');
      flash.className = 'shidashi-comment-ui shidashi-comment-flash';
      flash.style.left = `${r.left + window.scrollX - 4}px`;
      flash.style.top = `${r.top + window.scrollY - 4}px`;
      flash.style.width = `${r.width + 8}px`;
      flash.style.height = `${r.height + 8}px`;
      document.body.appendChild(flash);
      setTimeout(() => flash.remove(), 1400);
      this._renderHighlights();
    }, 320);
  }

  // ---------- Collapsible Comments Panel ----------

  _togglePanel() {
    if (this._panelOpen) {
      this._closePanel();
    } else {
      this._openPanel();
    }
  }

  _openPanel() {
    this._panelOpen = true;
    if (this._panel) {
      this._panel.classList.add('open');
      this._renderPanel();
    }
  }

  _closePanel() {
    this._panelOpen = false;
    this._editingInPanelId = null;
    this._confirmDeleteId = null;
    if (this._panel) {
      this._panel.classList.remove('open');
    }
  }

  _formatTime(iso) {
    if (!iso) return '';
    try {
      const d = new Date(iso);
      if (isNaN(d.getTime())) return String(iso);
      return d.toLocaleString(undefined, {
        month: 'short',
        day: 'numeric',
        hour: '2-digit',
        minute: '2-digit',
      });
    } catch (e) {
      return String(iso);
    }
  }

  _renderPanel() {
    if (!this._panel) return;
    const openCount = this._comments.filter((c) => c.status !== 'resolved').length;
    const resolvedCount = this._comments.length - openCount;

    const filtered = this._comments.filter((c) => {
      if (this._panelFilter.status === 'open' && c.status === 'resolved') return false;
      if (this._panelFilter.status === 'resolved' && c.status !== 'resolved') return false;
      if (
        this._panelFilter.tag &&
        !(c.tags || []).some((t) => t.toLowerCase() === this._panelFilter.tag.toLowerCase())
      ) {
        return false;
      }
      if (this._panelFilter.search) {
        const q = this._panelFilter.search.toLowerCase();
        const hay = [
          c.comment,
          c.selection_preview,
          c.id,
          ...(c.tags || []),
          ...(c.covered_input_ids || []),
          ...(c.covered_output_ids || []),
        ]
          .join(' ')
          .toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });

    const tagFilterButtons = this._tags
      .map((t) => {
        const active =
          this._panelFilter.tag.toLowerCase() === t.toLowerCase() ? ' active' : '';
        return `<button type="button" class="shidashi-comment-filter-tag${active}" data-filter-tag="${escapeHtml(t)}">${escapeHtml(t)}</button>`;
      })
      .join('');

    this._panel.innerHTML = `
      <div class="shidashi-comments-panel-header">
        <div class="shidashi-comments-panel-title">
          ${ICONS.comment}
          <span>Comments</span>
          <span class="shidashi-comments-panel-counts">${openCount} open${resolvedCount ? ` · ${resolvedCount} resolved` : ''}</span>
        </div>
        <button type="button" class="shidashi-comment-icon-btn" data-action="close-panel" title="Close">${ICONS.close}</button>
      </div>
      <div class="shidashi-comments-panel-filters">
        <input type="search" class="shidashi-comment-search" placeholder="Search comments, tags, IDs..." value="${escapeHtml(this._panelFilter.search)}">
        <div class="shidashi-comment-status-tabs">
          <button type="button" class="shidashi-comment-status-tab${this._panelFilter.status === 'all' ? ' active' : ''}" data-status="all">All (${this._comments.length})</button>
          <button type="button" class="shidashi-comment-status-tab${this._panelFilter.status === 'open' ? ' active' : ''}" data-status="open">Open (${openCount})</button>
          <button type="button" class="shidashi-comment-status-tab${this._panelFilter.status === 'resolved' ? ' active' : ''}" data-status="resolved">Resolved (${resolvedCount})</button>
        </div>
        ${tagFilterButtons ? `<div class="shidashi-comment-filter-tags">${tagFilterButtons}</div>` : ''}
      </div>
      <div class="shidashi-comments-panel-list"></div>
    `;

    this._panel.querySelector('[data-action="close-panel"]').addEventListener('click', () => {
      this._closePanel();
    });

    const searchInput = this._panel.querySelector('.shidashi-comment-search');
    searchInput.addEventListener('input', () => {
      this._panelFilter.search = searchInput.value;
      this._renderPanelList(this._panel.querySelector('.shidashi-comments-panel-list'));
    });

    this._panel.querySelectorAll('.shidashi-comment-status-tab').forEach((btn) => {
      btn.addEventListener('click', () => {
        this._panelFilter.status = btn.dataset.status;
        this._renderPanel();
      });
    });

    this._panel.querySelectorAll('.shidashi-comment-filter-tag').forEach((btn) => {
      btn.addEventListener('click', () => {
        const tag = btn.dataset.filterTag || '';
        this._panelFilter.tag =
          this._panelFilter.tag.toLowerCase() === tag.toLowerCase() ? '' : tag;
        this._renderPanel();
      });
    });

    this._renderPanelList(this._panel.querySelector('.shidashi-comments-panel-list'), filtered);
  }

  _renderPanelList(listEl, prefiltered = null) {
    if (!listEl) return;
    const items =
      prefiltered ||
      this._comments.filter((c) => {
        if (this._panelFilter.status === 'open' && c.status === 'resolved') return false;
        if (this._panelFilter.status === 'resolved' && c.status !== 'resolved') return false;
        if (
          this._panelFilter.tag &&
          !(c.tags || []).some((t) => t.toLowerCase() === this._panelFilter.tag.toLowerCase())
        ) {
          return false;
        }
        if (this._panelFilter.search) {
          const q = this._panelFilter.search.toLowerCase();
          const hay = [
            c.comment,
            c.selection_preview,
            c.id,
            ...(c.tags || []),
            ...(c.covered_input_ids || []),
            ...(c.covered_output_ids || []),
          ]
            .join(' ')
            .toLowerCase();
          if (!hay.includes(q)) return false;
        }
        return true;
      });

    if (!items.length) {
      listEl.innerHTML = `<div class="shidashi-comments-empty">
        ${this._comments.length === 0
          ? 'No comments yet. Select any text on the page or use the element picker to add a comment.'
          : 'No comments match the current filter.'}
      </div>`;
      return;
    }

    listEl.innerHTML = '';
    for (const c of items) {
      const card = document.createElement('div');
      card.className = `shidashi-comment-card${c.status === 'resolved' ? ' is-resolved' : ''}`;
      card.dataset.commentId = c.id;

      if (this._editingInPanelId === c.id) {
        this._renderPanelCardEdit(card, c);
      } else {
        this._renderPanelCardView(card, c);
      }
      listEl.appendChild(card);
    }
  }

  _renderPanelCardView(card, c) {
    const isResolved = c.status === 'resolved';
    const edited = c.updated_at && c.updated_at !== c.created_at;
    const tagBadges = (c.tags || []).map((t) => this._renderTagBadgeHtml(t)).join('');
    const elPills = [
      ...(c.covered_input_ids || []).map(
        (id) => `<span class="shidashi-comment-el-pill is-input">in: ${escapeHtml(id)}</span>`
      ),
      ...(c.covered_output_ids || []).map(
        (id) => `<span class="shidashi-comment-el-pill is-output">out: ${escapeHtml(id)}</span>`
      ),
    ].join('');

    const attachments = [];
    if (c.has_screenshot) attachments.push('screenshot');
    if (c.figure_count > 0) attachments.push(`${c.figure_count} fig${c.figure_count > 1 ? 's' : ''}`);
    if (c.table_count > 0) attachments.push(`${c.table_count} table${c.table_count > 1 ? 's' : ''}`);

    card.innerHTML = `
      <div class="shidashi-comment-card-top">
        <span class="shidashi-comment-card-id"><code>${escapeHtml(c.id)}</code></span>
        <span class="shidashi-comment-card-time">${escapeHtml(this._formatTime(c.updated_at || c.created_at))}${edited ? ' (edited)' : ''}</span>
      </div>
      ${c.selection_preview ? `<div class="shidashi-comment-quote">${escapeHtml(c.selection_preview)}</div>` : ''}
      <div class="shidashi-comment-card-text">${escapeHtml(c.comment || '')}</div>
      ${tagBadges ? `<div class="shidashi-comment-tags-row">${tagBadges}</div>` : ''}
      ${elPills ? `<div class="shidashi-comment-el-pills">${elPills}</div>` : ''}
      ${attachments.length ? `<div class="shidashi-comment-attachments">Saved: ${escapeHtml(attachments.join(' · '))}</div>` : ''}
      <div class="shidashi-comment-card-actions">
        <button type="button" class="shidashi-comment-btn shidashi-comment-btn--ghost" data-action="jump" title="Scroll to element">${ICONS.jump} Jump</button>
        <button type="button" class="shidashi-comment-btn shidashi-comment-btn--ghost" data-action="edit" title="Edit comment &amp; tags">${ICONS.edit} Edit</button>
        <button type="button" class="shidashi-comment-btn shidashi-comment-btn--ghost" data-action="toggle-status">${ICONS.check} ${isResolved ? 'Reopen' : 'Resolve'}</button>
        <button type="button" class="shidashi-comment-btn shidashi-comment-btn--danger" data-action="delete">
          ${this._confirmDeleteId === c.id ? 'Confirm Delete' : `${ICONS.trash} Delete`}
        </button>
      </div>
    `;

    card.querySelector('[data-action="jump"]').addEventListener('click', () => {
      this._jumpToComment(c);
    });
    card.querySelector('[data-action="edit"]').addEventListener('click', () => {
      this._editingInPanelId = c.id;
      this._confirmDeleteId = null;
      this._renderPanelList(this._panel.querySelector('.shidashi-comments-panel-list'));
    });
    card.querySelector('[data-action="toggle-status"]').addEventListener('click', () => {
      this._sendInput('@shidashi_comment_action@', {
        action: 'update',
        id: c.id,
        comment: c.comment,
        tags: c.tags || [],
        status: isResolved ? 'open' : 'resolved',
      });
    });
    card.querySelector('[data-action="delete"]').addEventListener('click', () => {
      if (this._confirmDeleteId === c.id) {
        this._confirmDeleteId = null;
        this._sendInput('@shidashi_comment_action@', {
          action: 'delete',
          id: c.id,
        });
      } else {
        this._confirmDeleteId = c.id;
        this._renderPanelList(this._panel.querySelector('.shidashi-comments-panel-list'));
      }
    });
  }

  _renderPanelCardEdit(card, c) {
    card.classList.add('is-editing');
    card.innerHTML = `
      <div class="shidashi-comment-card-top">
        <span class="shidashi-comment-card-id">Editing <code>${escapeHtml(c.id)}</code></span>
      </div>
      <textarea class="shidashi-comment-textarea" rows="3"></textarea>
      <div class="shidashi-comment-tag-editor"></div>
      <div class="shidashi-comment-status-row">
        <label class="shidashi-comment-status-label">
          <input type="checkbox" class="shidashi-comment-resolved-chk" ${c.status === 'resolved' ? 'checked' : ''}>
          <span>Resolved</span>
        </label>
        <span class="shidashi-comment-snapshot-note">Snapshot preserved</span>
      </div>
      <div class="shidashi-comment-card-actions">
        <button type="button" class="shidashi-comment-btn shidashi-comment-btn--ghost" data-action="cancel">Cancel</button>
        <button type="button" class="shidashi-comment-btn shidashi-comment-btn--primary" data-action="save">Save</button>
      </div>
    `;

    const textarea = card.querySelector('.shidashi-comment-textarea');
    textarea.value = c.comment || '';
    const tagEditor = this._mountTagEditor(
      card.querySelector('.shidashi-comment-tag-editor'),
      c.tags || []
    );
    const saveBtn = card.querySelector('[data-action="save"]');
    const resolvedChk = card.querySelector('.shidashi-comment-resolved-chk');

    const updateSave = () => {
      saveBtn.disabled = !textarea.value.trim();
    };
    textarea.addEventListener('input', updateSave);
    updateSave();

    const save = () => {
      const comment = textarea.value.trim();
      if (!comment) return;
      tagEditor.commitPendingInput();
      this._editingInPanelId = null;
      this._sendInput('@shidashi_comment_action@', {
        action: 'update',
        id: c.id,
        comment,
        tags: tagEditor.getTags(),
        status: resolvedChk.checked ? 'resolved' : 'open',
      });
    };

    textarea.addEventListener('keydown', (e) => {
      if ((e.metaKey || e.ctrlKey) && e.key === 'Enter') {
        e.preventDefault();
        save();
      } else if (e.key === 'Escape') {
        e.preventDefault();
        this._editingInPanelId = null;
        this._renderPanelList(this._panel.querySelector('.shidashi-comments-panel-list'));
      }
    });

    card.querySelector('[data-action="cancel"]').addEventListener('click', () => {
      this._editingInPanelId = null;
      this._renderPanelList(this._panel.querySelector('.shidashi-comments-panel-list'));
    });
    saveBtn.addEventListener('click', save);
    textarea.focus();
  }
}
