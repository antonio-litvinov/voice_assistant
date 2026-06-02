const STORAGE_KEY = "home-voice-preferences-v2";
const ASSISTANT_PROMPT = "Ты домашний голосовой помощник.";

const defaultPreferences = {
  sttProvider: "local",
  ttsProvider: "local",
  llmProvider: "local",
};

const state = {
  preferences: loadPreferences(),
  devices: [],
  capabilities: {
    ready: false,
    stt: "off",
    tts: "off",
    sttProvider: "off",
    ttsProvider: "off",
    model: "",
    homeAssistant: false,
  },
  phase: "idle",
  holdActive: false,
  stopAfterStart: false,
  mediaRecorder: null,
  mediaStream: null,
  audioChunks: [],
  audioPlayer: null,
  audioUnlocked: false,
  suppressAudioStatus: false,
  speechUtterance: null,
  startAttemptId: 0,
};

const elements = {
  statusText: document.querySelector("#statusText"),
  transcriptText: document.querySelector("#transcriptText"),
  replyText: document.querySelector("#replyText"),
  connectionBadge: document.querySelector("#connectionBadge"),
  micButton: document.querySelector("#micButton"),
  micLabel: document.querySelector("#micLabel"),
  refreshDevicesButton: document.querySelector("#refreshDevicesButton"),
  devicesList: document.querySelector("#devicesList"),
  deviceTemplate: document.querySelector("#deviceTemplate"),
  replyAudio: document.querySelector("#replyAudio"),
  haDot: document.querySelector("#haDot"),
  sttDot: document.querySelector("#sttDot"),
  ttsDot: document.querySelector("#ttsDot"),
  llmDot: document.querySelector("#llmDot"),
  settingsForm: document.querySelector("#settingsForm"),
  resetButton: document.querySelector("#resetButton"),
};

hydrateSettingsForm();
bindEvents();
renderDevices([]);
registerServiceWorker();
bootstrap().catch((error) => updateStatus(getErrorMessage(error), "error"));

async function bootstrap() {
  updateStatus("Проверяю локальный сервер...", "busy");
  await loadCapabilities();

  if (elements.devicesList) {
    await refreshDevices({ silent: true });
  }

  updateStatus("Готово к работе.", "live");
  syncMicUi();
}

function bindEvents() {
  if (elements.refreshDevicesButton) {
    elements.refreshDevicesButton.addEventListener("click", async () => {
      try {
        await refreshDevices();
      } catch (error) {
        updateStatus(getErrorMessage(error), "error");
      }
    });
  }

  if (elements.settingsForm) {
    elements.settingsForm.addEventListener("submit", async (event) => {
      event.preventDefault();

      try {
        savePreferencesFromForm();
        await refreshCapabilitiesStatus("Предпочтения сохранены.");
      } catch (error) {
        updateStatus(getErrorMessage(error), "error");
      }
    });
  }

  if (elements.resetButton) {
    elements.resetButton.addEventListener("click", async () => {
      state.preferences = { ...defaultPreferences };
      persistPreferences();
      hydrateSettingsForm();
      await refreshCapabilitiesStatus("Предпочтения сброшены.");
    });
  }

  if (elements.micButton) {
    bindMicButton();
  }
}

function bindMicButton() {
  const startPress = async (event) => {
    if (event.cancelable) {
      event.preventDefault();
    }

    if (state.phase !== "idle") {
      return;
    }

    state.holdActive = true;
    state.stopAfterStart = false;
    state.phase = "arming";
    state.startAttemptId += 1;
    const attemptId = state.startAttemptId;
    document.body.classList.add("mic-pressing");
    updateStatus("Готовлю запись...", "busy");
    syncMicUi();
    stopReplyPlayback();

    try {
      void unlockAudioPlayback()
        .catch(() => {});
      await startRecordingSession(attemptId);
    } catch (error) {
      cleanupRecordingState();
      updateStatus(getErrorMessage(error), "error");
    }
  };

  const releasePress = () => {
    state.holdActive = false;
    document.body.classList.remove("mic-pressing");

    if (state.phase === "recording" && state.mediaRecorder?.state === "recording") {
      stopRecordingSession();
      return;
    }

    if (state.phase === "arming") {
      state.stopAfterStart = true;
      state.phase = "idle";
      updateStatus("Нажмите и удерживайте кнопку, затем скажите команду.", "live");
      syncMicUi();
    }
  };

  const endPress = (event) => {
    if (event?.cancelable) {
      event.preventDefault();
    }

    releasePress();
  };

  if (window.PointerEvent) {
    elements.micButton.addEventListener(
      "pointerdown",
      (event) => {
        if (event.pointerType === "mouse" && event.button !== 0) {
          return;
        }

        try {
          elements.micButton.setPointerCapture(event.pointerId);
        } catch (error) {
          // Ignore pointer capture failures.
        }

        startPress(event);
      },
      { passive: false },
    );
    elements.micButton.addEventListener("pointerup", endPress, { passive: false });
    elements.micButton.addEventListener("pointercancel", endPress, { passive: false });
  } else {
    const isTouchDevice =
      "ontouchstart" in window || navigator.maxTouchPoints > 0 || navigator.msMaxTouchPoints > 0;

    if (isTouchDevice) {
      elements.micButton.addEventListener("touchstart", startPress, { passive: false });
      elements.micButton.addEventListener("touchend", endPress, { passive: false });
      elements.micButton.addEventListener("touchcancel", endPress, { passive: false });
    } else {
      elements.micButton.addEventListener("mousedown", startPress);
      elements.micButton.addEventListener("mouseup", endPress);
      elements.micButton.addEventListener("mouseleave", () => {
        if (state.holdActive) {
          releasePress();
        }
      });
    }
  }

  elements.micButton.addEventListener("contextmenu", (event) => {
    if (event.cancelable) {
      event.preventDefault();
    }
  });

}

async function startRecordingSession(attemptId) {
  if (!navigator.mediaDevices?.getUserMedia) {
    throw new Error("В этом браузере недоступна запись аудио.");
  }

  const stream = await navigator.mediaDevices.getUserMedia({ audio: true });

  if (attemptId !== state.startAttemptId || !state.holdActive) {
    stream.getTracks().forEach((track) => track.stop());
    cleanupRecordingState();
    return;
  }

  const mimeType = getSupportedMimeType();
  const recorder = new MediaRecorder(stream, mimeType ? { mimeType } : undefined);

  state.mediaStream = stream;
  state.mediaRecorder = recorder;
  state.audioChunks = [];

  recorder.ondataavailable = (event) => {
    if (event.data.size > 0) {
      state.audioChunks.push(event.data);
    }
  };

  recorder.onstop = async () => {
    const audioBlob = new Blob(state.audioChunks, {
      type: recorder.mimeType || "audio/webm",
    });

    cleanupRecorderOnly();
    state.phase = "processing";
    syncMicUi();

    try {
      updateStatus("Отправляю аудио на распознавание...", "busy");
      const transcript = await transcribeAudio(audioBlob);
      await handleTranscript(transcript);
    } catch (error) {
      updateStatus(getErrorMessage(error), "error");
      state.phase = "idle";
      syncMicUi();
    }
  };

  recorder.start();

  if (attemptId !== state.startAttemptId || !state.holdActive) {
    recorder.stop();
    return;
  }

  state.phase = "recording";
  updateStatus("Слушаю вас...", "live");
  syncMicUi();

  if (!state.holdActive || state.stopAfterStart) {
    stopRecordingSession();
  }
}

function stopRecordingSession() {
  if (state.mediaRecorder?.state === "recording") {
    state.mediaRecorder.stop();
  }
}

function cleanupRecorderOnly() {
  if (state.mediaStream) {
    state.mediaStream.getTracks().forEach((track) => track.stop());
  }

  state.mediaRecorder = null;
  state.mediaStream = null;
  state.audioChunks = [];
  state.holdActive = false;
  state.stopAfterStart = false;
  state.startAttemptId += 1;
  document.body.classList.remove("mic-pressing");
}

function cleanupRecordingState() {
  cleanupRecorderOnly();
  state.phase = "idle";
  syncMicUi();
}

async function handleTranscript(transcript) {
  if (!transcript) {
    updateStatus("Не удалось распознать речь.", "error");
    state.phase = "idle";
    syncMicUi();
    return;
  }

  if (elements.transcriptText) {
    elements.transcriptText.textContent = transcript;
  }

  updateStatus("Думаю над ответом...", "busy");

  try {
    const response = await postJson("/api/chat", {
      transcript,
      assistantPrompt: ASSISTANT_PROMPT,
    });

    const reply = response.reply || "Команда принята.";
    if (elements.replyText) {
      elements.replyText.textContent = reply;
    }

    if (Array.isArray(response.actions) && response.actions.length > 0) {
      for (const action of response.actions) {
        await postJson("/api/action", {
          domain: action.domain,
          service: action.service,
          payload: {
            ...(action.data || {}),
            entity_id: action.entity_id,
          },
        });
      }

      if (elements.devicesList) {
        await refreshDevices({ silent: true }).catch(() => {});
      }
    }

    await speakReply(reply);
    updateStatus("Готово.", "live");
  } finally {
    state.phase = "idle";
    syncMicUi();
  }
}

async function transcribeAudio(audioBlob) {
  const formData = new FormData();
  formData.append("file", audioBlob, `voice-message.${getFileExtension(audioBlob.type)}`);

  const response = await fetch("/api/stt", {
    method: "POST",
    headers: buildProviderHeaders(),
    body: formData,
  });

  if (!response.ok) {
    const message = await response.text();
    throw new Error(message || "Сервер не смог распознать аудио.");
  }

  const data = await response.json();
  return (data.text || "").trim();
}

async function speakReply(text) {
  if (!text) {
    return;
  }

  state.phase = "speaking";
  syncMicUi();

  if (state.capabilities.tts === "server") {
    try {
      await playServerReply(text);
      return;
    } catch (error) {
      updateStatus(`TTS сервера недоступен, перехожу на браузер: ${error.message}`);
    }
  }

  if (!window.speechSynthesis) {
    return;
  }

  await playBrowserReply(text);
}

async function playServerReply(text) {
  const player = getAudioPlayer();
  const url = new URL("/api/tts", window.location.origin);
  url.searchParams.set("text", text);
  url.searchParams.set("_ts", `${Date.now()}`);
  url.searchParams.set("sttProvider", state.preferences.sttProvider);
  url.searchParams.set("ttsProvider", state.preferences.ttsProvider);
  url.searchParams.set("llmProvider", state.preferences.llmProvider);

  player.pause();
  player.src = url.toString();
  player.currentTime = 0;
  player.load();

  await player.play();

  await new Promise((resolve, reject) => {
    const onEnded = () => {
      cleanup();
      resolve();
    };
    const onError = () => {
      cleanup();
      reject(new Error("Safari не смог воспроизвести аудио."));
    };
    const cleanup = () => {
      player.removeEventListener("ended", onEnded);
      player.removeEventListener("error", onError);
    };

    player.addEventListener("ended", onEnded);
    player.addEventListener("error", onError);
  });
}

async function playBrowserReply(text) {
  window.speechSynthesis.cancel();

  await new Promise((resolve) => {
    const utterance = new SpeechSynthesisUtterance(text);
    utterance.lang = "ru-RU";
    utterance.rate = 1;
    utterance.onend = () => resolve();
    utterance.onerror = () => resolve();
    state.speechUtterance = utterance;
    window.speechSynthesis.speak(utterance);
  });
}

function stopReplyPlayback() {
  if (state.audioPlayer) {
    state.audioPlayer.pause();
    state.audioPlayer.currentTime = 0;
    state.audioPlayer.removeAttribute("src");
    state.audioPlayer.load();
  }

  if (window.speechSynthesis) {
    window.speechSynthesis.cancel();
  }
}

function getAudioPlayer() {
  if (!state.audioPlayer) {
    const audio = elements.replyAudio;
    audio.volume = 1;
    audio.preload = "auto";
    audio.addEventListener("play", () => {
      if (!state.suppressAudioStatus) {
        updateStatus("Озвучиваю ответ...", "live");
      }
    });
    state.audioPlayer = audio;
  }

  return state.audioPlayer;
}

async function unlockAudioPlayback() {
  if (state.audioUnlocked || !elements.replyAudio) {
    return;
  }

  const player = getAudioPlayer();
  state.suppressAudioStatus = true;
  player.muted = true;
  player.src =
    "data:audio/mp3;base64,SUQzBAAAAAAAI1RTU0UAAAAPAAADTGF2ZjU4LjMyLjEwMAAAAAAAAAAAAAAA//uQxAADBzQAUQAAANIAAAAAExBTUUzLjk4LjIAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA";

  try {
    await player.play();
    player.pause();
    player.currentTime = 0;
    player.removeAttribute("src");
    player.load();
    player.muted = false;
    state.audioUnlocked = true;
  } catch (error) {
    player.muted = false;
  } finally {
    state.suppressAudioStatus = false;
  }
}

async function loadCapabilities() {
  const capabilities = await getJson("/api/health");
  state.capabilities = capabilities;

  if (elements.connectionBadge) {
    elements.connectionBadge.className = "badge";
    elements.connectionBadge.classList.add(capabilities.ready ? "badge-live" : "badge-error");
    elements.connectionBadge.textContent = capabilities.ready ? "Готово" : "Нужно проверить сервер";
  }

  setServiceDot(elements.haDot, capabilities.homeAssistant);
  setServiceDot(elements.sttDot, capabilities.stt === "server");
  setServiceDot(elements.ttsDot, capabilities.tts === "server");
  setServiceDot(elements.llmDot, Boolean(capabilities.model));
}

async function refreshCapabilitiesStatus(successMessage) {
  try {
    await loadCapabilities();
    updateStatus(successMessage, "live");
  } catch (error) {
    updateStatus(getErrorMessage(error), "error");
  }
}

async function refreshDevices(options = {}) {
  const { silent = false } = options;

  if (!silent) {
    updateStatus("Запрашиваю устройства из локального сервера...", "busy");
  }

  const response = await getJson("/api/devices");
  state.devices = response.devices || [];
  renderDevices(state.devices);

  if (!silent) {
    updateStatus("Устройства обновлены.", "live");
  }
}

function renderDevices(devices) {
  if (!elements.devicesList || !elements.deviceTemplate) {
    return;
  }

  elements.devicesList.innerHTML = "";

  if (!devices.length) {
    elements.devicesList.innerHTML =
      '<p class="empty-state">Устройства появятся здесь после успешного соединения с Home Assistant.</p>';
    return;
  }

  const fragment = document.createDocumentFragment();

  devices.forEach((device) => {
    const node = elements.deviceTemplate.content.firstElementChild.cloneNode(true);
    node.querySelector(".device-name").textContent = device.name;
    node.querySelector(".device-meta").textContent = `${device.entity_id}${device.area ? ` • ${device.area}` : ""}`;
    node.querySelector(".device-state").textContent = device.state;
    fragment.appendChild(node);
  });

  elements.devicesList.appendChild(fragment);
}

function hydrateSettingsForm() {
  if (!elements.settingsForm) {
    return;
  }

  Object.entries(state.preferences).forEach(([key, value]) => {
    if (elements.settingsForm.elements[key]) {
      elements.settingsForm.elements[key].value = value;
    }
  });
}

function savePreferencesFromForm() {
  if (!elements.settingsForm) {
    return;
  }

  const formData = new FormData(elements.settingsForm);
  const nextPreferences = {};

  Object.keys(defaultPreferences).forEach((key) => {
    nextPreferences[key] = `${formData.get(key) || ""}`.trim();
  });

  state.preferences = nextPreferences;
  persistPreferences();
}

function loadPreferences() {
  const raw = localStorage.getItem(STORAGE_KEY);
  if (!raw) {
    return { ...defaultPreferences };
  }

  try {
    return { ...defaultPreferences, ...JSON.parse(raw) };
  } catch (error) {
    return { ...defaultPreferences };
  }
}

function persistPreferences() {
  localStorage.setItem(STORAGE_KEY, JSON.stringify(state.preferences));
}

function syncMicUi() {
  if (!elements.micButton || !elements.micLabel) {
    return;
  }

  const active = state.phase === "arming" || state.phase === "recording";
  elements.micButton.classList.toggle("is-recording", active);
  elements.micLabel.textContent = active
    ? "Отпустите, когда закончите"
    : "Нажмите и удерживайте";
}

function updateStatus(message, tone = "muted") {
  if (elements.statusText) {
    elements.statusText.textContent = message;
  }

  if (!elements.connectionBadge) {
    return;
  }

  if (tone === "live") {
    elements.connectionBadge.className = "badge badge-live";
    elements.connectionBadge.textContent = "Онлайн";
    return;
  }

  if (tone === "busy") {
    elements.connectionBadge.className = "badge badge-busy";
    elements.connectionBadge.textContent = "В работе";
    return;
  }

  if (tone === "error") {
    elements.connectionBadge.className = "badge badge-error";
    elements.connectionBadge.textContent = "Ошибка";
    return;
  }

  elements.connectionBadge.className = "badge badge-muted";
  elements.connectionBadge.textContent = "Ожидание";
}

function setServiceDot(node, isReady) {
  if (!node) {
    return;
  }

  node.classList.remove("service-on", "service-off");
  node.classList.add(isReady ? "service-on" : "service-off");
}

function formatProviderLabel(preferredProvider, effectiveProvider, fallbackMode) {
  const normalized = `${preferredProvider || effectiveProvider || fallbackMode || ""}`.trim().toLowerCase();
  const labels = {
    browser: "browser",
    off: "off",
    elevenlabs: "ElevenLabs",
    openai: "OpenAI",
    local: "Local",
    http: "Local",
    ollama: "Local",
  };

  return labels[normalized] || normalized || "unknown";
}

async function getJson(url) {
  const response = await fetch(url, { headers: buildProviderHeaders() });
  if (!response.ok) {
    const message = await response.text();
    throw new Error(message || `Ошибка ${response.status}`);
  }
  return response.json();
}

async function postJson(url, payload) {
  const response = await fetch(url, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      ...buildProviderHeaders(),
    },
    body: JSON.stringify(payload),
  });

  if (!response.ok) {
    const message = await response.text();
    throw new Error(message || `Ошибка ${response.status}`);
  }

  return response.json();
}

function getSupportedMimeType() {
  const mimeTypes = [
    "audio/webm;codecs=opus",
    "audio/mp4",
    "audio/webm",
    "audio/ogg;codecs=opus",
  ];

  return mimeTypes.find((mimeType) => MediaRecorder.isTypeSupported(mimeType)) || "";
}

function getFileExtension(mimeType) {
  if (mimeType.includes("mp4")) {
    return "m4a";
  }

  if (mimeType.includes("ogg")) {
    return "ogg";
  }

  return "webm";
}

function getErrorMessage(error) {
  return error instanceof Error ? error.message : "Неизвестная ошибка";
}

function buildProviderHeaders() {
  return {
    "X-STT-Provider": state.preferences.sttProvider,
    "X-TTS-Provider": state.preferences.ttsProvider,
    "X-LLM-Provider": state.preferences.llmProvider,
  };
}

function registerServiceWorker() {
  if ("serviceWorker" in navigator) {
    window.addEventListener("load", () => {
      navigator.serviceWorker.register("./sw.js").catch(() => {});
    });
  }
}
