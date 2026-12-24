/**
 * Standalone entry point for Shiny-injected UI Commenting (`use_comments()` /
 * `enable_comments()` in plain R or Python Shiny apps without shidashi's
 * full dashboard template).
 *
 * No-ops when `window.shidashi._comments` is already mounted by index.js.
 */

import $ from 'jquery';
import { ShidashiComments } from './comments.js';

function bootstrapStandaloneComments() {
  if (window.shidashi && window.shidashi._comments) {
    return;
  }
  if (window.__shidashiStandaloneComments) {
    return;
  }

  const controller = new ShidashiComments(null);
  window.__shidashiStandaloneComments = controller;

  let handlersRegistered = false;
  const registerHandlers = () => {
    if (handlersRegistered || !window.Shiny) return;
    handlersRegistered = true;
    window.Shiny.addCustomMessageHandler('shidashi.comments_config', (params) => {
      controller.configure(params || {});
    });
    window.Shiny.addCustomMessageHandler('shidashi.comments_sync', (params) => {
      controller.sync(params || {});
    });
  };

  const notifyWhenReady = () => {
    registerHandlers();
    controller.notifyReady();
  };

  // Handle both cases:
  // 1) Loaded via UI <head> before Shiny initializes
  // 2) Dynamically injected from server via insertUI after Shiny is already running
  if (window.Shiny && window.Shiny.shinyapp && window.Shiny.shinyapp.isConnected()) {
    notifyWhenReady();
  } else {
    $(document).on('shiny:connected', registerHandlers);
    $(document).on('shiny:sessioninitialized', notifyWhenReady);
    // Fallback if Shiny is already initialized without firing another event
    if (window.Shiny && typeof window.Shiny.setInputValue === 'function') {
      registerHandlers();
      setTimeout(() => {
        if (window.Shiny?.shinyapp?.isConnected?.()) {
          controller.notifyReady();
        }
      }, 100);
    }
  }
}

if (document.readyState === 'loading') {
  document.addEventListener('DOMContentLoaded', bootstrapStandaloneComments);
} else {
  bootstrapStandaloneComments();
}
