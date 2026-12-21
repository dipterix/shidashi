/**
 * DOM visibility, GPU canvas (WebGL2/WebGPU/threeBrain), SVG, screenshot,
 * figure, and table capture helpers for shidashi.
 *
 * Shared by index.js (`query_ui`) and comments.js (selection screenshots,
 * visible figures, visible tables).
 */

import { domToCanvas } from 'modern-screenshot';
import { htmlToMarkdown } from './chat-helpers.js';

// ============================================================================
// Visibility filtering
// ============================================================================

function isAncestorHidden(cur, childRect) {
  if (cur.classList && cur.classList.contains('soft-hidden')) {
    return true;
  }
  const cs = window.getComputedStyle(cur);
  if (
    cs.display === 'none' ||
    cs.visibility === 'hidden' ||
    cs.visibility === 'collapse' ||
    parseFloat(cs.opacity) === 0
  ) {
    return true;
  }
  if (cs.display === 'contents') {
    return false;
  }
  if (childRect) {
    const clipX = cs.overflowX === 'hidden' || cs.overflowX === 'clip';
    const clipY = cs.overflowY === 'hidden' || cs.overflowY === 'clip';
    if (clipX || clipY) {
      const cr = cur.getBoundingClientRect();
      if (cr.width <= 0 || cr.height <= 0) return true;
      if (clipY && (childRect.bottom <= cr.top + 0.5 || childRect.top >= cr.bottom - 0.5)) {
        return true;
      }
      if (clipX && (childRect.right <= cr.left + 0.5 || childRect.left >= cr.right - 0.5)) {
        return true;
      }
    }
  }
  return false;
}

/**
 * Compute the effective bounding rect of an element, including `display: contents`
 * elements (such as Bootstrap 5 `div.shiny-html-output` / `tableOutput`) whose
 * own getBoundingClientRect() is 0x0 even though their children are visible.
 *
 * @param {Element} el
 * @returns {DOMRect|{top:number,left:number,right:number,bottom:number,width:number,height:number}}
 */
export function getEffectiveRect(el) {
  if (!el || el.nodeType !== Node.ELEMENT_NODE) {
    return { top: 0, left: 0, right: 0, bottom: 0, width: 0, height: 0 };
  }
  const rect = el.getBoundingClientRect();
  if (rect.width > 0 && rect.height > 0) return rect;

  let top = Infinity;
  let left = Infinity;
  let right = -Infinity;
  let bottom = -Infinity;
  for (const child of el.children) {
    const r = getEffectiveRect(child);
    if (r.width > 0 && r.height > 0) {
      if (r.top < top) top = r.top;
      if (r.left < left) left = r.left;
      if (r.right > right) right = r.right;
      if (r.bottom > bottom) bottom = r.bottom;
    }
  }
  if (right > left && bottom > top) {
    return { top, left, right, bottom, width: right - left, height: bottom - top };
  }
  return rect;
}

/**
 * Strict visibility check for DOM elements in Shiny / Bootstrap 5 / shidashi.
 * Excludes display:none, visibility:hidden/collapse, opacity:0, .soft-hidden,
 * zero-size rects, inactive tabs, and collapsed cards (overflow:hidden height:0),
 * while properly treating `display: contents` wrappers (e.g. BS5
 * `div.shiny-html-output` / `tableOutput`) as visible when they have visible
 * descendants.
 *
 * @param {Element} el
 * @returns {boolean}
 */
export function isElementVisible(el) {
  if (!el || el.nodeType !== Node.ELEMENT_NODE || !el.isConnected) {
    return false;
  }

  const cs0 = window.getComputedStyle(el);
  if (
    (el.classList && el.classList.contains('soft-hidden')) ||
    cs0.display === 'none' ||
    cs0.visibility === 'hidden' ||
    cs0.visibility === 'collapse' ||
    parseFloat(cs0.opacity) === 0
  ) {
    return false;
  }

  const rects = el.getClientRects();
  const rect = el.getBoundingClientRect();
  let effectiveRect = rect;

  if (!rects || rects.length === 0 || rect.width <= 0 || rect.height <= 0) {
    // Collapsed & clipped elements are hidden
    if (
      cs0.display !== 'contents' &&
      (cs0.overflowX === 'hidden' ||
        cs0.overflowX === 'clip' ||
        cs0.overflowY === 'hidden' ||
        cs0.overflowY === 'clip')
    ) {
      return false;
    }
    // `display: contents` (e.g. Shiny BS5 div.shiny-html-output) or
    // overflow:visible wrappers are visible iff they have a visible child
    let anyChildVisible = false;
    for (const child of el.children) {
      if (isElementVisible(child)) {
        anyChildVisible = true;
        break;
      }
    }
    if (!anyChildVisible) return false;
    effectiveRect = getEffectiveRect(el);
    if (effectiveRect.width <= 0 || effectiveRect.height <= 0) return false;
  }

  let cur = el.parentElement;
  while (cur && cur.nodeType === Node.ELEMENT_NODE && cur !== document.documentElement) {
    if (isAncestorHidden(cur, effectiveRect)) {
      return false;
    }
    cur = cur.parentElement;
  }
  return true;
}

// ============================================================================
// GPU Canvas (WebGPU / WebGL2 / WebGL / threeBrain) & SVG capture
// ============================================================================

/**
 * Whether `canvas` draws with WebGL, WebGL2, or WebGPU.
 * `getContext()` returns null for a type other than the one a canvas already
 * has, so a canvas with a context is left unchanged.
 */
export function isGPUCanvas(canvas) {
  for (const type of ['webgl2', 'webgl', 'webgpu']) {
    try {
      if (canvas.getContext(type)) return true;
    } catch (e) {
      // e.g. a canvas whose control was transferred to an OffscreenCanvas
    }
  }
  return false;
}

/**
 * Read a <canvas> element synchronously as a PNG data URL.
 * Handles WebGL/WebGL2 canvases whose drawing buffer may have been cleared
 * (preserveDrawingBuffer === false) via gl.readPixels() + vertical flip.
 */
export function readCanvas(canvas) {
  try {
    const url = canvas.toDataURL('image/png');
    const payload = url.split(',')[1] || '';
    if (payload.length > 200) return url;
  } catch (e) {
    // Tainted canvas
    return null;
  }

  let gl = null;
  try {
    gl = canvas.getContext('webgl2') || canvas.getContext('webgl');
  } catch (e) {
    gl = null;
  }
  if (!gl) {
    try {
      return canvas.toDataURL('image/png');
    } catch (e) {
      return null;
    }
  }

  try {
    const w = canvas.width;
    const h = canvas.height;
    if (!w || !h) return null;
    const pixels = new Uint8Array(w * h * 4);
    gl.readPixels(0, 0, w, h, gl.RGBA, gl.UNSIGNED_BYTE, pixels);

    // gl.readPixels returns rows bottom-to-top; flip vertically
    const tmp = new Uint8Array(w * 4);
    for (let row = 0; row < Math.floor(h / 2); row++) {
      const topOffset = row * w * 4;
      const botOffset = (h - row - 1) * w * 4;
      tmp.set(pixels.subarray(topOffset, topOffset + w * 4));
      pixels.copyWithin(topOffset, botOffset, botOffset + w * 4);
      pixels.set(tmp, botOffset);
    }

    const c2d = document.createElement('canvas');
    c2d.width = w;
    c2d.height = h;
    const ctx = c2d.getContext('2d');
    const imageData = ctx.createImageData(w, h);
    imageData.data.set(pixels);
    ctx.putImageData(imageData, 0, 0);
    return c2d.toDataURL('image/png');
  } catch (e) {
    return null;
  }
}

/**
 * Trigger `viewerApp.captureOnce` on a `.threejs-brain-canvas` wrapper and
 * wait up to 3 animation frames (or 500 ms fallback) for the viewer to draw
 * and fill `detail.views` / `detail.dataURI`.
 */
function captureThreeBrainWrapper(wrapper, notes = []) {
  const request = {};
  wrapper.dispatchEvent(new CustomEvent('viewerApp.captureOnce', { detail: request }));

  const answered = () =>
    typeof request.dataURI === 'string' && request.dataURI.startsWith('data:image/');

  return new Promise((resolve) => {
    let done = false;
    let frames = 0;
    let frame = null;
    let timer = null;

    const finish = (inFrame) => {
      if (done) return;
      done = true;
      cancelAnimationFrame(frame);
      clearTimeout(timer);
      if (!inFrame && !answered()) {
        notes.push(
          'The page drew no animation frame for this image (e.g. it is in a background browser tab), so the canvas may be blank or out of date.'
        );
      }
      resolve(request);
    };

    const onFrame = () => {
      frames++;
      if (answered() || frames >= 3) {
        finish(true);
        return;
      }
      frame = requestAnimationFrame(onFrame);
    };

    frame = requestAnimationFrame(onFrame);
    timer = setTimeout(() => finish(false), 500);
  });
}

/**
 * Capture a single <canvas> element as a PNG data URL (async).
 * Preserves the exact behavior of ShidashiApp._captureCanvas for `query_ui`.
 */
export function captureCanvas(canvas, notes = []) {
  let request = null;
  const wrapper = canvas.closest('.threejs-brain-canvas');
  if (wrapper && (isGPUCanvas(canvas) || wrapper.contains(canvas))) {
    // Only dispatch captureOnce for GPU canvases or canvases inside threeBrain
    if (isGPUCanvas(canvas)) {
      request = {};
      wrapper.dispatchEvent(new CustomEvent('viewerApp.captureOnce', { detail: request }));
    }
  }

  const answered = () =>
    !!request &&
    typeof request.dataURI === 'string' &&
    request.dataURI.startsWith('data:image/');

  const picture = () => {
    if (!answered()) return null;
    if (Array.isArray(request.views)) {
      const view = request.views.find((v) => v && v.canvas === canvas);
      if (
        view &&
        typeof view.dataURI === 'string' &&
        view.dataURI.startsWith('data:image/')
      ) {
        return view.dataURI;
      }
    }
    return null;
  };

  return new Promise((resolve) => {
    let done = false;
    let frames = 0;
    let frame = null;
    let timer = null;
    const finish = (inFrame) => {
      if (done) return;
      done = true;
      cancelAnimationFrame(frame);
      clearTimeout(timer);
      const dataUrl = picture();
      if (dataUrl) {
        resolve(dataUrl);
        return;
      }
      if (!inFrame) {
        notes.push(
          'The page drew no animation frame for this image (e.g. it is in a background browser tab), so the canvas may be blank or out of date.'
        );
      }
      resolve(readCanvas(canvas));
    };
    const onFrame = () => {
      frames++;
      if (!request || answered() || frames >= 3) {
        finish(true);
        return;
      }
      frame = requestAnimationFrame(onFrame);
    };
    frame = requestAnimationFrame(onFrame);
    timer = setTimeout(() => finish(false), 500);
  });
}

/**
 * Batch-capture multiple visible <canvas> elements (including threeBrain
 * WebGPU and WebGL2 multi-view viewers) in a single pass.
 *
 * Dispatches `viewerApp.captureOnce` ONCE per unique `.threejs-brain-canvas`
 * wrapper, then maps each canvas to its PNG data URL.
 *
 * @param {HTMLCanvasElement[]} canvases
 * @param {string[]} notes
 * @returns {Promise<Map<HTMLCanvasElement, string>>}
 */
export async function captureCanvasesBatch(canvases, notes = []) {
  const result = new Map();
  const visibleCanvases = Array.from(new Set(canvases)).filter(
    (c) => c && c.tagName === 'CANVAS' && isElementVisible(c)
  );
  if (!visibleCanvases.length) return result;

  // Group canvases by their enclosing .threejs-brain-canvas wrapper
  const wrapperGroups = new Map(); // wrapper -> HTMLCanvasElement[]
  const standalone = [];

  for (const canvas of visibleCanvases) {
    const wrapper = canvas.closest('.threejs-brain-canvas');
    if (wrapper) {
      if (!wrapperGroups.has(wrapper)) wrapperGroups.set(wrapper, []);
      wrapperGroups.get(wrapper).push(canvas);
    } else {
      standalone.push(canvas);
    }
  }

  // Trigger threeBrain viewers in parallel (one captureOnce per wrapper)
  const wrapperEntries = Array.from(wrapperGroups.entries());
  const wrapperResponses = await Promise.all(
    wrapperEntries.map(([wrapper]) => captureThreeBrainWrapper(wrapper, notes))
  );

  wrapperEntries.forEach(([, groupCanvases], idx) => {
    const req = wrapperResponses[idx] || {};
    const views = Array.isArray(req.views) ? req.views : [];
    const fallbackUri =
      typeof req.dataURI === 'string' && req.dataURI.startsWith('data:image/')
        ? req.dataURI
        : null;

    for (const canvas of groupCanvases) {
      let uri = null;
      const matched = views.find((v) => v && v.canvas === canvas);
      if (
        matched &&
        typeof matched.dataURI === 'string' &&
        matched.dataURI.startsWith('data:image/')
      ) {
        uri = matched.dataURI;
      } else if (fallbackUri && groupCanvases.length === 1) {
        uri = fallbackUri;
      } else {
        uri = readCanvas(canvas);
      }
      if (uri) result.set(canvas, uri);
    }
  });

  // Capture non-threeBrain canvases on the next animation frame (with 500ms fallback)
  if (standalone.length > 0) {
    await new Promise((resolve) => {
      let done = false;
      const finish = () => {
        if (done) return;
        done = true;
        cancelAnimationFrame(raf);
        clearTimeout(timer);
        resolve();
      };
      const raf = requestAnimationFrame(finish);
      const timer = setTimeout(finish, 500);
    });
    for (const canvas of standalone) {
      const uri = readCanvas(canvas);
      if (uri) result.set(canvas, uri);
    }
  }

  return result;
}

/**
 * Capture an <svg> element as a 2x PNG data URL (async).
 */
export function captureSVG(svgEl) {
  return new Promise((resolve) => {
    try {
      const clone = svgEl.cloneNode(true);
      clone.setAttribute('xmlns', 'http://www.w3.org/2000/svg');

      const rect = svgEl.getBoundingClientRect();
      const w =
        Math.round(rect.width) ||
        svgEl.clientWidth ||
        parseInt(svgEl.getAttribute('width'), 10) ||
        400;
      const h =
        Math.round(rect.height) ||
        svgEl.clientHeight ||
        parseInt(svgEl.getAttribute('height'), 10) ||
        300;
      clone.setAttribute('width', String(w));
      clone.setAttribute('height', String(h));

      const svgString = new XMLSerializer().serializeToString(clone);
      const dataUrl =
        'data:image/svg+xml;charset=utf-8,' + encodeURIComponent(svgString);

      const img = new Image();
      img.onload = () => {
        try {
          const scale = 2;
          const canvas = document.createElement('canvas');
          canvas.width = w * scale;
          canvas.height = h * scale;
          const ctx = canvas.getContext('2d');
          ctx.scale(scale, scale);
          ctx.fillStyle = '#ffffff';
          ctx.fillRect(0, 0, w, h);
          ctx.drawImage(img, 0, 0, w, h);
          resolve(canvas.toDataURL('image/png'));
        } catch (e) {
          resolve(null);
        }
      };
      img.onerror = () => resolve(null);
      img.src = dataUrl;
    } catch (e) {
      resolve(null);
    }
  });
}

/**
 * Capture a visible <img> element as a PNG data URL (or return its existing
 * image data URI directly).
 */
export function captureImageElement(imgEl) {
  if (!imgEl || imgEl.tagName !== 'IMG') return null;
  const src = imgEl.getAttribute('src') || '';
  if (src.startsWith('data:image/')) {
    return src;
  }
  if (!imgEl.complete || !imgEl.naturalWidth || !imgEl.naturalHeight) {
    return null;
  }
  try {
    const canvas = document.createElement('canvas');
    canvas.width = imgEl.naturalWidth;
    canvas.height = imgEl.naturalHeight;
    const ctx = canvas.getContext('2d');
    ctx.drawImage(imgEl, 0, 0);
    return canvas.toDataURL('image/png');
  } catch (e) {
    // Cross-origin tainted image
    return null;
  }
}

// ============================================================================
// Selection screenshot (modern-screenshot + GPU canvas compositing)
// ============================================================================

/**
 * Compute a reliable CSS selector for an element (preferring #id).
 */
export function buildCssSelector(el) {
  if (!el || el.nodeType !== Node.ELEMENT_NODE) return '';
  if (el.id) {
    return '#' + CSS.escape(el.id);
  }
  const parts = [];
  let cur = el;
  let depth = 0;
  while (cur && cur.nodeType === Node.ELEMENT_NODE && cur !== document.body && depth < 6) {
    if (cur.id) {
      parts.unshift('#' + CSS.escape(cur.id));
      break;
    }
    let seg = cur.tagName.toLowerCase();
    const parent = cur.parentElement;
    if (parent) {
      const sameTag = Array.from(parent.children).filter((c) => c.tagName === cur.tagName);
      if (sameTag.length > 1) {
        const idx = sameTag.indexOf(cur) + 1;
        seg += `:nth-of-type(${idx})`;
      }
    }
    parts.unshift(seg);
    cur = parent;
    depth++;
  }
  return parts.join(' > ') || el.tagName.toLowerCase();
}

/**
 * Pick the smallest enclosing visible container suitable for rendering a
 * screenshot around `target` (a Range or Element).
 */
function pickScreenshotContainer(target) {
  let anchor;
  if (target instanceof Range) {
    const anc = target.commonAncestorContainer;
    anchor = anc.nodeType === Node.ELEMENT_NODE ? anc : anc.parentElement;
  } else {
    anchor = target;
  }
  if (!anchor || !anchor.isConnected) return document.body;

  // For a text node / inline element, walk up to a block-level container or card
  const preferred = anchor.closest(
    '.threejs-brain-canvas, .shiny-bound-output, .shiny-input-container, .card, .info-box, table, .dataTables_wrapper'
  );
  if (
    preferred &&
    isElementVisible(preferred) &&
    window.getComputedStyle(preferred).display !== 'contents'
  ) {
    const pr = preferred.getBoundingClientRect();
    const tr =
      target instanceof Range ? target.getBoundingClientRect() : getEffectiveRect(target);
    // Use preferred container if it has a real layout box covering the selection
    if (
      pr.width > 0 &&
      pr.height > 0 &&
      pr.left <= tr.left + 2 &&
      pr.top <= tr.top + 2 &&
      pr.right >= tr.right - 2 &&
      pr.bottom >= tr.bottom - 2 &&
      pr.width <= 2400 &&
      pr.height <= 2400
    ) {
      return preferred;
    }
  }

  let cur = anchor;
  while (cur && cur !== document.body) {
    if (isElementVisible(cur)) {
      const cs = window.getComputedStyle(cur);
      if (cs.display !== 'inline' && cs.display !== 'contents') {
        const r = cur.getBoundingClientRect();
        if (r.width >= 40 && r.height >= 24) return cur;
      }
    }
    cur = cur.parentElement;
  }
  return document.body;
}

/**
 * Capture a visual PNG screenshot of the selected Range or Element.
 *
 * Uses `modern-screenshot`'s `domToCanvas()` with temporary `canvas.toDataURL`
 * overrides backed by `canvasMap` (pre-captured via `viewerApp.captureOnce`
 * for threeBrain WebGPU/WebGL2 and `readCanvas` for WebGL/2D), so GPU canvases
 * render accurately instead of appearing blank. Crops tightly around the
 * selection with context padding and caps output dimensions for fast transport.
 *
 * @param {Range|Element} target
 * @param {Map<HTMLCanvasElement, string>} canvasMap
 * @param {object} [opts]
 * @returns {Promise<{data_base64: string, mime_type: string, width: number, height: number}|null>}
 */
export async function captureSelectionScreenshot(target, canvasMap = new Map(), opts = {}) {
  const padding = opts.padding ?? 16;
  const maxWidth = opts.maxWidth ?? 1600;
  const maxHeight = opts.maxHeight ?? 1600;
  const scale = opts.scale ?? Math.min(window.devicePixelRatio || 1, 2);

  const container = pickScreenshotContainer(target);
  if (!container || !isElementVisible(container)) return null;

  const containerRect = getEffectiveRect(container);
  const targetRect =
    target instanceof Range ? target.getBoundingClientRect() : getEffectiveRect(target);
  if (containerRect.width <= 0 || containerRect.height <= 0) return null;

  // Make sure every visible canvas inside `container` is in `canvasMap`
  const containerCanvases = Array.from(container.querySelectorAll('canvas')).filter(
    (c) => isElementVisible(c) && !canvasMap.has(c)
  );
  if (containerCanvases.length > 0) {
    const extra = await captureCanvasesBatch(containerCanvases);
    for (const [c, uri] of extra.entries()) {
      canvasMap.set(c, uri);
    }
  }

  // Temporarily override `toDataURL` on captured canvases so modern-screenshot's
  // `cloneCanvas` receives the real WebGPU / WebGL2 frame instead of a blank buffer
  const patched = [];
  for (const [canvas, uri] of canvasMap.entries()) {
    if (!container.contains(canvas) && container !== canvas) continue;
    const hadOwn = Object.prototype.hasOwnProperty.call(canvas, 'toDataURL');
    const prev = canvas.toDataURL;
    canvas.toDataURL = () => uri;
    patched.push({ canvas, hadOwn, prev });
  }

  let rendered = null;
  try {
    const bodyBg = window.getComputedStyle(document.body).backgroundColor;
    const bgColor =
      bodyBg && bodyBg !== 'rgba(0, 0, 0, 0)' && bodyBg !== 'transparent'
        ? bodyBg
        : document.body.classList.contains('dark-mode')
          ? '#343a40'
          : '#ffffff';

    rendered = await domToCanvas(container, {
      scale,
      backgroundColor: bgColor,
      timeout: 5000,
      font: false,
      filter: (node) => {
        if (node.nodeType !== Node.ELEMENT_NODE) return true;
        const el = node;
        if (
          el.classList.contains('shidashi-comment-ui') ||
          el.classList.contains('shidashi-output-widget-container') ||
          el.classList.contains('shidashi-back-to-top')
        ) {
          return false;
        }
        // Skip hidden subtrees (inactive tabs, collapsed cards, display:none)
        if (el !== container && !isElementVisible(el)) {
          return false;
        }
        return true;
      },
    });
  } catch (e) {
    console.warn('[shidashi comments] domToCanvas screenshot failed:', e);
    rendered = null;
  } finally {
    for (const { canvas, hadOwn, prev } of patched) {
      if (hadOwn) {
        canvas.toDataURL = prev;
      } else {
        delete canvas.toDataURL;
      }
    }
  }

  if (!rendered || !rendered.width || !rendered.height) {
    // Graceful fallback: return primary captured canvas if present
    for (const [canvas, uri] of canvasMap.entries()) {
      if (container.contains(canvas) || container === canvas) {
        return splitDataUrl(uri, canvas.width, canvas.height);
      }
    }
    return null;
  }

  // Crop rendered canvas tightly around targetRect (relative to containerRect)
  const scaleX = rendered.width / containerRect.width;
  const scaleY = rendered.height / containerRect.height;

  const selLeft = Math.max(0, targetRect.left - containerRect.left - padding);
  const selTop = Math.max(0, targetRect.top - containerRect.top - padding);
  const selRight = Math.min(
    containerRect.width,
    targetRect.right - containerRect.left + padding
  );
  const selBottom = Math.min(
    containerRect.height,
    targetRect.bottom - containerRect.top + padding
  );

  const cropX = Math.max(0, Math.floor(selLeft * scaleX));
  const cropY = Math.max(0, Math.floor(selTop * scaleY));
  const cropW = Math.max(1, Math.min(rendered.width - cropX, Math.ceil((selRight - selLeft) * scaleX)));
  const cropH = Math.max(1, Math.min(rendered.height - cropY, Math.ceil((selBottom - selTop) * scaleY)));

  // Cap final dimensions to keep Shiny WebSocket messages responsive
  const shrink = Math.min(1, maxWidth / cropW, maxHeight / cropH);
  const outW = Math.max(1, Math.round(cropW * shrink));
  const outH = Math.max(1, Math.round(cropH * shrink));

  const out = document.createElement('canvas');
  out.width = outW;
  out.height = outH;
  const ctx = out.getContext('2d');
  ctx.drawImage(rendered, cropX, cropY, cropW, cropH, 0, 0, outW, outH);

  // Subtle highlight indicator for inline text selections only (avoid covering
  // multi-block widgets/plots/tables with opaque block-sized boxes)
  if (target instanceof Range && targetRect.width > 0 && targetRect.height > 0) {
    const rects = Array.from(target.getClientRects()).filter(
      (r) => r.width > 0 && r.height > 0 && r.height <= 42
    );
    if (rects.length > 0 && rects.length <= 24) {
      ctx.save();
      ctx.fillStyle = 'rgba(255, 193, 7, 0.2)';
      for (const r of rects) {
        const rx = (r.left - containerRect.left - selLeft) * scaleX * shrink;
        const ry = (r.top - containerRect.top - selTop) * scaleY * shrink;
        const rw = r.width * scaleX * shrink;
        const rh = r.height * scaleY * shrink;
        ctx.fillRect(rx, ry, rw, rh);
      }
      ctx.restore();
    }
  }

  try {
    return splitDataUrl(out.toDataURL('image/png'), outW, outH);
  } catch (e) {
    return null;
  }
}

function splitDataUrl(dataUrl, width = 0, height = 0) {
  if (typeof dataUrl !== 'string' || !dataUrl.startsWith('data:')) return null;
  const comma = dataUrl.indexOf(',');
  if (comma === -1) return null;
  const header = dataUrl.slice(5, comma);
  const mime = header.replace(/;base64$/i, '') || 'image/png';
  const b64 = dataUrl.slice(comma + 1);
  if (!b64) return null;
  return {
    mime_type: mime,
    data_base64: b64,
    width: Math.round(width || 0),
    height: Math.round(height || 0),
  };
}

// ============================================================================
// Selection intersection helper
// ============================================================================

/**
 * Determine whether `el` intersects or encloses `target` (a Range or Element).
 */
export function targetCoversElement(target, el) {
  if (!target || !el) return false;
  if (target instanceof Range) {
    const anc =
      target.commonAncestorContainer.nodeType === Node.ELEMENT_NODE
        ? target.commonAncestorContainer
        : target.commonAncestorContainer.parentElement;
    if (anc && (el === anc || el.contains(anc))) return true;
    try {
      return target.intersectsNode(el);
    } catch (e) {
      return false;
    }
  }
  return target === el || target.contains(el) || el.contains(target);
}

/**
 * Collect candidate elements matching `selector` that are covered by `target`
 * (either intersecting the Range or inside/enclosing the target Element).
 */
function findCoveredElements(target, selector) {
  const scope =
    target instanceof Range
      ? target.commonAncestorContainer.nodeType === Node.ELEMENT_NODE
        ? target.commonAncestorContainer
        : target.commonAncestorContainer.parentElement
      : target;

  const found = new Set();
  if (scope) {
    // Check ancestors
    let cur = scope;
    while (cur && cur.nodeType === Node.ELEMENT_NODE && cur !== document.body) {
      if (cur.matches && cur.matches(selector)) found.add(cur);
      cur = cur.parentElement;
    }
    // Check descendants
    if (scope.querySelectorAll) {
      scope.querySelectorAll(selector).forEach((el) => {
        if (targetCoversElement(target, el)) found.add(el);
      });
    }
  }
  return Array.from(found);
}

// ============================================================================
// Visible-only Figures extraction
// ============================================================================

function isUiIcon(el) {
  if (
    el.closest(
      '.shidashi-comment-ui, .shidashi-output-widget-container, .shidashi-back-to-top, .shidashi-sidebar, button, a.btn, .nav-icon'
    )
  ) {
    return true;
  }
  const rect = el.getBoundingClientRect();
  const inShinyOutput = !!el.closest(
    '.shiny-bound-output, .threejs-brain-canvas, .html-widget, .shiny-plot-output, .shiny-image-output'
  );
  if (!inShinyOutput && (rect.width < 32 || rect.height < 32)) {
    return true;
  }
  return false;
}

function figureNameFor(el, index) {
  const owner = el.closest(
    '.shiny-bound-output[id], .threejs-brain-canvas[id], .html-widget[id]'
  );
  const raw =
    (owner && owner.id) ||
    el.id ||
    el.getAttribute('alt') ||
    el.tagName.toLowerCase();
  const clean = String(raw)
    .replace(/[^a-zA-Z0-9_-]+/g, '_')
    .replace(/^_+|_+$/g, '')
    .slice(0, 48);
  return clean || `figure_${index + 1}`;
}

/**
 * Extract visible figures (canvas — including threeBrain WebGPU/WebGL2 —
 * svg, img) covered by `target`. Excludes hidden elements and tiny UI icons.
 *
 * @param {Range|Element} target
 * @param {Map<HTMLCanvasElement, string>} canvasMap
 * @param {object} [opts]
 * @returns {Promise<Array<object>>}
 */
export async function extractVisibleFigures(target, canvasMap = new Map(), opts = {}) {
  const maxFigures = opts.maxFigures ?? 5;
  const candidates = findCoveredElements(target, 'canvas, svg, img').filter(
    (el) => isElementVisible(el) && !isUiIcon(el)
  );

  // Deduplicate nested SVGs (skip <svg> inside another candidate <svg>)
  const deduped = candidates.filter((el) => {
    if (el.tagName.toLowerCase() === 'svg') {
      const parentSvg = el.parentElement?.closest('svg');
      if (parentSvg && candidates.includes(parentSvg)) return false;
    }
    return true;
  });

  // Pre-capture any canvases not yet in canvasMap (one batched pass for threeBrain)
  const missingCanvases = deduped.filter(
    (el) => el.tagName === 'CANVAS' && !canvasMap.has(el)
  );
  if (missingCanvases.length > 0) {
    const extra = await captureCanvasesBatch(missingCanvases);
    for (const [c, uri] of extra.entries()) {
      canvasMap.set(c, uri);
    }
  }

  const figures = [];
  for (let i = 0; i < deduped.length && figures.length < maxFigures; i++) {
    const el = deduped[i];
    const tag = el.tagName.toLowerCase();
    const rect = el.getBoundingClientRect();
    let dataUrl = null;

    if (tag === 'canvas') {
      dataUrl = canvasMap.get(el) || readCanvas(el);
    } else if (tag === 'svg') {
      dataUrl = await captureSVG(el);
    } else if (tag === 'img') {
      dataUrl = captureImageElement(el);
    }

    const parsed = splitDataUrl(dataUrl, rect.width, rect.height);
    if (!parsed) continue;

    figures.push({
      name: figureNameFor(el, figures.length),
      tag_name: tag,
      source_selector: buildCssSelector(el),
      is_threebrain: !!el.closest('.threejs-brain-canvas'),
      mime_type: parsed.mime_type,
      data_base64: parsed.data_base64,
      width: parsed.width,
      height: parsed.height,
    });
  }

  return figures;
}

// ============================================================================
// Visible-only Tables extraction
// ============================================================================

function tableNameFor(el, index) {
  const owner = el.closest(
    '.shiny-bound-output[id], .dataTables_wrapper[id], .shiny-data-grid[id]'
  );
  const raw = (owner && owner.id) || el.id || `table_${index + 1}`;
  const clean = String(raw)
    .replace(/[^a-zA-Z0-9_-]+/g, '_')
    .replace(/^_+|_+$/g, '')
    .slice(0, 48);
  return clean || `table_${index + 1}`;
}

function visibleRowCells(tr) {
  return Array.from(tr.children)
    .filter(
      (cell) =>
        (cell.tagName === 'TH' || cell.tagName === 'TD') && isElementVisible(cell)
    )
    .map((cell) => (cell.innerText || cell.textContent || '').replace(/\s+/g, ' ').trim());
}

/**
 * Extract headers & visible rows from a standard HTML <table> (or merged
 * DataTables scrollHead + scrollBody pair).
 */
function parseHtmlTable(tableEl, headerTableEl, maxRows, maxCols) {
  let headers = [];
  const headerSource = headerTableEl || tableEl;

  // Read visible header rows from <thead> (or first <tr> with <th>)
  const thead = headerSource.querySelector(':scope > thead');
  if (thead && isElementVisible(thead)) {
    const headerRows = Array.from(thead.querySelectorAll(':scope > tr')).filter(
      isElementVisible
    );
    if (headerRows.length > 0) {
      headers = visibleRowCells(headerRows[headerRows.length - 1]).slice(0, maxCols);
    }
  }

  const rows = [];
  const bodies = Array.from(tableEl.querySelectorAll(':scope > tbody'));
  const trCandidates =
    bodies.length > 0
      ? bodies.flatMap((tb) => Array.from(tb.querySelectorAll(':scope > tr')))
      : Array.from(tableEl.querySelectorAll(':scope > tr'));

  let totalVisibleRows = 0;
  for (const tr of trCandidates) {
    if (!isElementVisible(tr)) continue;
    // Skip rows that are pure headers if we didn't have a <thead>
    const thOnly =
      tr.children.length > 0 &&
      Array.from(tr.children).every((c) => c.tagName === 'TH');
    if (thOnly && headers.length === 0) {
      headers = visibleRowCells(tr).slice(0, maxCols);
      continue;
    }
    const cells = visibleRowCells(tr).slice(0, maxCols);
    if (!cells.length) continue;
    totalVisibleRows++;
    if (rows.length < maxRows) {
      rows.push(cells);
    }
  }

  const totalCols = Math.max(
    headers.length,
    ...rows.map((r) => r.length),
    0
  );
  if (totalCols === 0 || (headers.length === 0 && rows.length === 0)) {
    return null;
  }

  return {
    headers,
    rows,
    total_rows: totalVisibleRows,
    total_cols: totalCols,
    truncated: totalVisibleRows > rows.length,
  };
}

/**
 * Extract an ARIA [role="grid"] or [role="table"] (e.g., reactable).
 */
function parseAriaTable(gridEl, maxRows, maxCols) {
  const rowEls = Array.from(gridEl.querySelectorAll('[role="row"]')).filter(
    isElementVisible
  );
  let headers = [];
  const rows = [];
  let totalVisibleRows = 0;

  for (const rowEl of rowEls) {
    const headerCells = Array.from(
      rowEl.querySelectorAll('[role="columnheader"]')
    ).filter(isElementVisible);
    if (headerCells.length > 0 && headers.length === 0) {
      headers = headerCells
        .map((c) => (c.innerText || c.textContent || '').replace(/\s+/g, ' ').trim())
        .slice(0, maxCols);
      continue;
    }
    const dataCells = Array.from(
      rowEl.querySelectorAll('[role="gridcell"], [role="cell"]')
    ).filter(isElementVisible);
    if (!dataCells.length) continue;
    totalVisibleRows++;
    if (rows.length < maxRows) {
      rows.push(
        dataCells
          .map((c) => (c.innerText || c.textContent || '').replace(/\s+/g, ' ').trim())
          .slice(0, maxCols)
      );
    }
  }

  const totalCols = Math.max(headers.length, ...rows.map((r) => r.length), 0);
  if (totalCols === 0 || (headers.length === 0 && rows.length === 0)) return null;
  return {
    headers,
    rows,
    total_rows: totalVisibleRows,
    total_cols: totalCols,
    truncated: totalVisibleRows > rows.length,
  };
}

/**
 * Extract all visible tables covered by `target`.
 * Deduplicates DataTables `.dataTables_scroll` split header/body pairs and
 * ignores hidden tabs, collapsed cards, and hidden rows/columns.
 *
 * @param {Range|Element} target
 * @param {object} [opts]
 * @returns {Array<object>}
 */
export function extractVisibleTables(target, opts = {}) {
  const maxTables = opts.maxTables ?? 5;
  const maxRows = opts.maxRows ?? 500;
  const maxCols = opts.maxCols ?? 100;

  const candidates = findCoveredElements(
    target,
    'table, [role="grid"], [role="table"]'
  ).filter((el) => isElementVisible(el) && !el.closest('.shidashi-comment-ui'));

  const handledScrollWrappers = new Set();
  const tables = [];

  for (const el of candidates) {
    if (tables.length >= maxTables) break;

    if (el.tagName === 'TABLE') {
      // Handle DataTables scroll-split tables (.dataTables_scrollHead + .dataTables_scrollBody)
      const dtScroll = el.closest('.dataTables_scroll');
      if (dtScroll) {
        if (handledScrollWrappers.has(dtScroll)) continue;
        handledScrollWrappers.add(dtScroll);
        const headTable = dtScroll.querySelector('.dataTables_scrollHead table');
        const bodyTable = dtScroll.querySelector('.dataTables_scrollBody table');
        const parsed = parseHtmlTable(
          bodyTable || el,
          headTable && isElementVisible(headTable) ? headTable : null,
          maxRows,
          maxCols
        );
        if (parsed) {
          tables.push({
            name: tableNameFor(bodyTable || el, tables.length),
            source_selector: buildCssSelector(bodyTable || el),
            ...parsed,
          });
        }
        continue;
      }

      // Skip nested layout tables if parent table is already captured
      if (el.parentElement?.closest('table') && candidates.includes(el.parentElement.closest('table'))) {
        continue;
      }

      const parsed = parseHtmlTable(el, null, maxRows, maxCols);
      if (parsed) {
        tables.push({
          name: tableNameFor(el, tables.length),
          source_selector: buildCssSelector(el),
          ...parsed,
        });
      }
    } else {
      // ARIA grid/table — skip if it contains a real <table> we already process
      if (el.querySelector('table')) continue;
      const parsed = parseAriaTable(el, maxRows, maxCols);
      if (parsed) {
        tables.push({
          name: tableNameFor(el, tables.length),
          source_selector: buildCssSelector(el),
          ...parsed,
        });
      }
    }
  }

  return tables;
}

// ============================================================================
// Visible HTML & Markdown extraction
// ============================================================================

/**
 * Strip script/style bodies, shorten long inline data URIs, collapse excess
 * whitespace, and trim to `maxChars` cleanly on a tag boundary.
 */
export function trimHtmlForWire(html, maxChars = 20000) {
  let out = String(html || '');
  if (!out) return '';

  // Shorten long inline data URIs
  out = out.replace(
    /(data:[^,"'\s)]*,)([^"'\s)<>]{100,})/g,
    (_, prefix, body) => `${prefix}...(${body.length} characters omitted)`
  );
  // Strip script and style bodies
  out = out.replace(
    /(<(script|style)\b[^>]*>)[\s\S]*?(<\/\2\s*>)/gi,
    '$1...(omitted)$3'
  );
  out = out.replace(/>\s+</g, '><').replace(/\s{2,}/g, ' ').trim();

  if (out.length <= maxChars) return out;
  let kept = out.slice(0, maxChars);
  const lastTagEnd = kept.lastIndexOf('>');
  if (lastTagEnd > 0 && maxChars - lastTagEnd <= 200) {
    kept = kept.slice(0, lastTagEnd + 1);
  }
  return `${kept}\n<!-- [shidashi] trimmed: showing ${kept.length} of ${out.length} characters -->`;
}

/**
 * Extract visible-only HTML, Markdown, and plain text for a Range or Element.
 * Hidden elements (inactive tabs, collapsed cards, display:none, comment UI)
 * are omitted from the cloned output.
 */
export function extractVisibleContent(target, opts = {}) {
  const maxHtmlChars = opts.maxHtmlChars ?? 20000;
  const maxTextChars = opts.maxTextChars ?? 10000;

  // Mark invisible descendants briefly so they can be pruned from the cloned tree
  const rootEl =
    target instanceof Range
      ? target.commonAncestorContainer.nodeType === Node.ELEMENT_NODE
        ? target.commonAncestorContainer
        : target.commonAncestorContainer.parentElement
      : target;

  const marked = [];
  if (rootEl && rootEl.querySelectorAll) {
    rootEl.querySelectorAll('*').forEach((el) => {
      if (
        el.classList.contains('shidashi-comment-ui') ||
        el.classList.contains('shidashi-output-widget-container') ||
        el.tagName === 'SCRIPT' ||
        el.tagName === 'STYLE' ||
        !isElementVisible(el)
      ) {
        el.setAttribute('data-shidashi-prune', '1');
        marked.push(el);
      }
    });
  }

  let wrapper;
  try {
    wrapper = document.createElement('div');
    if (target instanceof Range) {
      wrapper.appendChild(target.cloneContents());
    } else if (target && target.cloneNode) {
      wrapper.appendChild(target.cloneNode(true));
    }
  } finally {
    for (const el of marked) {
      el.removeAttribute('data-shidashi-prune');
    }
  }

  // Prune hidden/script/comment-UI elements and redact password inputs from clone
  wrapper.querySelectorAll('[data-shidashi-prune="1"]').forEach((el) => el.remove());
  wrapper.querySelectorAll('input[type="password"]').forEach((el) => {
    el.setAttribute('value', '[redacted]');
  });

  const rawHtml = wrapper.innerHTML || '';
  const html = trimHtmlForWire(rawHtml, maxHtmlChars);
  let markdown = htmlToMarkdown(wrapper);
  if (markdown.length > maxTextChars) {
    markdown = markdown.slice(0, maxTextChars) + '\n\n...(trimmed)';
  }

  let text =
    target instanceof Range
      ? target.toString()
      : wrapper.textContent || '';
  text = String(text || '').replace(/\s+\n/g, '\n').trim();
  if (!text) {
    text = (wrapper.textContent || '').replace(/\s+/g, ' ').trim();
  }
  if (text.length > maxTextChars) {
    text = text.slice(0, maxTextChars) + '...(trimmed)';
  }

  return { text, html, markdown };
}
