const API_BASE = "/api/trainer";
let trainerToken = localStorage.getItem("trainer_token");
let trainerId = localStorage.getItem("trainer_id");
let conversationHistory = [];
let recognition = null;
let isListening = false;
let speakerEnabled = false;

function getHeaders() {
    return {
        "Content-Type": "application/json",
        "Authorization": "Bearer " + trainerToken
    };
}

async function verifyAuth() {
    if (!trainerToken) {
        window.location = "login.html";
        return;
    }
    try {
        const res = await fetch(API_BASE + "/verify", { headers: getHeaders() });
        const data = await res.json();
        if (!data.valid) {
            localStorage.removeItem("trainer_token");
            localStorage.removeItem("trainer_id");
            localStorage.removeItem("trainer_email");
            window.location = "login.html";
            return;
        }
        document.getElementById("user-email").textContent = data.email;
        document.getElementById("user-avatar").textContent = data.email.charAt(0).toUpperCase();
        loadProfile();
    } catch (err) {
        window.location = "login.html";
    }
}

function switchTab(tab) {
    document.querySelectorAll(".tab-section").forEach(el => el.classList.remove("active"));
    document.querySelectorAll(".sidebar .menu a").forEach(el => el.classList.remove("active"));
    document.getElementById("tab-" + tab).classList.add("active");
    document.getElementById("nav-" + tab).classList.add("active");
    document.getElementById("page-title").textContent =
        tab === "chat" ? "Chat" : tab === "history" ? "Conversation History" : "My Profile";
    if (tab === "history") loadHistory();
}

function addMessage(text, isUser) {
    const container = document.getElementById("chat-messages");
    const welcome = container.querySelector(".welcome-msg");
    if (welcome) welcome.remove();

    const bubble = document.createElement("div");
    bubble.className = "chat-bubble " + (isUser ? "user" : "bot");
    bubble.innerHTML = "<p>" + escapeHtml(text) + "</p>";
    container.appendChild(bubble);
    container.scrollTop = container.scrollHeight;
}

function updateRecognitionLanguage() {
    if (recognition) {
        recognition.lang = document.getElementById("voiceLanguage").value;
    }
}

function toggleVoiceRecording() {
    const button = document.getElementById("recordBtn");
    if (!('SpeechRecognition' in window || 'webkitSpeechRecognition' in window)) {
        alert('Voice input is not supported in your browser. Use Chrome or Edge.');
        return;
    }

    if (isListening) {
        recognition.stop();
        button.innerHTML = '<i class="fas fa-microphone"></i> Record';
        button.classList.remove('active');
        return;
    }

    const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
    recognition = new SpeechRecognition();
    recognition.lang = document.getElementById("voiceLanguage").value;
    recognition.interimResults = false;
    recognition.maxAlternatives = 1;

    recognition.onstart = () => {
        isListening = true;
        button.innerHTML = '<i class="fas fa-stop"></i> Stop';
        button.classList.add('active');
    };

    recognition.onresult = (event) => {
        const transcript = event.results[0][0].transcript;
        document.getElementById("chat-input").value = transcript;
        sendMessage();
    };

    recognition.onerror = () => {
        alert('Voice recognition error. Please try again.');
    };

    recognition.onend = () => {
        isListening = false;
        button.innerHTML = '<i class="fas fa-microphone"></i> Record';
        button.classList.remove('active');
    };

    recognition.start();
}

function toggleTTS() {
    speakerEnabled = !speakerEnabled;
    const button = document.getElementById("ttsBtn");
    button.innerHTML = speakerEnabled ? '<i class="fas fa-volume-high"></i> Speaker On' : '<i class="fas fa-volume-high"></i> Speaker Off';
    button.classList.toggle('active', speakerEnabled);
}

function speakText(text) {
    if (!speakerEnabled || !('speechSynthesis' in window)) return;
    window.speechSynthesis.cancel();
    const utterance = new SpeechSynthesisUtterance(text);
    utterance.lang = document.getElementById("voiceLanguage").value || 'en-US';
    window.speechSynthesis.speak(utterance);
}

function escapeHtml(text) {
    const div = document.createElement("div");
    div.textContent = text;
    return div.innerHTML.replace(/\n/g, "<br>");
}

async function sendMessage() {
    const input = document.getElementById("chat-input");
    const message = input.value.trim();
    if (!message) return;

    addMessage(message, true);
    input.value = "";

    const thinking = document.createElement("div");
    thinking.className = "chat-bubble bot";
    thinking.id = "thinking";
    thinking.innerHTML = '<p class="thinking">Thinking...</p>';
    document.getElementById("chat-messages").appendChild(thinking);
    document.getElementById("chat-messages").scrollTop = document.getElementById("chat-messages").scrollHeight;

    try {
        const res = await fetch("/api/chat", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({ message, trainer_id: parseInt(trainerId) })
        });
        const data = await res.json();

        const el = document.getElementById("thinking");
        if (el) el.remove();

        if (data.answer) {
            addMessage(data.answer, false);
            speakText(data.answer);
            conversationHistory.unshift({
                q: message,
                a: data.answer,
                time: new Date().toLocaleTimeString()
            });
        } else {
            addMessage("Sorry, an error occurred. Please try again.", false);
        }
    } catch (err) {
        const el = document.getElementById("thinking");
        if (el) el.remove();
        addMessage("Sorry, something went wrong. Please try again.", false);
    }
}

function quickReply(text) {
    document.getElementById("chat-input").value = text;
    sendMessage();
}

async function loadHistory() {
    try {
        const res = await fetch(API_BASE + "/history", { headers: getHeaders() });
        const data = await res.json();
        const tbody = document.getElementById("history-tbody");

        if (!data.length) {
            tbody.innerHTML = '<tr><td colspan="5" style="text-align: center; padding: 40px; color: #999;">No conversations yet</td></tr>';
            return;
        }

        tbody.innerHTML = data.map((item, i) => `
            <tr>
                <td>${i + 1}</td>
                <td class="truncate" title="${escapeHtml(item.message)}">${escapeHtml(item.message)}</td>
                <td class="truncate" title="${escapeHtml(item.response)}">${escapeHtml(item.response)}</td>
                <td>${new Date(item.created_at).toLocaleDateString()}</td>
                <td><button class="btn-delete" onclick="deleteConversation(${item.id})"><i class="fas fa-trash"></i></button></td>
            </tr>
        `).join("");
    } catch (err) {
        document.getElementById("history-tbody").innerHTML =
            '<tr><td colspan="5" style="text-align: center; padding: 40px; color: #999;">Failed to load history</td></tr>';
    }
}

async function deleteConversation(id) {
    if (!confirm("Delete this conversation?")) return;
    try {
        await fetch(API_BASE + "/history/" + id, {
            method: "DELETE",
            headers: getHeaders()
        });
        loadHistory();
        showToast("Conversation deleted");
    } catch (err) {
        showToast("Failed to delete", true);
    }
}

async function clearHistory() {
    if (!confirm("Clear all conversation history? This cannot be undone.")) return;
    try {
        await fetch(API_BASE + "/history", {
            method: "DELETE",
            headers: getHeaders()
        });
        loadHistory();
        showToast("History cleared");
    } catch (err) {
        showToast("Failed to clear history", true);
    }
}

async function loadProfile() {
    try {
        const res = await fetch(API_BASE + "/profile", { headers: getHeaders() });
        const data = await res.json();
        document.getElementById("profile-email").textContent = data.email;
        document.getElementById("profile-fullname").value = data.full_name || "";
        document.getElementById("profile-phone").value = data.phone || "";
        document.getElementById("profile-department").value = data.department || "";
        document.getElementById("profile-bio").value = data.bio || "";
        document.getElementById("profile-created").textContent = new Date(data.created_at).toLocaleDateString();
        document.getElementById("profile-id").textContent = data.trainer_id;
        document.getElementById("user-email").textContent = data.full_name || data.email;
        document.getElementById("user-avatar").textContent = (data.full_name || data.email).charAt(0).toUpperCase();
    } catch (err) {
        console.error("Failed to load profile");
    }
}

async function updateProfile() {
    const fullName = document.getElementById("profile-fullname").value;
    const phone = document.getElementById("profile-phone").value;
    const department = document.getElementById("profile-department").value;
    const bio = document.getElementById("profile-bio").value;

    try {
        const res = await fetch(API_BASE + "/profile", {
            method: "PUT",
            headers: getHeaders(),
            body: JSON.stringify({ full_name: fullName, phone, department, bio })
        });
        const data = await res.json();
        if (data.success) {
            showToast("Profile updated successfully");
            document.getElementById("user-email").textContent = fullName || localStorage.getItem("trainer_email");
            document.getElementById("user-avatar").textContent = (fullName || localStorage.getItem("trainer_email") || "T").charAt(0).toUpperCase();
        } else {
            showToast(data.message || "Failed to update profile", true);
        }
    } catch (err) {
        showToast("Failed to update profile", true);
    }
}

async function changePassword() {
    const current = document.getElementById("current-password").value;
    const newPass = document.getElementById("new-password").value;
    const confirmPass = document.getElementById("confirm-new-password").value;

    if (!current || !newPass || !confirmPass) {
        showToast("Please fill in all fields", true);
        return;
    }

    if (newPass !== confirmPass) {
        showToast("New passwords do not match", true);
        return;
    }

    if (newPass.length < 6) {
        showToast("Password must be at least 6 characters", true);
        return;
    }

    try {
        const res = await fetch(API_BASE + "/password", {
            method: "PUT",
            headers: getHeaders(),
            body: JSON.stringify({ current_password: current, new_password: newPass })
        });
        const data = await res.json();

        if (data.success) {
            showToast("Password updated successfully");
            document.getElementById("current-password").value = "";
            document.getElementById("new-password").value = "";
            document.getElementById("confirm-new-password").value = "";
        } else {
            showToast(data.message || "Failed to update password", true);
        }
    } catch (err) {
        showToast("Failed to update password", true);
    }
}

function logout() {
    fetch(API_BASE + "/logout", {
        method: "POST",
        headers: getHeaders()
    }).finally(() => {
        localStorage.removeItem("trainer_token");
        localStorage.removeItem("trainer_id");
        localStorage.removeItem("trainer_email");
        window.location = "login.html";
    });
}

function showToast(message, isError) {
    const toast = document.getElementById("toast");
    toast.textContent = message;
    toast.className = "toast" + (isError ? " error" : "");
    toast.style.display = "block";
    setTimeout(() => { toast.style.display = "none"; }, 3000);
}

verifyAuth();
