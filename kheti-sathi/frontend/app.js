if (window.location.protocol === "file:") {
  window.location.replace("http://127.0.0.1:8002/");
} else {
const landingPage = document.querySelector("#landing-page");
const appShell = document.querySelector("#app-shell");
const startChatButton = document.querySelector("#start-chat-button");
const messages = document.querySelector("#messages");
const composer = document.querySelector("#composer");
const input = document.querySelector("#message-input");
const sendButton = document.querySelector("#send-button");
const clearButton = document.querySelector("#clear-chat");
const connectionLabel = document.querySelector("#connection-label");
const statusDot = document.querySelector(".status-dot");
const sidebar = document.querySelector("#sidebar");
const menuButton = document.querySelector("#menu-button");
const menuBackdrop = document.querySelector("#menu-backdrop");
const helpDialog = document.querySelector("#help-dialog");
const helpForm = document.querySelector("#help-form");
const helpTitle = document.querySelector("#help-title");
const helpDescription = document.querySelector("#help-description");
const helpCropGroup = document.querySelector("#help-crop-group");
const helpSymptomsGroup = document.querySelector("#help-symptoms-group");
const helpDistrictGroup = document.querySelector("#help-district-group");
const helpActivityGroup = document.querySelector("#help-activity-group");
const helpMarketNote = document.querySelector("#help-market-note");
const helpCrop = document.querySelector("#help-crop");
const helpSymptoms = document.querySelector("#help-symptoms");
const helpDistrict = document.querySelector("#help-district");
const helpActivity = document.querySelector("#help-activity");
const closeHelpButton = document.querySelector("#close-help-dialog");
const cancelHelpButton = document.querySelector("#cancel-help");
const orderButton = document.querySelector("#order-button");
const orderDialog = document.querySelector("#order-dialog");
const orderForm = document.querySelector("#order-form");
const orderProduct = document.querySelector("#order-product");
const orderQuantity = document.querySelector("#order-quantity");
const orderNotes = document.querySelector("#order-notes");
const closeOrderButton = document.querySelector("#close-order-dialog");
const cancelOrderButton = document.querySelector("#cancel-order");

let sessionId = null;
const API_BASE = window.location.origin;
const ORDER_WHATSAPP_NUMBER = "9779804825410";
const HISTORY_STORAGE_KEY = "kheti-sathi-chat-v1";
const MAX_SAVED_MESSAGES = 100;

startChatButton.addEventListener("click", () => {
  startChatButton.disabled = true;
  landingPage.classList.add("is-leaving");
  window.setTimeout(() => {
    landingPage.hidden = true;
    appShell.hidden = false;
    input.focus();
  }, 360);
});

async function checkHealth() {
  try {
    const response = await fetch(`${API_BASE}/api/health`);
    if (!response.ok) throw new Error("Backend unavailable");
    connectionLabel.textContent = "Assistant online";
    statusDot.className = "status-dot online";
  } catch {
    connectionLabel.textContent = "Assistant offline";
    statusDot.className = "status-dot offline";
  }
}

function escapeText(text) {
  const element = document.createElement("span");
  element.textContent = text;
  return element.innerHTML;
}

function formatReply(text) {
  return escapeText(text).replace(/\n/g, "<br>");
}

function saveChatHistory() {
  const history = Array.from(messages.querySelectorAll(".message-row"))
    .map((row) => {
      const bubble = row.querySelector(".message-bubble");
      if (!bubble) return null;
      return {
        role: row.classList.contains("user") ? "user" : "assistant",
        text: bubble.innerText,
        toolCalls: Array.from(row.querySelectorAll(".tool-chip")).map((chip) =>
          chip.textContent.replace(/^Tool:\s*/, ""),
        ),
      };
    })
    .filter((entry) => entry !== null)
    .slice(-MAX_SAVED_MESSAGES);

  try {
    localStorage.setItem(
      HISTORY_STORAGE_KEY,
      JSON.stringify({ sessionId, messages: history }),
    );
  } catch (error) {
    if (!(error instanceof DOMException)) throw error;
    console.error("Could not save chat history.", error);
  }
}

function restoreChatHistory() {
  let saved;
  try {
    saved = localStorage.getItem(HISTORY_STORAGE_KEY);
  } catch (error) {
    if (!(error instanceof DOMException)) throw error;
    console.error("Could not load chat history.", error);
    return;
  }
  if (!saved) return;

  let state;
  try {
    state = JSON.parse(saved);
  } catch (error) {
    if (!(error instanceof SyntaxError)) throw error;
    console.error("Saved chat history is invalid.", error);
    return;
  }
  if (!state || typeof state !== "object" || !Array.isArray(state.messages)) {
    console.error("Saved chat history has an invalid format.");
    return;
  }

  const history = state.messages.filter(
    (entry) =>
      entry &&
      typeof entry.text === "string" &&
      (entry.role === "user" || entry.role === "assistant"),
  );
  if (!history.length) return;

  sessionId = typeof state.sessionId === "string" ? state.sessionId : null;
  messages.replaceChildren();
  for (const entry of history.slice(-MAX_SAVED_MESSAGES)) {
    const toolCalls = Array.isArray(entry.toolCalls)
      ? entry.toolCalls.filter((tool) => typeof tool === "string")
      : [];
    addMessage(entry.text, entry.role, toolCalls, false);
  }
}

function clearSavedChatHistory() {
  try {
    localStorage.removeItem(HISTORY_STORAGE_KEY);
  } catch (error) {
    if (!(error instanceof DOMException)) throw error;
    console.error("Could not clear saved chat history.", error);
  }
}

function setMobileMenuOpen(open) {
  sidebar.classList.toggle("is-open", open);
  menuBackdrop.hidden = !open;
  menuButton.setAttribute("aria-expanded", String(open));
  menuButton.setAttribute("aria-label", open ? "Close menu" : "Open menu");
  if (open) {
    sidebar.querySelector("[data-help-mode]")?.focus();
  } else if (sidebar.contains(document.activeElement)) {
    menuButton.focus();
  }
}

function openHelpDialog(mode) {
  const modes = {
    diagnosis: {
      title: "Crop diagnosis",
      description: "Tell us which crop and describe the problem you see.",
      fields: ["crop", "symptoms"],
      focus: helpCrop,
    },
    market: {
      title: "Market price",
      description: "Enter any crop. Local price records are from Kalimati.",
      fields: ["crop"],
      focus: helpCrop,
    },
    weather: {
      title: "Weather",
      description: "Choose your district. Add an activity for more useful advice.",
      fields: ["district", "activity"],
      focus: helpDistrict,
    },
  };
  const selectedMode = modes[mode];
  if (!selectedMode) throw new Error(`Unknown quick-help mode: ${mode}`);

  helpForm.reset();
  helpForm.dataset.mode = mode;
  helpTitle.textContent = selectedMode.title;
  helpDescription.textContent = selectedMode.description;

  const groups = {
    crop: [helpCropGroup, helpCrop],
    symptoms: [helpSymptomsGroup, helpSymptoms],
    district: [helpDistrictGroup, helpDistrict],
    activity: [helpActivityGroup, helpActivity],
  };
  for (const [name, [group, field]] of Object.entries(groups)) {
    const visible = selectedMode.fields.includes(name);
    group.hidden = !visible;
    field.required = visible && name !== "activity";
    if ("setCustomValidity" in field) field.setCustomValidity("");
  }
  helpMarketNote.hidden = mode !== "market";
  helpDialog.showModal();
  selectedMode.focus.focus();
}

function addMessage(text, role, toolCalls = [], persist = true) {
  const row = document.createElement("article");
  row.className = `message-row ${role}`;

  const avatar = document.createElement("div");
  avatar.className = "avatar";
  avatar.textContent = role === "user" ? "YOU" : "FF";

  const content = document.createElement("div");
  content.className = "message-content";

  const bubble = document.createElement("div");
  bubble.className = "message-bubble";
  bubble.innerHTML = role === "user" ? escapeText(text) : formatReply(text);

  const time = document.createElement("time");
  time.textContent = "Just now";

  content.appendChild(bubble);
  if (toolCalls.length) {
    const chips = document.createElement("div");
    chips.className = "tool-chips";
    for (const tool of toolCalls) {
      const chip = document.createElement("span");
      chip.className = "tool-chip";
      chip.textContent = `Tool: ${tool}`;
      chips.appendChild(chip);
    }
    content.appendChild(chips);
  }
  content.appendChild(time);

  row.appendChild(avatar);
  row.appendChild(content);
  messages.appendChild(row);
  if (persist) saveChatHistory();
  messages.scrollTop = messages.scrollHeight;
}

function addTyping() {
  const row = document.createElement("article");
  row.className = "message-row assistant";
  row.id = "typing-message";
  row.innerHTML = `
    <div class="avatar">FF</div>
    <div class="message-content">
      <div class="message-bubble typing"><i></i><i></i><i></i></div>
    </div>`;
  messages.appendChild(row);
  messages.scrollTop = messages.scrollHeight;
}

function removeTyping() {
  document.querySelector("#typing-message")?.remove();
}

async function sendMessage(text) {
  if (sendButton.disabled) return;
  addMessage(text, "user");
  addTyping();
  sendButton.disabled = true;

  try {
    const response = await fetch(`${API_BASE}/api/chat`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text, session_id: sessionId }),
    });
    const rawBody = await response.text();
    let data;
    try {
      data = JSON.parse(rawBody);
    } catch {
      if (!response.ok) throw new Error(rawBody || "Request failed");
      throw new Error("The server returned an invalid response.");
    }
    if (!response.ok) throw new Error(data.detail || "Request failed");

    sessionId = data.session_id;
    removeTyping();
    addMessage(data.reply, "assistant", data.tool_calls || []);
  } catch (error) {
    removeTyping();
    addMessage(
      `The assistant is unavailable. ${error.message || "Please try again."}`,
      "assistant",
    );
  } finally {
    sendButton.disabled = false;
  }
}

composer.addEventListener("submit", (event) => {
  event.preventDefault();
  if (sendButton.disabled) return;
  const text = input.value.trim();
  if (!text) return;
  input.value = "";
  input.style.height = "auto";
  sendMessage(text);
});

input.addEventListener("input", () => {
  input.style.height = "auto";
  input.style.height = `${Math.min(input.scrollHeight, 120)}px`;
});

input.addEventListener("keydown", (event) => {
  if (event.key === "Enter" && !event.shiftKey) {
    event.preventDefault();
    composer.requestSubmit();
  }
});

document.querySelectorAll("[data-help-mode]").forEach((button) => {
  button.addEventListener("click", () => {
    setMobileMenuOpen(false);
    openHelpDialog(button.dataset.helpMode);
  });
});

helpForm.addEventListener("submit", (event) => {
  event.preventDefault();
  if (sendButton.disabled) return;

  const mode = helpForm.dataset.mode;
  const crop = helpCrop.value.trim();
  const symptoms = helpSymptoms.value.trim();
  const district = helpDistrict.value.trim();
  helpCrop.setCustomValidity(
    helpCrop.required && !crop ? "Enter the crop name." : "",
  );
  helpSymptoms.setCustomValidity(
    helpSymptoms.required && !symptoms ? "Describe the symptoms." : "",
  );
  helpDistrict.setCustomValidity(
    helpDistrict.required && !district ? "Enter your district." : "",
  );
  if (!helpForm.reportValidity()) return;

  let question;
  if (mode === "diagnosis") {
    question = `Please help diagnose ${crop}. Symptoms: ${symptoms}.`;
  } else if (mode === "market") {
    question = `What is the latest available Kalimati market price for ${crop}?`;
  } else if (mode === "weather") {
    const activity = helpActivity.value;
    question = `Weather in ${district}${activity ? ` for ${activity}` : ""}.`;
  } else {
    throw new Error(`Unknown quick-help mode: ${mode}`);
  }

  helpDialog.close();
  sendMessage(question);
});

for (const field of [helpCrop, helpSymptoms, helpDistrict]) {
  field.addEventListener("input", () => field.setCustomValidity(""));
}
closeHelpButton.addEventListener("click", () => helpDialog.close());
cancelHelpButton.addEventListener("click", () => helpDialog.close());
helpDialog.addEventListener("close", () => {
  helpForm.reset();
  helpForm.dataset.mode = "";
  helpCrop.setCustomValidity("");
  helpSymptoms.setCustomValidity("");
  helpDistrict.setCustomValidity("");
});
helpDialog.addEventListener("click", (event) => {
  if (event.target === helpDialog) helpDialog.close();
});

menuButton.addEventListener("click", () => {
  setMobileMenuOpen(menuButton.getAttribute("aria-expanded") !== "true");
});

menuBackdrop.addEventListener("click", () => setMobileMenuOpen(false));

orderButton.addEventListener("click", () => {
  setMobileMenuOpen(false);
  orderDialog.showModal();
  orderProduct.focus();
});

orderForm.addEventListener("submit", (event) => {
  event.preventDefault();
  const product = orderProduct.value.trim();
  const quantity = orderQuantity.value.trim();
  if (!product || !quantity) {
    if (!product) orderProduct.setCustomValidity("Enter a product.");
    if (!quantity) orderQuantity.setCustomValidity("Enter a quantity.");
    orderForm.reportValidity();
    return;
  }

  const notes = orderNotes.value.trim();
  const message = [
    "Namaste, I would like to request an order:",
    `Product: ${product}`,
    `Quantity: ${quantity}`,
    notes ? `Delivery area or notes: ${notes}` : "",
  ]
    .filter(Boolean)
    .join("\n");
  const whatsappUrl =
    `https://wa.me/${ORDER_WHATSAPP_NUMBER}?text=${encodeURIComponent(message)}`;
  window.open(whatsappUrl, "_blank", "noopener,noreferrer");
  orderDialog.close();
});

orderProduct.addEventListener("input", () => orderProduct.setCustomValidity(""));
orderQuantity.addEventListener("input", () => orderQuantity.setCustomValidity(""));
closeOrderButton.addEventListener("click", () => orderDialog.close());
cancelOrderButton.addEventListener("click", () => orderDialog.close());
orderDialog.addEventListener("close", () => {
  orderForm.reset();
  orderProduct.setCustomValidity("");
  orderQuantity.setCustomValidity("");
});
orderDialog.addEventListener("click", (event) => {
  if (event.target === orderDialog) orderDialog.close();
});

document.addEventListener("keydown", (event) => {
  if (event.key === "Escape" && menuButton.getAttribute("aria-expanded") === "true") {
    setMobileMenuOpen(false);
  }
});

clearButton.addEventListener("click", () => {
  setMobileMenuOpen(false);
  sessionId = null;
  messages.innerHTML = "";
  clearSavedChatHistory();
  addMessage(
    "Namaste! नमस्कार! Ask me about a crop problem, weather, or market price.",
    "assistant",
  );
  input.focus();
});

restoreChatHistory();
checkHealth();
}
