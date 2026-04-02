const API_BASE = "http://localhost:8000";

let currentUser = null;
let currentEmailId = null;

// ===== INITIALIZATION =====
document.addEventListener("DOMContentLoaded", async () => {
  const stored = await chrome.storage.local.get(['user', 'loginTime']);
  if (stored.user) {
    currentUser = stored.user;
    showMainSection();
    loadDashboard();
    
    // Check if user just logged in (within last 5 seconds)
    if (stored.loginTime && (Date.now() - parseInt(stored.loginTime)) < 5000) {
      console.log('Recent login detected, showing welcome message');
      showWelcomeMessage();
      // Clear login time after using it
      chrome.storage.local.remove('loginTime');
    }
  }
  setupEventListeners();
  
  // Listen for storage changes (when background script updates user data)
  chrome.storage.onChanged.addListener((changes, namespace) => {
    if (namespace === 'local' && changes.user) {
      if (changes.user.newValue && !changes.user.oldValue) {
        // User just logged in
        console.log('Storage change detected - user logged in');
        currentUser = changes.user.newValue;
        showMainSection();
        loadDashboard();
        // Show welcome message after authentication
        showWelcomeMessage();
      } else if (!changes.user.newValue && changes.user.oldValue) {
        // User logged out
        currentUser = null;
        location.reload(); // Reload to show login screen
      }
    }
  });
  
  // Listen for messages from background script
  chrome.runtime.onMessage.addListener((message, sender, sendResponse) => {
    if (message.type === 'AUTH_SUCCESS' && message.user) {
      console.log('Received auth success message:', message.user);
      currentUser = message.user;
      showMainSection();
      loadDashboard();
      // Show welcome message after authentication
      showWelcomeMessage();
    }
  });
});

function setupEventListeners() {
  document.getElementById("login-btn").addEventListener("click", handleLogin);
  document.querySelectorAll(".tab-btn").forEach((tab) => {
    tab.addEventListener("click", () => switchTab(tab.dataset.tab));
  });
  document.getElementById("send-reply-btn").addEventListener("click", handleSendReply);
  document.getElementById("modify-reply-btn").addEventListener("click", showModifySection);
  document.getElementById("voice-reply-btn").addEventListener("click", () => {
    if (currentEmailId) {
      chrome.tabs.create({
        url: chrome.runtime.getURL(`voice.html?emailId=${currentEmailId}`),
      });
    }
  });
  document.getElementById("close-modal-btn").addEventListener("click", closeModal);
  document.getElementById("regenerate-btn").addEventListener("click", handleRegenerate);
}

// ===== WELCOME MESSAGE =====
function showWelcomeMessage() {
  // Create welcome overlay
  const welcomeOverlay = document.createElement('div');
  welcomeOverlay.id = 'welcome-overlay';
  welcomeOverlay.style.cssText = `
    position: fixed;
    top: 0;
    left: 0;
    width: 100%;
    height: 100%;
    background: rgba(0, 0, 0, 0.8);
    display: flex;
    align-items: center;
    justify-content: center;
    z-index: 1000;
    animation: fadeIn 0.3s ease-in;
  `;
  
  welcomeOverlay.innerHTML = `
    <div style="
      background: white;
      padding: 30px;
      border-radius: 12px;
      text-align: center;
      max-width: 300px;
      animation: slideUp 0.3s ease-out;
    ">
      <div style="font-size: 48px; margin-bottom: 16px;">🎉</div>
      <h2 style="margin: 0 0 8px 0; color: #1f2937;">Welcome Back!</h2>
      <p style="margin: 0 0 20px 0; color: #6b7280;">You're successfully signed in as ${currentUser.email}</p>
      <button id="welcome-continue-btn" style="
        background: #3b82f6;
        color: white;
        border: none;
        padding: 12px 24px;
        border-radius: 6px;
        cursor: pointer;
        font-size: 14px;
        font-weight: 500;
        transition: background 0.2s;
      ">Continue to Dashboard</button>
    </div>
  `;
  
  // Add CSS animations
  const style = document.createElement('style');
  style.textContent = `
    @keyframes fadeIn {
      from { opacity: 0; }
      to { opacity: 1; }
    }
    @keyframes slideUp {
      from { transform: translateY(20px); opacity: 0; }
      to { transform: translateY(0); opacity: 1; }
    }
    #welcome-continue-btn:hover {
      background: #2563eb !important;
    }
  `;
  document.head.appendChild(style);
  
  // Add to page
  document.body.appendChild(welcomeOverlay);
  
  // Handle button click
  document.getElementById('welcome-continue-btn').addEventListener('click', () => {
    welcomeOverlay.style.animation = 'fadeIn 0.3s ease-out reverse';
    setTimeout(() => {
      document.body.removeChild(welcomeOverlay);
      document.head.removeChild(style);
    }, 300);
  });
}

// ===== AUTH =====
async function handleLogin() {
  try {
    const res = await fetch(`${API_BASE}/auth/google/login`);
    const data = await res.json();
    chrome.tabs.create({ url: data.authorization_url });
  } catch (err) {
    console.error("Login failed:", err);
  }
}

// ===== DASHBOARD =====
async function loadDashboard() {
  if (!currentUser) return;
  try {
    const res = await fetch(`${API_BASE}/emails/dashboard/${currentUser.id}`);
    const data = await res.json();

    // Update status
    document.getElementById("status-indicator").className = "status-indicator online";
    document.getElementById("header-subtitle").textContent = `${data.total_emails} emails processed`;

    // Update inbox badge
    const badge = document.getElementById("inbox-badge");
    if (data.pending_count > 0) {
      badge.textContent = data.pending_count;
      badge.classList.remove("hidden");
    } else {
      badge.classList.add("hidden");
    }

    // Update extension icon badge
    chrome.action.setBadgeText({
      text: data.pending_count > 0 ? String(data.pending_count) : "",
    });
    chrome.action.setBadgeBackgroundColor({ color: "#ef4444" });

    renderEmails(data.pending_emails);
    renderLabels(data.labels);
    renderStats(data);
  } catch (err) {
    console.error("Dashboard load failed:", err);
    document.getElementById("status-indicator").className = "status-indicator offline";
    document.getElementById("header-subtitle").textContent = "Server offline";
  }
}

// ===== RENDER EMAILS =====
function renderEmails(emails) {
  const list = document.getElementById("email-list");
  if (!emails || emails.length === 0) {
    list.innerHTML =
      '<div class="empty-state"><div class="empty-icon">✨</div><div>All caught up! No pending emails.</div></div>';
    return;
  }
  list.innerHTML = emails
    .map(
      (email, i) => `
    <div class="email-card priority-${email.priority}" style="animation-delay:${i * 0.08}s">
      <span class="email-label">${escapeHtml(email.ai_label)}</span>
      <div class="email-sender">${escapeHtml(email.sender)}</div>
      <div class="email-subject">${escapeHtml(email.subject)}</div>
      <div class="email-summary">${escapeHtml(email.summary || "")}</div>
      <div class="email-actions">
        <button class="btn-small action-btn" data-action="reply" data-id="${email.id}">🤖 Reply</button>
        <button class="btn-small action-btn" data-action="ignore" data-id="${email.id}">❌ Ignore</button>
      </div>
    </div>
  `
    )
    .join("");

  list.querySelectorAll(".action-btn").forEach((btn) => {
    btn.addEventListener("click", (e) => {
      const id = parseInt(e.target.dataset.id);
      const action = e.target.dataset.action;
      if (action === "reply") handleGenerateReply(id);
      else if (action === "ignore") handleIgnore(id);
    });
  });
}


// ===== RENDER LABELS =====
function renderLabels(labels) {
  const list = document.getElementById("label-list");
  if (!labels || labels.length === 0) {
    list.innerHTML =
      '<div class="empty-state"><div class="empty-icon">🏷️</div><div>No labels yet. Classify emails to create labels.</div></div>';
    return;
  }
  fetch(`${API_BASE}/subscriptions/${currentUser.id}`)
    .then((res) => res.json())
    .then((data) => {
      const sorted = data.labels.sort((a, b) => {
        if (a.subscribed !== b.subscribed) return b.subscribed - a.subscribed;
        return b.email_count - a.email_count;
      });

      list.innerHTML = sorted
        .map(
          (label, i) => `
        <div class="label-item" style="animation-delay:${i * 0.08}s">
          <div>
            <div class="label-name">${label.subscribed ? "⭐ " : ""}${escapeHtml(label.name)}</div>
            <div class="label-count">${label.email_count} emails</div>
          </div>
          <button class="label-toggle ${label.subscribed ? "subscribed" : "unsubscribed"}" data-label-id="${label.id}">
            ${label.subscribed ? "ON" : "OFF"}
          </button>
        </div>
      `
        )
        .join("");

      list.querySelectorAll(".label-toggle").forEach((btn) => {
        btn.addEventListener("click", (e) => {
          const labelId = parseInt(e.target.dataset.labelId);
          toggleSubscription(labelId);
        });
      });
    });
}

// ===== RENDER STATS =====
function renderStats(data) {
  const container = document.getElementById("stats-content");
  const stats = [
    { number: data.total_emails, label: "📧 Processed", delay: 0 },
    { number: data.pending_count, label: "⏳ Pending", delay: 0.1 },
    { number: data.labels ? data.labels.length : 0, label: "🏷️ Labels", delay: 0.2 },
    { number: data.total_emails - data.pending_count, label: "✅ Handled", delay: 0.3 },
  ];

  container.innerHTML = stats
    .map(
      (s) => `
    <div class="stat-card" style="animation-delay:${s.delay}s">
      <div class="stat-number">${s.number}</div>
      <div class="stat-label">${s.label}</div>
    </div>
  `
    )
    .join("");
}

// ===== CLASSIFY =====
async function handleClassify() {
  const btn = document.getElementById("classify-btn");
  const text = document.getElementById("classify-text");
  text.textContent = "Classifying...";
  btn.disabled = true;
  try {
    const res = await fetch(`${API_BASE}/emails/classify/${currentUser.id}?max_results=10`);
    const data = await res.json();
    text.textContent = `✅ ${data.newly_classified} new`;
    setTimeout(() => {
      text.textContent = "Classify New";
      btn.disabled = false;
      loadDashboard();
    }, 2000);
  } catch (err) {
    text.textContent = "❌ Failed";
    setTimeout(() => {
      text.textContent = "Classify New";
      btn.disabled = false;
    }, 2000);
  }
}

// ===== REPLY FLOW =====
async function handleGenerateReply(emailId) {
  currentEmailId = emailId;
  document.getElementById("reply-draft").textContent = "⏳ Generating reply...";
  document.getElementById("reply-modal").classList.remove("hidden");
  document.getElementById("modify-section").classList.add("hidden");
  document.getElementById("send-reply-btn").classList.remove("hidden");
  document.getElementById("modify-reply-btn").classList.remove("hidden");
  document.getElementById("voice-reply-btn").classList.remove("hidden");

  try {
    const res = await fetch(`${API_BASE}/replies/generate/${emailId}`);
    const data = await res.json();
    document.getElementById("reply-subject").textContent = data.subject || "Reply";
    
    // Prevent replying if already replied from another channel
    if (data.already_replied) {
      document.getElementById("reply-draft").innerHTML = `<b>Already Replied</b><br><br>${data.reply}`;
      document.getElementById("send-reply-btn").classList.add("hidden");
      document.getElementById("modify-reply-btn").classList.add("hidden");
      document.getElementById("voice-reply-btn").classList.add("hidden");
      
      // Auto close and refresh after 3 seconds
      setTimeout(() => {
        closeModal();
        loadDashboard();
      }, 3000);
      return;
    }
    
    if (data.reply) {
      document.getElementById("reply-draft").textContent = data.reply;
    } else {
      document.getElementById("reply-draft").textContent =
        data.reason || "This email does not need a reply.";
      document.getElementById("send-reply-btn").classList.add("hidden");
      document.getElementById("modify-reply-btn").classList.add("hidden");
      document.getElementById("voice-reply-btn").classList.add("hidden");
    }
  } catch (err) {
    document.getElementById("reply-draft").textContent = "❌ Failed to generate reply.";
  }
}

async function handleSendReply() {
  if (!currentEmailId) return;
  const replyText = document.getElementById("reply-draft").textContent;
  try {
    const res = await fetch(`${API_BASE}/replies/send/${currentEmailId}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ reply_text: replyText }),
    });
    if (res.ok) {
      document.getElementById("reply-draft").textContent = "✅ Reply sent!";
      setTimeout(() => {
        closeModal();
        loadDashboard();
      }, 1500);
    }
  } catch (err) {
    document.getElementById("reply-draft").textContent = "❌ Send failed.";
  }
}

function showModifySection() {
  document.getElementById("modify-section").classList.remove("hidden");
  document.getElementById("modify-input").focus();
}

async function handleRegenerate() {
  const instruction = document.getElementById("modify-input").value;
  if (!instruction.trim()) return;
  document.getElementById("reply-draft").textContent = "⏳ Regenerating...";
  try {
    const res = await fetch(`${API_BASE}/replies/modify/${currentEmailId}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ instruction }),
    });
    const data = await res.json();
    if (data.reply) {
      document.getElementById("reply-draft").textContent = data.reply;
      document.getElementById("modify-input").value = "";
      document.getElementById("modify-section").classList.add("hidden");
    }
  } catch (err) {
    document.getElementById("reply-draft").textContent = "❌ Regeneration failed.";
  }
}

function closeModal() {
  document.getElementById("reply-modal").classList.add("hidden");
  currentEmailId = null;
}

// ===== LABEL SUBSCRIPTION =====
async function toggleSubscription(labelId) {
  try {
    await fetch(`${API_BASE}/subscriptions/toggle/${currentUser.id}/${labelId}`, {
      method: "POST",
    });
    loadDashboard();
  } catch (err) {
    console.error("Toggle failed:", err);
  }
}

// ===== IGNORE EMAIL =====
async function handleIgnore(emailId) {
  try {
    await fetch(`${API_BASE}/emails/ignore/${emailId}`, { method: "POST" });
    loadDashboard();
  } catch (err) {
    console.error("Ignore failed:", err);
  }
}

// ===== UI HELPERS =====
function showMainSection() {
  document.getElementById("login-section").classList.add("hidden");
  document.getElementById("main-section").classList.remove("hidden");
}

function switchTab(tabName) {
  document.querySelectorAll(".tab-btn").forEach((t) => t.classList.remove("active"));
  document.querySelector(`.tab-btn[data-tab="${tabName}"]`).classList.add("active");
  document.querySelectorAll(".tab-panel").forEach((c) => c.classList.remove("active"));
  document.getElementById(`tab-${tabName}`).classList.add("active");
}

function escapeHtml(text) {
  const div = document.createElement("div");
  div.textContent = text || "";
  return div.innerHTML;
}