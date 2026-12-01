(() => {
  'use strict';

  const script = document.currentScript;
  if (!script || document.querySelector('pu-assistant-widget')) return;
  const origin = new URL(script.src).origin;
  const widgetUrl = new URL('../widget', script.src);

  function mount() {
    if (document.querySelector('pu-assistant-widget')) return;
    const mountPoint = document.createElement('pu-assistant-widget');
    const shadow = mountPoint.attachShadow({ mode: 'open' });
    const stylesheet = document.createElement('link');
    stylesheet.rel = 'stylesheet';
    stylesheet.href = new URL('embed.css', script.src);
    const launcher = document.createElement('button');
    launcher.type = 'button';
    launcher.className = 'launcher';
    launcher.setAttribute('aria-controls', 'pu-widget-panel');
    launcher.setAttribute('aria-expanded', 'false');
    launcher.setAttribute('aria-label', 'Open PU Assistant');
    const crest = document.createElement('img');
    crest.className = 'mark';
    crest.alt = '';
    crest.src = new URL('pu-crest.jpg', script.src);
    const label = document.createElement('span');
    label.textContent = 'Ask PU';
    launcher.append(crest, label);
    const frame = document.createElement('iframe');
    frame.id = 'pu-widget-panel';
    frame.className = 'panel';
    frame.title = 'Panjab University Assistant';
    frame.referrerPolicy = 'origin';
    frame.hidden = true;
    const loading = document.createElement('span');
    loading.className = 'visually-hidden';
    loading.setAttribute('role', 'status');

    const emergencyClose = document.createElement('button');
    emergencyClose.type = 'button';
    emergencyClose.className = 'emergency-close';
    emergencyClose.textContent = 'Close assistant';
    emergencyClose.hidden = true;
    let loaded = false;
    let ready = false;
    function updatePageContext() {
      // Opt in only on public pages. Never send host markup, search parameters or fragments.
      const allowed = script.hasAttribute('data-page-context') &&
        (location.hostname === 'puchd.ac.in' || location.hostname.endsWith('.puchd.ac.in'));
      const url = allowed ? location.origin + location.pathname : null;
      frame.contentWindow.postMessage({ type: 'pu-assistant:page', url }, origin);
    }
    function setOpen(open, focus = true) {
      if (open && !frame.hasAttribute('src')) frame.src = widgetUrl.href;
      frame.hidden = !open;
      launcher.hidden = open;
      emergencyClose.hidden = !open || ready;
      launcher.setAttribute('aria-expanded', String(open));
      if (open) {
        if (ready) updatePageContext();
        loading.textContent = loaded ? '' : 'Loading PU Assistant';
        if (focus) {
          frame.focus();
          if (loaded) frame.contentWindow.postMessage({ type: 'pu-assistant:focus' }, origin);
        }
      } else {
        loading.textContent = '';
        if (focus) launcher.focus();
      }
    }
    frame.addEventListener('load', () => {
      loaded = true;
      loading.textContent = '';
      if (!frame.hidden && shadow.activeElement === frame) {
        frame.contentWindow.postMessage({ type: 'pu-assistant:focus' }, origin);
      }
    });
    launcher.addEventListener('click', () => setOpen(true));
    emergencyClose.addEventListener('click', () => setOpen(false));
    window.addEventListener('message', event => {
      if (event.origin !== origin || event.source !== frame.contentWindow) return;
      if (event.data?.type === 'pu-assistant:ready') {
        ready = true;
        updatePageContext();
        emergencyClose.hidden = true;
      } else if (event.data?.type === 'pu-assistant:close' && !frame.hidden) {
        setOpen(false);
      }
    });
    window.addEventListener('popstate', () => { if (ready) updatePageContext(); });
    document.addEventListener('pu-assistant:page-changed', () => { if (ready) updatePageContext(); });
    shadow.append(stylesheet, launcher, frame, emergencyClose, loading);
    document.body.append(mountPoint);
    document.addEventListener('click', event => {
      if (event.target instanceof Element && event.target.closest('[data-pu-assistant-open]')) setOpen(true);
    });
    if (script.hasAttribute('data-open')) setOpen(true, false);
  }

  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', mount, { once: true });
  else mount();
})();
