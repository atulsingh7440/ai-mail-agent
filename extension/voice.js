const API_BASE = "http://localhost:8000";

const params = new URLSearchParams(window.location.search);
const emailId = params.get("emailId");

let mediaRecorder = null;
let audioChunks = [];
let timerInterval = null;
let seconds = 0;

// Elements
const idleSection = document.getElementById("idle-section");
const recordingSection = document.getElementById("recording-section");
const processingSection = document.getElementById("processing-section");
const resultSection = document.getElementById("result-section");

document.getElementById("mic-btn").addEventListener("click", startRecording);
document.getElementById("stop-btn").addEventListener("click", stopRecording);
document.getElementById("send-btn").addEventListener("click", sendReply);
document.getElementById("retry-btn").addEventListener("click", retry);
document.getElementById("close-btn").addEventListener("click", () => window.close());

async function startRecording() {
  try {
    const stream = await navigator.mediaDevices.getUserMedia({ audio: true });

    audioChunks = [];
    seconds = 0;

    mediaRecorder = new MediaRecorder(stream, {
      mimeType: "audio/webm;codecs=opus",
    });

    mediaRecorder.ondataavailable = (e) => audioChunks.push(e.data);
    mediaRecorder.onstop = () => {
      stream.getTracks().forEach((t) => t.stop());
      clearInterval(timerInterval);
      processAudio();
    };

    mediaRecorder.start();
    showSection("recording");

    // Start timer
    updateTimer();
    timerInterval = setInterval(() => {
      seconds++;
      updateTimer();
    }, 1000);
  } catch (err) {
    alert("Microphone access denied. Go to Chrome Settings → Privacy → Site Settings → Microphone → Allow.");
  }
}

function stopRecording() {
  if (mediaRecorder && mediaRecorder.state === "recording") {
    mediaRecorder.stop();
  }
}

function updateTimer() {
  const min = String(Math.floor(seconds / 60)).padStart(2, "0");
  const sec = String(seconds % 60).padStart(2, "0");
  document.getElementById("timer").textContent = `${min}:${sec}`;
}

async function processAudio() {
  showSection("processing");

  const audioBlob = new Blob(audioChunks, { type: "audio/webm" });
  const formData = new FormData();
  formData.append("audio", audioBlob, "voice.webm");

  try {
    const res = await fetch(`${API_BASE}/voice/reply/${emailId}`, {
      method: "POST",
      body: formData,
    });
    const data = await res.json();

    if (data.reply) {
      // WHY not show transcript?
      // User doesn't need to see "Heard: एक ऐसा रिप्लाई..."
      // They know what they said. Just show the result.
      document.getElementById("reply-text").textContent = data.reply;
      showSection("result");
    } else {
      alert("Could not generate reply. Try again.");
      showSection("idle");
    }
  } catch (err) {
    alert("Voice processing failed. Is the server running?");
    showSection("idle");
  }
}

async function sendReply() {
  const replyText = document.getElementById("reply-text").textContent;
  const sendBtn = document.getElementById("send-btn");
  sendBtn.textContent = "⏳ Sending...";
  sendBtn.disabled = true;

  try {
    const res = await fetch(`${API_BASE}/replies/send/${emailId}`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ reply_text: replyText }),
    });
    if (res.ok) {
      document.getElementById("reply-text").textContent = "✅ Reply sent successfully!";
      sendBtn.classList.add("hidden");
      document.getElementById("retry-btn").classList.add("hidden");
      // Auto-close after 2 seconds
      setTimeout(() => window.close(), 2000);
    }
  } catch (err) {
    sendBtn.textContent = "✅ Send";
    sendBtn.disabled = false;
    alert("Send failed. Try again.");
  }
}

function retry() {
  seconds = 0;
  showSection("idle");
}

function showSection(name) {
  idleSection.classList.add("hidden");
  recordingSection.classList.add("hidden");
  processingSection.classList.add("hidden");
  resultSection.classList.add("hidden");

  if (name === "idle") idleSection.classList.remove("hidden");
  if (name === "recording") recordingSection.classList.remove("hidden");
  if (name === "processing") processingSection.classList.remove("hidden");
  if (name === "result") resultSection.classList.remove("hidden");
}