console.log('AI Agent: Content script loaded');

class AIAssistant {
  constructor() {
    this.isProcessing = false;
    this.isListening = false;
    this.mediaRecorder = null;
    this.audioChunks = [];
    this.micStream = null;
    this.init();
  }

  init() {
    setInterval(() => this.scanForReplyBoxes(), 1000);
    setInterval(() => this.scanForSendButtons(), 1000);
  }

  // ─── SCAN & MOUNT ────────────────────────────────────
  scanForReplyBoxes() {
    const boxes = document.querySelectorAll('div[g_editable="true"][role="textbox"], .Am.Al.editable');
    if (boxes.length > 0) this.showFloatingBar(boxes[0]);
    else this.hideFloatingBar();
  }

  hideFloatingBar() {
    const bar = document.getElementById('ai-floating-bar');
    if (bar) bar.remove();
  }

  // ─── INTERCEPT SEND ────────────────────────────────────
  scanForSendButtons() {
    // Look for Gmail's Send button
    const sendBtns = document.querySelectorAll('div[role="button"][data-tooltip*="Send"]:not(.ai-send-intercepted), div[role="button"][aria-label*="Send"]:not(.ai-send-intercepted)');
    sendBtns.forEach(btn => {
      // Ensure it's likely the actual send button (contains "Send" text)
      if (btn.textContent.trim().startsWith('Send')) {
        btn.classList.add('ai-send-intercepted');
        btn.addEventListener('click', () => this.handleGmailSend(btn));
      }
    });
  }

  async handleGmailSend(btn) {
    try {
      // We extract data right before it closes
      const emailData = this.extractData();
      if (!emailData.subject || !emailData.sender || emailData.sender === 'Unknown') return;
      
      const composeBox = btn.closest('table') || document.body;
      const editable = composeBox.querySelector('div[g_editable="true"][role="textbox"], .Am.Al.editable');
      const replyText = editable ? editable.innerText : '';
      
      // Fire and forget to backend to mark as replied
      fetch('http://127.0.0.1:8000/emails/mark-replied', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          sender: emailData.sender,
          subject: emailData.subject,
          reply_text: replyText
        })
      }).catch(e => console.log('AI Agent: Failed to mark replied', e));
    } catch (e) {
      console.log('AI Agent: Error intercepting send', e);
    }
  }

  // ─── FLOATING BAR UI ────────────────────────────────────
  showFloatingBar(replyBox) {
    let bar = document.getElementById('ai-floating-bar');
    if (!bar) {
      bar = document.createElement('div');
      bar.id = 'ai-floating-bar';
      bar.style.cssText = `
        position:fixed; bottom:30px; left:50%; transform:translateX(-50%); z-index:9999999;
        background:rgba(15,23,42,0.96); backdrop-filter:blur(30px); -webkit-backdrop-filter:blur(30px);
        border:1px solid rgba(255,255,255,0.2); padding:10px 24px; border-radius:50px;
        box-shadow:0 15px 45px rgba(0,0,0,0.8);
        display:flex; gap:16px; align-items:center; color:#e2e8f0;
        font-family:"Plus Jakarta Sans","Segoe UI",sans-serif;
        transition: all 0.3s cubic-bezier(0.4,0,0.2,1);
      `;

      this.injectStyles();

      bar.innerHTML = `
        <div style="display:flex;align-items:center;gap:10px">
          <span style="font-size:24px">🤖</span>
          <strong style="background:linear-gradient(135deg,#818cf8,#3b82f6);-webkit-background-clip:text;-webkit-text-fill-color:transparent;font-size:16px;letter-spacing:0.5px">AI Agent</strong>
        </div>
        <button id="ai-gen-btn" class="ai-btn" style="padding:10px 24px;border-radius:24px;font-size:13px;background:linear-gradient(135deg,#6366f1,#3b82f6);color:white;box-shadow:0 4px 15px rgba(99,102,241,0.5)">✨ Generate</button>
        <button id="ai-mod-btn" class="ai-btn" style="padding:10px 24px;border-radius:24px;border:1px solid rgba(255,255,255,0.15);font-size:13px;background:rgba(255,255,255,0.08);color:#e2e8f0">✍️ Modify</button>
        <button id="ai-voice-btn" class="ai-btn" style="width:44px;height:44px;border-radius:50%;border:1px solid rgba(255,255,255,0.15);background:rgba(255,255,255,0.08);font-size:20px">🎙️</button>
        <div id="ai-status-pill" style="display:flex;align-items:center;justify-content:center;min-width:160px;height:36px;background:rgba(255,255,255,0.1);border:1px solid rgba(255,255,255,0.3);border-radius:30px;padding:0 15px;font-size:12px;color:white;font-weight:700;white-space:nowrap;transition:all 0.4s">
          Ready ✨
        </div>
      `;
      document.body.appendChild(bar);

      document.getElementById('ai-gen-btn').onclick = () => this.generateReply();
      document.getElementById('ai-mod-btn').onclick = () => this.modifyReply();
      document.getElementById('ai-voice-btn').onclick = () => this.voiceToggle();
    }
    bar._replyBox = replyBox;
  }

  // ─── PREMIUM CSS ────────────────────────────────────────
  injectStyles() {
    if (document.getElementById('ai-styles')) return;
    const s = document.createElement('style');
    s.id = 'ai-styles';
    s.textContent = `
      .ai-btn {
        transition: all 0.3s cubic-bezier(0.4,0,0.2,1);
        cursor:pointer; border:none; font-weight:700;
        display:flex; align-items:center; justify-content:center; outline:none;
      }
      .ai-btn:hover { transform:translateY(-4px); filter:brightness(1.15); box-shadow:0 8px 25px rgba(0,0,0,0.5); }
      .ai-btn:active { transform:translateY(-1px) scale(0.97); }

      @keyframes micPulse {
        0%   { box-shadow:0 0 0 0 rgba(239,68,68,0.7); transform:scale(1); }
        50%  { box-shadow:0 0 0 14px rgba(239,68,68,0);  transform:scale(1.12); }
        100% { box-shadow:0 0 0 0 rgba(239,68,68,0);    transform:scale(1); }
      }
      .ai-mic-active {
        animation: micPulse 1.2s infinite ease-in-out !important;
        background: rgba(239,68,68,0.25) !important;
        border-color: rgba(239,68,68,0.6) !important;
      }

      @keyframes statusListenGlow {
        0%, 100% { border-color: rgba(239,68,68,0.3); box-shadow: 0 0 8px rgba(239,68,68,0.2); }
        50%      { border-color: rgba(239,68,68,0.7); box-shadow: 0 0 20px rgba(239,68,68,0.4); }
      }
      .ai-pill-listening { animation: statusListenGlow 2s infinite ease-in-out !important; color: #fca5a5 !important; }

      @keyframes statusProcessGlow {
        0%, 100% { border-color: rgba(99,102,241,0.3); box-shadow: 0 0 8px rgba(99,102,241,0.2); }
        50%      { border-color: rgba(99,102,241,0.7); box-shadow: 0 0 20px rgba(99,102,241,0.4); }
      }
      .ai-pill-processing { animation: statusProcessGlow 1.5s infinite ease-in-out !important; color: #a5b4fc !important; }

      .ai-btn-disabled { opacity: 0.4 !important; pointer-events: none !important; filter: grayscale(0.5) !important; }
    `;
    document.head.appendChild(s);
  }

  // ─── STATUS PILL ────────────────────────────────────────
  showStatus(msg, mode = 'default') {
    const pill = document.getElementById('ai-status-pill');
    if (!pill) return;
    pill.textContent = msg;
    pill.classList.remove('ai-pill-listening', 'ai-pill-processing');
    if (mode === 'listening') pill.classList.add('ai-pill-listening');
    else if (mode === 'processing') pill.classList.add('ai-pill-processing');
    if (mode === 'default' && msg !== 'Ready ✨') {
      setTimeout(() => { if (pill.textContent === msg) this.showStatus('Ready ✨'); }, 5000);
    }
  }

  setOtherButtonsDisabled(disabled) {
    const gen = document.getElementById('ai-gen-btn');
    const mod = document.getElementById('ai-mod-btn');
    if (gen) gen.classList.toggle('ai-btn-disabled', disabled);
    if (mod) mod.classList.toggle('ai-btn-disabled', disabled);
  }

  // ─── FETCH HELPER ──────────────────────────────────────
  async fetchAI(url, body) {
    this.isProcessing = true;
    try {
      const res = await fetch(url, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
      return await res.json();
    } finally { this.isProcessing = false; }
  }

  // ─── GENERATE ──────────────────────────────────────────
  async generateReply(voiceInstruction = null) {
    const box = document.getElementById('ai-floating-bar')?._replyBox;
    if (!box || this.isProcessing) return;
    this.showStatus('Generating ✨...', 'processing');
    try {
      const data = this.extractData();
      if (voiceInstruction) data.instruction = voiceInstruction;
      const json = await this.fetchAI('http://127.0.0.1:8000/replies/generate-gmail', data);
      if (json.reply) { this.insertText(box, json.reply); this.showStatus('Done ✨'); }
      else this.showStatus(json.reason ? json.reason.substring(0, 25) : 'No reply');
    } catch (e) { this.showStatus('Connection error'); }
  }

  // ─── MODIFY ────────────────────────────────────────────
  async modifyReply(instruction = null) {
    const box = document.getElementById('ai-floating-bar')?._replyBox;
    if (!box || this.isProcessing) return;
    const currentText = (box.textContent || '').trim();
    if (!currentText && !instruction) { this.showStatus('Write or generate first'); return; }
    if (instruction) {
      this.showStatus('Modifying ✍️...', 'processing');
      try {
        const json = await this.fetchAI('http://127.0.0.1:8000/replies/modify-gmail', { ...this.extractData(), instruction, current_reply: currentText });
        if (json.reply) { this.insertText(box, json.reply); this.showStatus('Done ✨'); }
        else this.showStatus(json.reason ? json.reason.substring(0, 25) : 'No reply');
      } catch (e) { this.showStatus('Connection error'); }
    } else {
      this.openModifyModal((inst) => this.modifyReply(inst));
    }
  }

  // ─── MODIFY MODAL ─────────────────────────────────────
  openModifyModal(onConfirm) {
    const overlay = document.createElement('div');
    overlay.style.cssText = 'position:fixed;top:0;left:0;width:100%;height:100%;background:rgba(0,0,0,0.5);backdrop-filter:blur(10px);z-index:10000000;display:flex;justify-content:center;align-items:center;opacity:0;transition:opacity 0.3s';
    const card = document.createElement('div');
    card.style.cssText = 'background:rgba(15,23,42,0.98);backdrop-filter:blur(40px);border:1px solid rgba(255,255,255,0.2);padding:30px;border-radius:30px;width:480px;box-shadow:0 60px 100px rgba(0,0,0,0.8);font-family:sans-serif;display:flex;flex-direction:column;gap:20px;color:white;transform:scale(0.9);transition:transform 0.4s cubic-bezier(0.175,0.885,0.32,1.275)';
    card.innerHTML = `
      <div style="display:flex;justify-content:space-between;align-items:center;padding:0 5px">
        <h3 style="margin:0;font-size:22px;font-weight:800;background:linear-gradient(135deg,#fff,#94a3b8);-webkit-background-clip:text;-webkit-text-fill-color:transparent">Modify Reply</h3>
        <span style="font-size:24px">🤖</span>
      </div>
      <textarea id="ai-modal-input" placeholder="e.g., Make it shorter..." style="width:100%;height:130px;padding:20px;background:rgba(255,255,255,0.06);border:1px solid rgba(255,255,255,0.1);border-radius:24px;resize:none;font-size:15px;color:white;outline:none;transition:all 0.3s;box-sizing:border-box"></textarea>
      <div style="display:flex;justify-content:space-between;gap:15px;padding:0 5px">
        <button id="ai-modal-cancel" class="ai-btn" style="flex:1;padding:14px;border:1px solid rgba(255,255,255,0.15);background:rgba(255,255,255,0.06);color:white;border-radius:24px;font-size:14px">Cancel</button>
        <button id="ai-modal-confirm" class="ai-btn" style="flex:1;padding:14px;background:linear-gradient(135deg,#6366f1,#3b82f6);color:white;border-radius:24px;font-size:14px;box-shadow:0 10px 20px rgba(99,102,241,0.3)">Update ✨</button>
      </div>
    `;
    overlay.appendChild(card);
    document.body.appendChild(overlay);
    requestAnimationFrame(() => { overlay.style.opacity = '1'; card.style.transform = 'scale(1)'; });
    const input = document.getElementById('ai-modal-input');
    input.focus();
    input.onfocus = () => input.style.borderColor = 'rgba(99,102,241,0.5)';
    input.onblur = () => input.style.borderColor = 'rgba(255,255,255,0.1)';
    const close = () => { overlay.style.opacity = '0'; card.style.transform = 'scale(0.9)'; setTimeout(() => document.body.removeChild(overlay), 300); };
    document.getElementById('ai-modal-cancel').onclick = close;
    document.getElementById('ai-modal-confirm').onclick = () => { if (input.value.trim()) { onConfirm(input.value.trim()); close(); } };
  }

  // ─── VOICE TOGGLE (MediaRecorder + Whisper) ────────────
  async voiceToggle() {
    if (this.isProcessing) return;
    const btn = document.getElementById('ai-voice-btn');

    // ── STOP (2nd Click) ──
    if (this.isListening) {
      this.isListening = false;
      if (btn) { btn.classList.remove('ai-mic-active'); btn.textContent = '🎙️'; }

      // Stop recording — this triggers mediaRecorder.onstop which processes the audio
      if (this.mediaRecorder && this.mediaRecorder.state === 'recording') {
        this.mediaRecorder.stop();
      }
      return;
    }

    // ── START (1st Click) ──
    // Step 1: Get mic access (triggers Chrome permission prompt)
    this.showStatus('Requesting mic...', 'listening');
    try {
      this.micStream = await navigator.mediaDevices.getUserMedia({ audio: true });
    } catch (err) {
      this.showStatus('Mic access denied');
      return;
    }

    // Step 2: Start MediaRecorder
    this.audioChunks = [];
    this.isListening = true;

    this.mediaRecorder = new MediaRecorder(this.micStream, {
      mimeType: 'audio/webm;codecs=opus',
    });

    this.mediaRecorder.ondataavailable = (e) => {
      if (e.data.size > 0) this.audioChunks.push(e.data);
    };

    this.mediaRecorder.onstop = async () => {
      // Clean up mic stream
      if (this.micStream) {
        this.micStream.getTracks().forEach(t => t.stop());
        this.micStream = null;
      }
      this.setOtherButtonsDisabled(false);

      // Build audio blob
      const audioBlob = new Blob(this.audioChunks, { type: 'audio/webm' });

      if (audioBlob.size < 1000) {
        // Too short — probably no real speech
        this.showStatus('Recording too short');
        return;
      }

      // Determine action: Generate or Modify
      const box = document.getElementById('ai-floating-bar')?._replyBox;
      const existingText = (box?.textContent || '').trim();
      const action = existingText.length > 5 ? 'Modifying ✍️' : 'Generating ✨';
      this.showStatus(`${action}...`, 'processing');

      // Send audio + context to backend (Whisper transcription + AI generation)
      try {
        const formData = new FormData();
        formData.append('audio', audioBlob, 'voice.webm');

        const emailData = this.extractData();
        formData.append('sender', emailData.sender);
        formData.append('subject', emailData.subject);
        formData.append('body', emailData.body);
        formData.append('current_reply', existingText);

        this.isProcessing = true;
        const res = await fetch('http://127.0.0.1:8000/voice/gmail-voice', {
          method: 'POST',
          body: formData,
        });
        const json = await res.json();
        this.isProcessing = false;

        if (json.reply) {
          this.insertText(box, json.reply);
          this.showStatus('Done ✨');
        } else {
          this.showStatus(json.reason || 'No reply generated');
        }
      } catch (e) {
        this.isProcessing = false;
        this.showStatus('Connection error');
      }
    };

    // Visual feedback
    if (btn) { btn.classList.add('ai-mic-active'); btn.textContent = '⏹️'; }
    this.setOtherButtonsDisabled(true);
    this.showStatus('🎙️ Listening...', 'listening');

    // Start recording
    this.mediaRecorder.start();
  }

  // ─── EXTRACT EMAIL DATA ────────────────────────────────
  extractData() {
    const subjectEl = document.querySelector('h2.hP');
    const senderEl = document.querySelector('span[email], .gD');
    let body = '';
    document.querySelectorAll('.a3s').forEach(el => {
      if (el.innerText?.trim()) body += el.innerText.trim() + '\n\n';
    });
    if (!body) body = document.querySelector('[role="main"]')?.innerText || '';
    return {
      subject: subjectEl?.textContent || 'No Subject',
      sender: senderEl?.getAttribute('email') || senderEl?.textContent || 'Unknown',
      body: body.substring(0, 3000),
    };
  }

  // ─── INSERT TEXT ───────────────────────────────────────
  insertText(box, text) {
    box.textContent = '';
    text.split('\n').filter(p => p.trim()).forEach(p => {
      const div = document.createElement('div');
      div.style.cssText = 'margin-bottom:12px;font-family:Arial,sans-serif;color:#202124;line-height:1.5';
      div.textContent = p;
      box.appendChild(div);
    });
    box.dispatchEvent(new Event('input', { bubbles: true }));
  }
}

new AIAssistant();
