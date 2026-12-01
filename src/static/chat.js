const chatContainer = document.getElementById('chat-messages');
const userInput = document.getElementById('user-input');
const sendBtn = document.getElementById('send-btn');
const accountButton = document.getElementById('account-button');
const newChatButton = document.getElementById('new-chat');
let currentPage = null;
const imageInput = document.getElementById('image-input');
const attachmentPreview = document.getElementById('attachment-preview');
const thumbnail = document.getElementById('attachment-thumbnail');
const publicImage = document.getElementById('attachment-public');
const pickImage = document.getElementById('pick-image');
let imageUploads = false;
let objectUrl = null;
let configured = false;
let isGenerating = false;
let signInRequired = false;
let controller = null;
let retryMessage = null;
let retryTurns = [];
const stopChat = document.getElementById('stop-chat');
const retryChat = document.createElement('button');
retryChat.type = 'button';
retryChat.className = 'reply-retry';
retryChat.textContent = 'Try again';
retryChat.setAttribute('aria-label', 'Retry this question');
const chatStatus = document.getElementById('chat-status');
stopChat.onclick = () => controller?.abort();
retryChat.onclick = () => {
  if (!retryMessage || isGenerating) return;
  if (userInput.value.trim() || imageInput.files.length) {
    chatStatus.textContent = 'Send or clear your current draft before retrying the earlier question.';
    userInput.focus();
    return;
  }
  userInput.value = retryMessage;
  for (const turn of retryTurns) turn.remove();
  handleSend();
};
function clearRetry() {
  retryMessage = null;
  retryTurns = [];
  retryChat.remove();
  chatStatus.textContent = '';
  document.querySelector('.composer-status').classList.remove('is-error');
}
function showReplyRetry(question, userTurn, assistantNode) {
  retryMessage = question;
  retryTurns = [userTurn, assistantNode];
  assistantNode.classList.add('turn-failed');
  assistantNode.querySelector('.answer-card').append(retryChat);
}
let supabaseClient;
let session;
let activeConversation = null;

document.addEventListener('DOMContentLoaded', async () => {
  try {
    const response = await fetch('/api/chat/config');
    if (!response.ok) throw new Error('Configuration unavailable');
    const { supabase: config, sign_in_required, image_uploads, image_provider } = await response.json();
    configured = true;
    syncComposer();
    imageUploads = Boolean(image_uploads);
    document.getElementById('attachment-consent-label').textContent =
      `Confirm this is a public PU image. Send to ${image_provider === 'groq' ? 'Groq' : 'Google Gemini'}.`;
    signInRequired = Boolean(sign_in_required);
    if (!config || !window.supabase) return;
    supabaseClient = window.supabase.createClient(config.url, config.publishable_key);
    accountButton.hidden = false;
    supabaseClient.auth.onAuthStateChange((_event, nextSession) => {
      const sameUser = session?.user.id === nextSession?.user.id;
      session = nextSession;
      if (!sameUser) {
        controller?.abort();
        clearRetry();
        clearImage();
        userInput.value = '';
        autoResizeTextarea();
        activeConversation = null;
        showWelcome();
      }
      const action = session ? 'Sign out' : 'Sign in';
      accountButton.title = action;
      accountButton.setAttribute('aria-label', action);
      accountButton.classList.toggle('signed-in', Boolean(session));
      pickImage.hidden = !session || !imageUploads;
    });
  } catch {
    chatStatus.textContent = 'The assistant could not load. Reload the page to retry.';
  }
});

function setSaveStatus(text) {
  document.getElementById('save-status').textContent = text;
}

async function accountAction() {
  if (!supabaseClient || isGenerating) return;
  if (session) {
    const { error } = await supabaseClient.auth.signOut({ scope: 'local' });
    if (error) setSaveStatus('Could not sign out. Please try again.');
  } else {
    document.getElementById('account-dialog').showModal();
  }
}

async function authenticate(event) {
  event.preventDefault();
  const status = document.getElementById('account-status');
  const data = new FormData(event.currentTarget);
  const credentials = { email: data.get('email').trim(), password: data.get('password') };
  const dialog = document.getElementById('account-dialog');
  status.textContent = 'Connecting…';
  try {
    const result = event.submitter?.value === 'sign-up'
      ? await supabaseClient.auth.signUp({ ...credentials, options: { emailRedirectTo: new URL('/widget', location.origin).href } })
      : await supabaseClient.auth.signInWithPassword(credentials);
    if (result.error) throw result.error;
    if (result.data.session) {
      event.target.reset();
      status.textContent = '';
      dialog.close();
    } else {
      status.textContent = 'Check your email to confirm your account, then sign in.';
    }
  } catch (error) {
    status.textContent = error.message || 'Could not sign in.';
  }
}

const feedbackIcons = {
  helpful: '<path d="M7 10v10H3V10h4Zm0 9h11a2 2 0 0 0 2-1.6l1-5A2 2 0 0 0 19 10h-5V6a2 2 0 0 0-2-2l-5 6"/>',
  report: '<path d="M5 21V4m0 1c5-4 9 4 14 0v10c-5 4-9-4-14 0"/>',
  sources: '<path d="M5 3h11l3 3v15H5zM8 10h8m-8 4h8m-8 4h5"/>',
};
function feedbackIcon(name) {
  return `<svg class="icon" viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">${feedbackIcons[name]}</svg>`;
}

function renderFeedback(node, id) {
  const group = node.querySelector('.feedback');
  const helpful = document.createElement('button');
  helpful.type = 'button';
  helpful.innerHTML = feedbackIcon('helpful');
  helpful.title = 'Helpful';
  helpful.setAttribute('aria-label', 'Helpful');
  helpful.setAttribute('aria-pressed', 'false');
  const report = document.createElement('details');
  report.className = 'report-control';
  const summary = document.createElement('summary');
  summary.innerHTML = feedbackIcon('report');
  summary.title = 'Report an issue';
  summary.setAttribute('aria-label', 'Report an issue');
  const options = document.createElement('div');
  options.className = 'report-options';
  const status = document.createElement('span');
  status.className = 'feedback-status';
  status.setAttribute('role', 'status');
  let feedback = null;
  let reason = null;
  let saving = false;
  async function saveFeedback(value, category = null) {
    if (!session || saving) return;
    saving = true;
    if (report.open) {
      report.open = false;
      summary.focus();
    }
    helpful.disabled = true;
    for (const button of options.children) button.disabled = true;
    status.textContent = 'Saving feedback…';
    try {
      const { data, error } = await supabaseClient.auth.getSession();
      if (error || !data.session) throw new Error('Sign in again to leave feedback.');
      const response = await fetch(`/api/chat/turns/${encodeURIComponent(id)}/feedback`, {
        method: 'PATCH',
        headers: {
          'Content-Type': 'application/json',
          Authorization: `Bearer ${data.session.access_token}`,
        },
        body: JSON.stringify({ feedback: value, reason: category }),
      });
      if (!response.ok) {
        const problem = await response.json().catch(() => ({}));
        throw new Error(typeof problem.detail === 'string' ? problem.detail : 'Feedback could not be saved. Try again.');
      }
      feedback = value;
      reason = category;
      helpful.setAttribute('aria-pressed', String(feedback === 1));
      report.classList.toggle('reported', feedback === -1);
      for (const button of options.children) {
        button.setAttribute('aria-pressed', String(button.dataset.reason === reason));
      }
      status.textContent = value === null ? 'Feedback cleared' : value === 1 ? 'Marked helpful' : 'Report sent';
    } catch (error) {
      status.textContent = error.message || 'Feedback could not be saved. Try again.';
    } finally {
      saving = false;
      helpful.disabled = false;
      for (const button of options.children) button.disabled = false;
    }
  }
  helpful.onclick = () => saveFeedback(feedback === 1 ? null : 1);
  for (const [value, text] of [['answer', 'Incorrect answer'], ['evidence', 'Missing or wrong source'],
      ['interface', 'Interface problem']]) {
    const button = document.createElement('button');
    button.type = 'button';
    button.dataset.reason = value;
    button.setAttribute('aria-label', text);
    button.textContent = text;
    button.setAttribute('aria-pressed', 'false');
    button.onclick = () => saveFeedback(reason === value ? null : -1, reason === value ? null : value);
    options.append(button);
  }
  report.addEventListener('keydown', event => {
    if (event.key === 'Escape' && report.open) {
      event.stopPropagation();
      report.open = false;
      summary.focus();
    }
  });
  report.append(summary, options);
  report.addEventListener('toggle', () => {
    if (report.open) options.scrollIntoView({ block: 'nearest' });
  });
  group.append(helpful, report, status);
  group.hidden = false;
  node.querySelector('.answer-actions').hidden = false;
}

function showWelcome() {
  chatContainer.replaceChildren(document.getElementById('welcome-template').content.cloneNode(true));
}

function syncComposer() {
  sendBtn.disabled = !configured || isGenerating || !userInput.value.trim();
  pickImage.disabled = isGenerating;
  imageInput.disabled = isGenerating;
  publicImage.disabled = isGenerating;
  newChatButton.disabled = isGenerating;
  accountButton.disabled = isGenerating;
  sendBtn.hidden = isGenerating;
  chatStatus.classList.toggle('visually-hidden', isGenerating);
  document.querySelector('.composer-status').classList.toggle('is-busy', isGenerating);
  document.getElementById('image-note').hidden = !imageInput.files.length;
  document.getElementById('general-note').hidden = Boolean(imageInput.files.length);
  document.getElementById('remove-image').disabled = isGenerating;
}

function clearImage() {
  if (objectUrl) URL.revokeObjectURL(objectUrl);
  objectUrl = null;
  thumbnail.removeAttribute('src');
  imageInput.value = '';
  publicImage.checked = false;
  attachmentPreview.hidden = true;
  userInput.placeholder = 'Ask a question about PU…';
  syncComposer();
}

pickImage.onclick = () => imageInput.click();
document.getElementById('remove-image').onclick = () => { clearImage(); clearRetry(); };
imageInput.addEventListener('change', () => {
  const file = imageInput.files[0];
  if (!file) return;
  clearRetry();
  const allowed = ['image/jpeg', 'image/png', 'image/webp'];
  if (!allowed.includes(file.type) || file.size > 3 * 1024 * 1024 || !file.size) {
    clearImage();
    chatStatus.textContent = 'Choose a JPEG, PNG, or WebP image up to 3 MB.';
    return;
  }
  if (objectUrl) URL.revokeObjectURL(objectUrl);
  objectUrl = URL.createObjectURL(file);
  thumbnail.src = objectUrl;
  document.getElementById('attachment-name').textContent = file.name;
  publicImage.checked = false;
  attachmentPreview.hidden = false;
  document.getElementById('attachment-info').textContent = `${file.type.split('/')[1].toUpperCase()} · ${Math.max(1, Math.round(file.size / 1024))} KB`;
  userInput.placeholder = 'Ask about this image…';
  syncComposer();
  userInput.focus();
});

async function encodeImage(file) {
  const data = await new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(reader.result);
    reader.onerror = () => reject(new Error('Could not read the image.'));
    reader.readAsDataURL(file);
  });
  return data.slice(data.indexOf(',') + 1);
}

function autoResizeTextarea() {
  syncComposer();
  userInput.style.height = 'auto';
  userInput.style.height = Math.min(userInput.scrollHeight, 140) + 'px';
}
userInput.addEventListener('input', autoResizeTextarea);

function handleKeyDown(e) {
  if (e.key === 'Enter' && !e.shiftKey && !e.isComposing && !matchMedia('(pointer: coarse)').matches) {
    e.preventDefault();
    handleSend(e);
  }
}

function newConversation() {
  if (isGenerating) return;
  clearRetry();
  clearImage();
  activeConversation = null;
  userInput.value = '';
  autoResizeTextarea();
  showWelcome();
  userInput.focus();
}

function scrollToBottom() {
  chatContainer.scrollTop = chatContainer.scrollHeight;
}

async function handleSend(e) {
  if (e) e.preventDefault();
  const message = userInput.value.trim();
  if (!message || isGenerating || !configured) return;
  const file = imageInput.files[0];
  if (file && (!session || !imageUploads || !publicImage.checked)) {
    chatStatus.textContent = 'Confirm that the image is public before sending.';
    return;
  }
  if (file && message.length > 1500) {
    chatStatus.textContent = 'Keep image questions to 1,500 characters.';
    return;
  }
  if (signInRequired && !session) {
    chatStatus.textContent = 'Sign in to ask a question.';
    if (supabaseClient) document.getElementById('account-dialog').showModal();
    return;
  }

  clearRetry();
  controller = new AbortController();
  stopChat.hidden = false;
  chatStatus.textContent = file ? 'Reading image' : 'Preparing reply';
  const requestAccount = session?.user.id;
  let fullAnswer = '';
  let finished = false;
  let saved = false;
  let answerSources = [];
  let followScroll = true;
  let renderFrame = null;

  // Append User Bubble
  const userTurn = appendUserMessage(message, file);
  userInput.value = '';
  userInput.style.height = 'auto';
  isGenerating = true;
  syncComposer();

  // Append Assistant Bubble skeleton
  const assistantNode = appendAssistantMessageSkeleton();
  scrollToBottom();

  try {
    const headers = { 'Content-Type': 'application/json' };
    if (session) {
      const { data, error } = await supabaseClient.auth.getSession();
      if (error || !data.session) throw new Error('Sign in again to save your chat.');
      headers.Authorization = `Bearer ${data.session.access_token}`;
    }
    // Connect to SSE stream endpoint
    const payload = file
      ? { message, page_url: currentPage, content_type: file.type, data: await encodeImage(file), public: true }
      : { message, page_url: currentPage, top_k: 5, conversation_id: activeConversation, save: Boolean(session) };
    const response = await fetch(file ? '/api/chat/image' : '/api/chat/stream', {
      method: 'POST',
      signal: controller.signal,
      headers,
      body: JSON.stringify(payload)
    });

    if (!response.ok) {
      const problem = await response.json().catch(() => ({}));
      const seconds = Number(response.headers.get('Retry-After'));
      const detail = typeof problem.detail === 'string' ? problem.detail : 'The request could not be completed.';
      let notice = detail;
      if (Number.isFinite(seconds) && seconds > 0) {
        if (seconds >= 3600) {
          const reset = new Date(Date.now() + seconds * 1000);
          const localTime = new Intl.DateTimeFormat(undefined, {
            weekday: 'short', hour: 'numeric', minute: '2-digit', timeZoneName: 'short',
          }).format(reset);
          notice += ` Try again after ${localTime}.`;
        } else {
          const unit = seconds >= 60 ? 'minute' : 'second';
          const wait = Math.ceil(seconds / (unit === 'minute' ? 60 : 1));
          notice += ` Try again in about ${wait} ${unit}${wait === 1 ? '' : 's'}.`;
        }
      }
      const error = new Error(notice);
      error.status = response.status;
      throw error;
    }

    if (file) {
      const result = await response.json();
      fullAnswer = result.answer;
      const label = document.createElement('p');
      label.className = 'answer-label';
      label.textContent = result.citations?.length ? 'Image and PU sources' : 'From your image';
      assistantNode.querySelector('.markdown-body').before(label);
      renderMarkdown(assistantNode, fullAnswer, false);
      renderCitations(assistantNode, result.citations);
      clearImage();
      chatStatus.textContent = '';
      scrollToBottom();
      return;
    }

    const reader = response.body.getReader();
    const decoder = new TextDecoder('utf-8');
    let buffer = '';

    while (true) {
      const { value, done } = await reader.read();
      if (done) break;

      buffer += decoder.decode(value, { stream: true });
      const lines = buffer.split('\n\n');
      buffer = lines.pop(); // Retain remainder

      for (const line of lines) {
        if (line.startsWith('data: ')) {
          const dataStr = line.slice(6).trim();
          if (!dataStr) continue;
          const data = JSON.parse(dataStr);

          if (data.type === 'conversation') {
            activeConversation = data.id;
          } else if (data.type === 'citations') {
            answerSources = data.citations;
            if (typeof data.answer === 'string') {
              if (renderFrame !== null) cancelAnimationFrame(renderFrame);
              renderFrame = null;
              fullAnswer = data.answer;
              renderMarkdown(assistantNode, fullAnswer, false);
              renderCitations(assistantNode, answerSources);
              if (followScroll) scrollToBottom();
            }
          } else if (data.type === 'token') {
            if (!fullAnswer) chatStatus.textContent = 'Reply started';
            followScroll = chatContainer.scrollHeight - chatContainer.scrollTop - chatContainer.clientHeight < 80;
            fullAnswer += data.token;
            if (renderFrame === null) {
              renderFrame = requestAnimationFrame(() => {
                renderFrame = null;
                renderMarkdown(assistantNode, fullAnswer, true);
                if (followScroll) scrollToBottom();
              });
            }
          } else if (data.type === 'saved') {
            saved = true;
            renderFeedback(assistantNode, data.turn_id);
            setSaveStatus('Conversation saved.');
          } else if (data.type === 'save_error') {
            setSaveStatus('This turn could not be saved.');
          } else if (data.type === 'done') {
            if (renderFrame !== null) cancelAnimationFrame(renderFrame);
            renderFrame = null;
            finished = true;
            fullAnswer = typeof data.answer === 'string' ? data.answer : fullAnswer;
            chatStatus.textContent = '';
            if (data.outcome === 'fallback' || data.outcome === 'truncated') {
              showReplyRetry(message, userTurn, assistantNode);
            }
            renderMarkdown(assistantNode, fullAnswer, false);
            renderCitations(assistantNode, answerSources);
            if (followScroll) scrollToBottom();
          }
        }
      }
    }
    if (!finished) throw new Error('The connection closed before the answer finished.');
  } catch (err) {
    if (renderFrame !== null) cancelAnimationFrame(renderFrame);
    if (session?.user.id !== requestAccount) return;
    if (saved) {
      chatStatus.textContent = '';
      renderMarkdown(assistantNode, fullAnswer, false);
      renderCitations(assistantNode, answerSources);
      return;
    }
    const status = err.name === 'AbortError' ? 'Response stopped.' : err.message || 'Something went wrong.';
    chatStatus.textContent = status;
    document.querySelector('.composer-status').classList.toggle('is-error', err.name !== 'AbortError');
    if (file || !fullAnswer) {
      userTurn.remove();
      assistantNode.remove();
      if (!chatContainer.children.length) showWelcome();
      // Do not restore an attachment after the signed-in account changes.
      if (!file || imageInput.files[0] === file) {
        if (file && err.status === 400) clearImage();
        if (!userInput.value.trim()) userInput.value = message;
        autoResizeTextarea();
      }
    } else {
      showReplyRetry(message, userTurn, assistantNode);
      renderMarkdown(assistantNode, fullAnswer, false);
    }
  } finally {
    controller = null;
    stopChat.hidden = true;
    isGenerating = false;
    syncComposer();
    if (document.hasFocus()) userInput.focus();
  }
}

function appendUserMessage(text, file = null) {
  chatContainer.querySelector('.welcome')?.remove();
  const turn = document.createElement('div');
  turn.className = 'turn turn-user';
  const bubble = document.createElement('div');
  bubble.textContent = text;
  if (file) {
    const label = document.createElement('span');
    label.className = 'sent-attachment';
    label.textContent = file.name;
    bubble.append(label);
  }
  turn.append(bubble);
  chatContainer.append(turn);
  scrollToBottom();
  return turn;
}

function appendAssistantMessageSkeleton() {
  const turn = document.createElement('article');
  turn.className = 'turn turn-assistant';
  turn.setAttribute('aria-label', 'Assistant reply');
  turn.innerHTML = `<img class="university-mark" src="/static/pu-crest.jpg" alt="">
    <div class="answer-card">
      <div class="markdown-body"><span class="thinking" aria-hidden="true"><i></i><i></i><i></i></span></div>
      <div class="answer-actions" hidden>
        <div class="citation-container" hidden></div>
        <div class="feedback" hidden></div>
      </div>
    </div>`;
  chatContainer.append(turn);
  return turn;
}

function renderCitations(assistantNode, citations) {
  const container = assistantNode.querySelector('.citation-container');
  container.replaceChildren();
  container.hidden = true;
  const sources = document.createElement('details');
  const title = document.createElement('summary');
  const list = document.createElement('div');
  list.className = 'source-list';
  const documentLinks = new Map();
  const seen = new Set();
  for (const [index, source] of (citations || []).entries()) {
    let target;
    try { target = new URL(source.source_url); } catch { continue; }
    const host = target.hostname;
    if (!['https:', 'http:'].includes(target.protocol) || target.username || target.password || (
      host !== 'puchd.ac.in' && !host.endsWith('.puchd.ac.in') && host !== 'jacchd.admissions.nic.in'
    )) continue;
    documentLinks.set(source.document || index + 1, target.href);
    if (seen.has(target.href)) continue;
    seen.add(target.href);
    const link = document.createElement('a');
    link.className = 'source-link';
    link.href = target.href;
    link.target = '_blank';
    link.rel = 'noopener noreferrer';
    const page = source.page ? ` · PDF page ${source.page}` : '';
    const label = (source.title || host).replace(/^\d+\.\s+/, "");
    link.textContent = `${source.document || index + 1}. ${label}${page}`;
    list.append(link);
  }
  if (!seen.size) return;
  title.innerHTML = feedbackIcon('sources');
  title.append(`Sources · ${seen.size}`);
  sources.append(title, list);
  container.append(sources);
  container.hidden = false;
  assistantNode.querySelector('.answer-actions').hidden = false;

  // Add citation links after Markdown sanitization, using only verified destinations.
  const body = assistantNode.querySelector('.markdown-body');
  const walker = document.createTreeWalker(body, NodeFilter.SHOW_TEXT);
  const references = [];
  while (walker.nextNode()) if (/\[Document \d+\]/.test(walker.currentNode.data)) references.push(walker.currentNode);
  for (const text of references) {
    const fragment = document.createDocumentFragment();
    let end = 0;
    for (const match of text.data.matchAll(/\[Document (\d+)\]/g)) {
      fragment.append(text.data.slice(end, match.index));
      const href = documentLinks.get(Number(match[1]));
      if (href) {
        const badge = document.createElement('a');
        badge.className = 'citation-badge';
        badge.href = href;
        badge.target = '_blank';
        badge.rel = 'noopener noreferrer';
        badge.textContent = match[1];
        badge.setAttribute('aria-label', `Open source ${match[1]}`);
        fragment.append(badge);
      }
      end = match.index + match[0].length;
    }
    fragment.append(text.data.slice(end));
    text.replaceWith(fragment);
  }
}

function renderMarkdown(assistantNode, text, isStreaming) {
  const body = assistantNode.querySelector('.markdown-body');
  body.classList.toggle('is-streaming', isStreaming);
  if (!window.marked || !window.DOMPurify) {
    body.textContent = text;
    body.style.whiteSpace = 'pre-wrap';
    return;
  }
  body.style.whiteSpace = '';
  body.innerHTML = DOMPurify.sanitize(marked.parse(text), {
    FORBID_TAGS: ['a', 'img', 'video', 'audio', 'iframe', 'style', 'form', 'input', 'button'],
    FORBID_ATTR: ['style', 'id', 'name'],
  });
}


const parentOrigin = window.parent !== window && document.referrer
  ? new URL(document.referrer).origin : null;
const closeWidget = document.getElementById('close-widget');
if (parentOrigin) {
  closeWidget.hidden = false;
  window.parent.postMessage({ type: 'pu-assistant:ready' }, parentOrigin);
  const close = () => window.parent.postMessage({ type: 'pu-assistant:close' }, parentOrigin);
  closeWidget.addEventListener('click', close);
  window.addEventListener('keydown', event => {
    if (event.key === 'Escape' && !document.querySelector('dialog[open]')) close();
  });
  window.addEventListener('message', event => {
    if (event.source !== window.parent || event.origin !== parentOrigin) return;
    if (event.data?.type === 'pu-assistant:focus') userInput.focus();
    if (event.data?.type === 'pu-assistant:page') {
      currentPage = null;
      if (typeof event.data.url !== 'string' || event.data.url.length > 2048) return;
      try {
        const page = new URL(event.data.url);
        if (page.origin === parentOrigin && !page.search && !page.hash) currentPage = page.href;
      } catch { /* Ignore malformed page context. */ }
    }
  });
}

document.getElementById('chat-form').addEventListener('submit', handleSend);
document.getElementById('account-form').addEventListener('submit', authenticate);
document.getElementById('account-button').addEventListener('click', accountAction);
document.getElementById('new-chat').addEventListener('click', newConversation);
userInput.addEventListener('keydown', handleKeyDown);
for (const button of document.querySelectorAll('[data-close]')) {
  button.addEventListener('click', () => button.closest('dialog').close());
}
chatContainer.addEventListener('click', event => {
  const suggestion = event.target.closest('[data-question]');
  if (!suggestion || isGenerating) return;
  userInput.value = suggestion.dataset.question;
  autoResizeTextarea();
  userInput.focus();
});
showWelcome();
