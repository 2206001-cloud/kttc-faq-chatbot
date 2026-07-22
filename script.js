let sessionHistory = [];

function addMessage(text, type) {
  const chat = document.getElementById('chat-window');
  const msg = document.createElement('div');
  msg.className = `message ${type}`;
  msg.innerHTML = text;
  chat.appendChild(msg);
  chat.scrollTop = chat.scrollHeight;
}

async function sendMessage() {
  const input = document.getElementById('user-input');
  const question = input.value.trim();
  if (!question) return;

  addMessage(question, 'user');
  input.value = '';

  try {
    const res = await fetch('/api/chat', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ question })
    });
    const data = await res.json();
    addMessage(data.answer, 'bot');
  } catch (err) {
    addMessage("Sorry, something went wrong.", 'bot');
  }
}

async function showHistory() {
  try {
    const res = await fetch('/api/history');
    const history = await res.json();
    const chat = document.getElementById('chat-window');
    chat.innerHTML = '<h3 style="color:#94a3b8;">Conversation History</h3>';
    history.forEach(h => {
      addMessage(h[0], 'user');
      addMessage(h[1], 'bot');
    });
  } catch(e) {}
}

document.getElementById('user-input').addEventListener('keypress', e => {
  if (e.key === 'Enter') sendMessage();
});

window.onload = () => {
  addMessage("Hello! 👋 I'm the improved KTTC Assistant.<br>How can I help you today?", 'bot');
};
