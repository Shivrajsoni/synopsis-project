const chatContainer = document.getElementById('chat-messages');
const userInput = document.getElementById('user-input');
const sendBtn = document.getElementById('send-btn');
const historyList = document.getElementById('history-list');
let isGenerating = false;
let signInRequired = false;
let controller = null;
let retryMessage = null;
let retryTurns = [];
const stopChat = document.getElementById('stop-chat');
const retryChat = document.getElementById('retry-chat');
const chatStatus = document.getElementById('chat-status');
stopChat.onclick = () => controller?.abort();
retryChat.onclick = () => {
  if (!retryMessage || isGenerating) return;
  userInput.value = retryMessage;
  for (const turn of retryTurns) turn.remove();
  handleSend();
};
function clearRetry() {
  retryMessage = null;
  retryTurns = [];
  retryChat.hidden = true;
  chatStatus.textContent = '';
}
let supabaseClient;
let session;
let activeConversation = null;
let savedConversations = [];

document.addEventListener('DOMContentLoaded', async () => {
  try {
    const response = await fetch('/api/chat/config');
    const { supabase: config, sign_in_required } = await response.json();
    signInRequired = Boolean(sign_in_required);
    if (!config || !window.supabase) return;
    supabaseClient = window.supabase.createClient(config.url, config.publishable_key);
    document.getElementById('account-button').hidden = false;
    supabaseClient.auth.onAuthStateChange((_event, nextSession) => {
      const sameUser = session?.user.id === nextSession?.user.id;
      session = nextSession;
      if (!sameUser) {
        controller?.abort();
        clearRetry();
        activeConversation = null;
        savedConversations = [];
        showWelcome();
      }
      document.getElementById('account-button').textContent = session ? 'Sign out' : 'Sign in';
      document.getElementById('history-mobile').hidden = !session;
      renderHistorySidebar();
      if (session) setTimeout(refreshSavedChats, 0);
    });
  } catch {
    setSaveStatus('Saved chats are unavailable.');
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

async function refreshSavedChats() {
  const userId = session?.user.id;
  if (!userId) return;
  const { data, error } = await supabaseClient.from('conversations')
    .select('id,title').order('updated_at', { ascending: false }).limit(50);
  if (session?.user.id !== userId) return;
  if (error) setSaveStatus('Could not load saved chats.');
  else {
    savedConversations = data;
    renderHistorySidebar();
  }
}

async function loadSavedChat(id) {
  if (!session || isGenerating) return;
  const userId = session.user.id;
  isGenerating = true;
  sendBtn.disabled = true;
  try {
    const { data, error } = await supabaseClient.from('conversation_turns')
      .select('id,user_message,assistant_message,citations,feedback,feedback_reason')
      .eq('conversation_id', id).order('created_at', { ascending: false })
      .order('id', { ascending: false }).limit(100);
    if (error) throw error;
    if (session?.user.id !== userId) return;
    clearRetry();
    activeConversation = id;
    chatContainer.innerHTML = '';
    for (const turn of data.reverse()) {
      appendUserMessage(turn.user_message);
      const node = appendAssistantMessageSkeleton();
      renderMarkdown(node, turn.assistant_message, false);
      renderCitations(node, turn.citations);
      renderFeedback(node, turn.id, turn.feedback, turn.feedback_reason);
    }
    const modal = document.getElementById('saved-chats-dialog');
    if (modal.open) modal.close();
    scrollToBottom();
  } catch {
    setSaveStatus('Could not open that chat.');
  } finally {
    isGenerating = false;
    sendBtn.disabled = false;
  }
}

function renderFeedback(node, id, feedback = null, reason = null) {
  const group = document.createElement('div');
  group.className = 'feedback';
  async function saveFeedback(value, category = null) {
    if (!session) return;
    const { data, error } = await supabaseClient.from('conversation_turns')
      .update({ feedback: value, feedback_reason: category }).eq('id', id).select('id');
    if (error || !data.length) {
      setSaveStatus('Could not save your feedback.');
      return;
    }
    group.remove();
    renderFeedback(node, id, value, category);
    setSaveStatus('Feedback updated.');
  }
  const helpful = document.createElement('button');
  helpful.type = 'button';
  helpful.textContent = 'Helpful';
  helpful.setAttribute('aria-pressed', String(feedback === 1));
  helpful.onclick = () => saveFeedback(feedback === 1 ? null : 1);
  const issue = document.createElement('select');
  issue.setAttribute('aria-label', 'Report an issue');
  for (const [value, text] of [['', 'Report an issue'], ['evidence', 'Missing or wrong source'],
      ['answer', 'Incorrect answer'], ['interface', 'Chat interface problem']]) {
    issue.add(new Option(text, value));
  }
  issue.value = reason || '';
  issue.onchange = () => saveFeedback(issue.value ? -1 : null, issue.value || null);
  group.append(helpful, issue);
  node.querySelector('.markdown-body').after(group);
}

function renderHistorySidebar() {
  historyList.replaceChildren();
  if (!savedConversations.length) {
    const empty = document.createElement('p');
    empty.textContent = 'No saved chats yet.';
    historyList.append(empty);
    return;
  }
  for (const { id, title } of savedConversations) {
    const button = document.createElement('button');
    button.type = 'button';
    button.className = 'history-item';
    button.textContent = title;
    button.setAttribute('aria-current', String(id === activeConversation));
    button.addEventListener('click', () => loadSavedChat(id));
    historyList.append(button);
  }
}

function showWelcome() {
  chatContainer.replaceChildren(document.getElementById('welcome-template').content.cloneNode(true));
}

function autoResizeTextarea() {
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
  activeConversation = null;
  showWelcome();
  renderHistorySidebar();
  userInput.focus();
}

function scrollToBottom() {
  chatContainer.scrollTop = chatContainer.scrollHeight;
}

async function handleSend(e) {
  if (e) e.preventDefault();
  const message = userInput.value.trim();
  if (!message || isGenerating) return;
  if (signInRequired && !session) {
    chatStatus.textContent = 'Sign in to ask a question.';
    if (supabaseClient) document.getElementById('account-dialog').showModal();
    return;
  }

  clearRetry();
  controller = new AbortController();
  stopChat.hidden = false;
  chatStatus.textContent = 'Searching public PU sources…';
  let fullAnswer = '';
  let finished = false;
  let saved = false;
  let followScroll = true;

  // Append User Bubble
  const userTurn = appendUserMessage(message);
  userInput.value = '';
  userInput.style.height = 'auto';
  isGenerating = true;
  sendBtn.disabled = true;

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
    const response = await fetch('/api/chat/stream', {
      method: 'POST',
      signal: controller.signal,
      headers,
      body: JSON.stringify({ message, top_k: 5, conversation_id: activeConversation, save: Boolean(session) })
    });

    if (!response.ok) {
      if ([429, 503].includes(response.status)) {
        const seconds = response.headers.get('Retry-After');
        throw new Error(seconds ? `Please try again in ${seconds} seconds` : 'The assistant is busy');
      }
      const error = await response.json().catch(() => ({}));
      throw new Error(typeof error.detail === 'string' ? error.detail : `HTTP error ${response.status}`);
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
            renderCitations(assistantNode, data.citations);
          } else if (data.type === 'token') {
            chatStatus.textContent = 'Receiving answer…';
            followScroll = chatContainer.scrollHeight - chatContainer.scrollTop - chatContainer.clientHeight < 80;
            fullAnswer += data.token;
            renderMarkdown(assistantNode, fullAnswer, true);
            if (followScroll) scrollToBottom();
          } else if (data.type === 'saved') {
            saved = true;
            renderFeedback(assistantNode, data.turn_id);
            refreshSavedChats();
            setSaveStatus('Conversation saved.');
          } else if (data.type === 'save_error') {
            fullAnswer += '\n\n*This turn could not be saved to your history.*';
            setSaveStatus('This turn could not be saved.');
          } else if (data.type === 'done') {
            finished = true;
            chatStatus.textContent = data.outcome === 'fallback' ? 'Answer service unavailable.' : '';
            if (data.outcome === 'fallback' || data.outcome === 'truncated') {
              retryMessage = message;
              retryTurns = saved ? [] : [userTurn, assistantNode];
              retryChat.hidden = false;
            }
            renderMarkdown(assistantNode, fullAnswer, false);
            if (followScroll) scrollToBottom();
          }
        }
      }
    }
    if (!finished) throw new Error('The connection closed before the answer finished.');
  } catch (err) {
    const status = err.name === 'AbortError' ? 'Response stopped.' : err.message || 'Something went wrong.';
    chatStatus.textContent = status;
    retryMessage = message;
    retryTurns = saved ? [] : [userTurn, assistantNode];
    retryChat.hidden = false;
    if (fullAnswer) renderMarkdown(assistantNode, fullAnswer, false);
    else {
      const body = assistantNode.querySelector('.markdown-body');
      body.textContent = status;
    }
  } finally {
    controller = null;
    stopChat.hidden = true;
    isGenerating = false;
    sendBtn.disabled = false;
    userInput.focus();
  }
}

function appendUserMessage(text) {
  chatContainer.querySelector('.welcome')?.remove();
  const turn = document.createElement('div');
  turn.className = 'turn turn-user';
  const bubble = document.createElement('div');
  bubble.textContent = text;
  turn.append(bubble);
  chatContainer.append(turn);
  scrollToBottom();
  return turn;
}

function appendAssistantMessageSkeleton() {
  const turn = document.createElement('article');
  turn.className = 'turn turn-assistant';
  turn.setAttribute('aria-label', 'Assistant reply');
  turn.innerHTML = `<span class="university-mark" aria-hidden="true">PU</span>
    <div class="answer-card">
      <div class="markdown-body"><span class="thinking">Checking PU sources…</span></div>
      <div class="citation-container" hidden></div>
    </div>`;
  chatContainer.append(turn);
  return turn;
}

function renderCitations(assistantNode, citations) {
  const container = assistantNode.querySelector('.citation-container');
  const sources = document.createElement('details');
  const title = document.createElement('summary');
  const list = document.createElement('div');
  list.className = 'source-list';
  const seen = new Set();
  for (const [index, source] of (citations || []).entries()) {
    let target;
    try { target = new URL(source.source_url); } catch { continue; }
    const host = target.hostname;
    if (!['https:', 'http:'].includes(target.protocol) || target.username || target.password || (
      host !== 'puchd.ac.in' && !host.endsWith('.puchd.ac.in') && host !== 'jacchd.admissions.nic.in'
    ) || seen.has(target.href)) continue;
    seen.add(target.href);
    const link = document.createElement('a');
    link.className = 'source-link';
    link.href = target.href;
    link.target = '_blank';
    link.rel = 'noopener noreferrer';
    const page = source.page ? ` · PDF page ${source.page}` : '';
    link.textContent = `${index + 1}. ${source.title || host}${page}`;
    list.append(link);
  }
  if (!seen.size) return;
  title.textContent = `Sources (${seen.size})`;
  sources.append(title, list);
  container.append(sources);
  container.hidden = false;
}

function renderMarkdown(assistantNode, text, isStreaming) {
  const body = assistantNode.querySelector('.markdown-body');
  if (isStreaming || !window.marked || !window.DOMPurify) {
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
    if (event.source === window.parent && event.origin === parentOrigin &&
        event.data?.type === 'pu-assistant:focus') userInput.focus();
  });
}

document.getElementById('chat-form').addEventListener('submit', handleSend);
document.getElementById('account-form').addEventListener('submit', authenticate);
document.getElementById('account-button').addEventListener('click', accountAction);
document.getElementById('new-chat').addEventListener('click', newConversation);
document.getElementById('history-mobile').addEventListener('click', () => {
  document.getElementById('saved-chats-dialog').showModal();
});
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
