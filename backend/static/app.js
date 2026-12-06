const $ = (selector) => document.querySelector(selector);
const form = $("#search-form");
const results = $("#results");
const status = $("#status");
const template = $("#result-template");
const emptyState = $("#empty-state");
const topicList = $("#topic-list");
let activeTopic = "";

const tabList = $(".search-tabs");
const tabs = Array.from(tabList.querySelectorAll('[role="tab"]'));

function selectTab(selected) {
  for (const tab of tabs) {
    const panel = document.getElementById(tab.getAttribute("aria-controls"));
    const active = tab === selected;
    tab.setAttribute("aria-selected", active);
    tab.tabIndex = active ? 0 : -1;
    if (!active && !panel.hidden) {
      panel.querySelectorAll("audio").forEach((audio) => audio.pause());
    }
    panel.hidden = !active;
  }
}

tabs.forEach((tab) => tab.addEventListener("click", () => selectTab(tab)));

tabList.addEventListener("keydown", (event) => {
  const index = tabs.indexOf(event.target);
  if (index < 0) return;

  let next;
  switch (event.key) {
    case "ArrowRight":
      next = (index + 1) % tabs.length;
      break;
    case "ArrowLeft":
      next = (index - 1 + tabs.length) % tabs.length;
      break;
    case "Home":
      next = 0;
      break;
    case "End":
      next = tabs.length - 1;
      break;
    default:
      return;
  }
  event.preventDefault();
  selectTab(tabs[next]);
  tabs[next].focus();
});

const formatTime = (value) => {
  const seconds = Math.floor(Number(value));
  return `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, "0")}`;
};

async function init() {
  const [statsResponse, topicsResponse] = await Promise.all([
    fetch("/api/stats"),
    fetch("/api/topics"),
  ]);
  if (!statsResponse.ok || !topicsResponse.ok) throw new Error("Không thể tải dữ liệu");

  const stats = await statsResponse.json();
  const topics = await topicsResponse.json();
  $("#stats").textContent = `${stats.files} tệp | ${stats.speakers} người nói | ${(stats.seconds / 3600).toFixed(1)} giờ | ${stats.segments} đoạn`;

  const allButton = document.createElement("button");
  allButton.type = "button";
  allButton.className = "topic-button active";
  allButton.dataset.topic = "";
  allButton.innerHTML = `<span>Tất cả chủ đề</span><span class="topic-count">${stats.files}</span>`;
  topicList.append(allButton);

  topics.forEach((topic) => {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "topic-button";
    button.dataset.topic = topic.id;
    button.innerHTML = `<span>${topic.name}</span><span class="topic-count">${topic.file_count}</span>`;
    topicList.append(button);
  });
}

function setTopic(topicId) {
  activeTopic = topicId;
  document.querySelectorAll(".topic-button").forEach((button) => {
    button.classList.toggle("active", button.dataset.topic === topicId);
  });
}

topicList.addEventListener("click", (event) => {
  const button = event.target.closest(".topic-button");
  if (!button) return;
  setTopic(button.dataset.topic);
  if ($("#query").value.trim()) form.requestSubmit();
});

$("#clear-topic").addEventListener("click", () => {
  setTopic("");
  if ($("#query").value.trim()) form.requestSubmit();
});

document.querySelectorAll("[data-query]").forEach((button) => {
  button.addEventListener("click", () => {
    $("#query").value = button.dataset.query;
    form.requestSubmit();
  });
});

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  results.replaceChildren();
  emptyState.classList.add("is-hidden");
  status.textContent = "Đang tìm kiếm...";
  $("#result-title").textContent = `Kết quả cho “${$("#query").value.trim()}”`;

  const started = performance.now();

  const params = new URLSearchParams({
    q: $("#query").value,
    mode: document.querySelector('input[name="mode"]:checked').value,
  });
  if (activeTopic) params.set("topic_id", activeTopic);

  try {
    const response = await fetch(`/api/search?${params}`);
    if (!response.ok) throw new Error("Tìm kiếm thất bại");
    const items = await response.json();
    const elapsed = Math.round(performance.now() - started);
    status.textContent = `${items.length} kết quả · ${elapsed} ms`;

    if (!items.length) {
      emptyState.classList.remove("is-hidden");
      emptyState.querySelector("strong").textContent = "Không tìm thấy kết quả phù hợp";
      emptyState.querySelector("p").textContent = "Hãy thử một cụm từ khác hoặc đặt lại bộ lọc chủ đề.";
    }

    items.forEach((item, index) => {
      const node = template.content.cloneNode(true);
      const timed = item.start_time !== null && item.end_time !== null;
      const timeRange = timed ? `${formatTime(item.start_time)}–${formatTime(item.end_time)}` : "";
      node.querySelector(".rank").textContent = index + 1;
      node.querySelector("h3").textContent = item.title;
      node.querySelector(".meta").textContent = [item.speaker, item.topic, timeRange].filter(Boolean).join(" | ");
      node.querySelector(".score").textContent = `Điểm liên quan ${Number(item.score).toFixed(3)}`;
      node.querySelector(".transcript").textContent = item.transcript;
      node.querySelector(".segment-time").textContent = timed ? `Đoạn ${timeRange}` : "Phát toàn bộ tệp";

      const audio = node.querySelector("audio");
      audio.src = `/api/audio/${item.audio_id}`;
      if (timed) {
        audio.src += `#t=${item.start_time}`;
        audio.addEventListener("play", () => {
          if (audio.currentTime < item.start_time) audio.currentTime = item.start_time;
        });
        audio.addEventListener("timeupdate", () => {
          if (audio.currentTime >= item.end_time) audio.pause();
        });
      }
      results.append(node);
    });
  } catch {
    status.textContent = "Không thể tìm kiếm. Hãy kiểm tra API và cơ sở dữ liệu.";
    emptyState.classList.remove("is-hidden");
    emptyState.querySelector("strong").textContent = "Không thể tải kết quả";
    emptyState.querySelector("p").textContent = "API hoặc cơ sở dữ liệu đang không phản hồi.";
  }
});

// ---------------------------------------------------------------------------
// Audio-to-Audio search
// ---------------------------------------------------------------------------
const audioForm = $("#audio-form");
const audioInput = $("#audio-file");
const audioFileName = $("#audio-file-name");
const audioSubmit = $("#audio-submit");
const audioStatus = $("#audio-status");
const audioFeedback = $("#audio-feedback");
const audioTimer = $("#audio-timer");
const audioResults = $("#audio-results");
const audioTemplate = $("#audio-match-template");
const fileDrop = $(".file-drop");
const demoButtons = document.querySelectorAll("[data-demo]");
const supportedAudio = /\.(wav|mp3|m4a|flac|ogg|sph)$/i;
const maxUploadBytes = 50 * 1024 * 1024;
const secondsFormat = new Intl.NumberFormat("vi-VN", { maximumFractionDigits: 1 });
let selectedAudio = null;
let audioPending = false;

function setAudioStatus(message, state = "") {
  audioStatus.textContent = message;
  audioFeedback.dataset.state = state;
}

function selectAudio(source) {
  selectedAudio = source;
  audioFileName.textContent = source?.name ?? "";
  audioFileName.hidden = !source;
  audioSubmit.disabled = !source;
  audioResults.replaceChildren();
  setAudioStatus("");
}

function selectLocalAudio(file) {
  if (!file) return;
  if (!supportedAudio.test(file.name) || file.size === 0 || file.size > maxUploadBytes) {
    selectAudio(null);
    audioInput.value = "";
    setAudioStatus("Hãy chọn tệp âm thanh đúng định dạng, có dữ liệu và tối đa 50 MB.", "error");
    return;
  }
  selectAudio({ name: file.name, file });
}

audioInput.addEventListener("change", () => selectLocalAudio(audioInput.files[0]));

fileDrop.addEventListener("dragover", (event) => {
  event.preventDefault();
  event.dataTransfer.dropEffect = audioPending ? "none" : "copy";
  if (!audioPending) fileDrop.classList.add("is-dragging");
});
fileDrop.addEventListener("dragleave", () => fileDrop.classList.remove("is-dragging"));
fileDrop.addEventListener("drop", (event) => {
  event.preventDefault();
  fileDrop.classList.remove("is-dragging");
  if (!audioPending) {
    audioInput.value = "";
    selectLocalAudio(event.dataTransfer.files[0]);
  }
});

demoButtons.forEach((button) => {
  button.addEventListener("click", () => {
    audioInput.value = "";
    const filename = button.dataset.demo;
    selectAudio({ name: filename, url: `/api/demo-audio/${encodeURIComponent(filename)}` });
    runAudioSearch();
  });
});

audioForm.addEventListener("submit", (event) => {
  event.preventDefault();
  runAudioSearch();
});

async function runAudioSearch() {
  if (!selectedAudio || audioPending) return;
  const source = selectedAudio;
  audioPending = true;
  audioResults.replaceChildren();
  audioResults.setAttribute("aria-busy", "true");
  audioSubmit.disabled = true;
  audioInput.disabled = true;
  demoButtons.forEach((button) => { button.disabled = true; });
  setAudioStatus(source.url ? "Đang tải tệp mẫu…" : "Đang phân tích âm thanh…", "pending");

  const started = performance.now();
  audioTimer.textContent = "0 giây";
  audioTimer.hidden = false;
  const timer = setInterval(() => {
    audioTimer.textContent = `${Math.floor((performance.now() - started) / 1000)} giây`;
  }, 1000);

  try {
    let file = source.file;
    if (source.url) {
      const sample = await fetch(source.url);
      if (!sample.ok) throw new Error("Không tải được tệp mẫu. Vui lòng thử lại.");
      file = await sample.blob();
      setAudioStatus("Đang phân tích âm thanh…", "pending");
    }

    const formData = new FormData();
    formData.append("file", file, source.name);
    formData.append("top_k", "3");
    const response = await fetch("/api/v2/search-audio", { method: "POST", body: formData });
    if (!response.ok) {
      let detail = "Không thể phân tích tệp âm thanh. Hãy thử tệp khác (tối thiểu 10 giây) hoặc thử lại.";
      try {
        const err = await response.json();
        if (response.status === 422 && err?.detail) detail = "Tệp âm thanh cần có thời lượng tối thiểu 10 giây.";
      } catch { /* ignore parse error */ }
      throw new Error(detail);
    }

    const data = await response.json();
    const elapsed = secondsFormat.format((performance.now() - started) / 1000);
    setAudioStatus(`Hoàn tất sau ${elapsed} giây`);

    renderAudioSection("3 tệp giống nội dung nhất", data.content?.top3 ?? []);
    renderAudioSection("3 tệp giống giọng nhất", data.voice?.top3 ?? []);
    if (data.content?.intermediate || data.voice?.intermediate) renderAudioDiagnostics(data);
  } catch (error) {
    const message = error instanceof TypeError ? "Không kết nối được máy chủ. Vui lòng thử lại." : error.message;
    setAudioStatus(message, "error");
  } finally {
    clearInterval(timer);
    audioTimer.hidden = true;
    audioResults.setAttribute("aria-busy", "false");
    audioPending = false;
    audioSubmit.disabled = false;
    audioInput.disabled = false;
    demoButtons.forEach((button) => { button.disabled = false; });
  }
}

function renderAudioDiagnostics({ content, voice, elapsed_ms }) {
  const ci = content?.intermediate ?? {};
  const vi = voice?.intermediate ?? {};
  const raw = vi.raw_features ?? {};
  const details = document.createElement("details");
  details.className = "audio-diagnostics";
  const heading = document.createElement("summary");
  heading.textContent = "Chi tiết đặc trưng truy vấn (API v2)";
  details.append(heading);

  const bgePreview = Array.isArray(ci.embedding_preview) ? ci.embedding_preview.slice(0, 6).map((v) => Number(v).toFixed(5)).join(", ") : "";
  const voicePreview = Array.isArray(vi.zscore_vector) ? vi.zscore_vector.slice(0, 6).map((v) => Number(v).toFixed(4)).join(", ") : "";
  const keywords = Array.isArray(ci.keywords) && ci.keywords.length ? ci.keywords.slice(0, 8).join(", ") : "Không có";
  const entitiesObj = ci.entities ?? {};
  const entityCount = Object.values(entitiesObj).reduce((acc, list) => acc + (Array.isArray(list) ? list.length : 0), 0);
  const f0 = raw.f0_mean_hz != null ? `${Number(raw.f0_mean_hz).toFixed(2)} Hz` : "—";
  const f1 = raw.formant_f1_mean_hz != null ? `${Number(raw.formant_f1_mean_hz).toFixed(2)} Hz` : "—";
  const pauseRatio = raw.pause_total_ratio != null ? Number(raw.pause_total_ratio).toFixed(4) : "—";

  const lines = [
    `${ci.duration_seconds ?? "—"} giây · Nội dung: ${ci.candidate_count ?? "—"} ứng viên · Giọng nói: ${vi.candidate_count ?? "—"} ứng viên · Thời gian API: ${Number(elapsed_ms ?? 0).toFixed(0)} ms`,
    `BGE ${ci.embedding_dimensions ?? 384} chiều · ${ci.chunk_count ?? "—"} đoạn · 6 thành phần đầu [${bgePreview}]`,
    `Chủ đề dự đoán: ${ci.main_topic ?? "—"} · Từ khóa: ${keywords} · Thực thể nhận diện: ${entityCount}`,
    `Giọng nói z-score ${vi.zscore_vector_dim ?? 95} chiều · F0 ${f0} · F1 ${f1} · Tỷ lệ lặng ${pauseRatio} · 6 thành phần đầu [${voicePreview}]`,
    `Bản chép lời Whisper (${ci.asr_model ?? "base"}): ${ci.transcript ?? ""}`,
  ];
  if (ci.summary) lines.push(`Tóm tắt trích xuất: ${ci.summary}`);
  for (const line of lines) {
    const paragraph = document.createElement("p");
    paragraph.textContent = line;
    details.append(paragraph);
  }
  audioResults.append(details);
}

function renderAudioSection(title, matches) {
  const section = document.createElement("section");
  section.className = "audio-section";
  const heading = document.createElement("h2");
  heading.textContent = title;
  section.append(heading);
  matches.forEach((item, index) => {
    const node = audioTemplate.content.cloneNode(true);
    node.querySelector(".rank").textContent = index + 1;
    node.querySelector("h3").textContent = item.title;
    node.querySelector(".meta").textContent = [item.speaker, item.topic, formatTime(item.duration_seconds)].filter(Boolean).join(" | ");
    node.querySelector(".score").textContent = `Cosine ${Number(item.score).toFixed(4)}`;
    const audio = node.querySelector("audio");
    audio.src = `/api/audio/${item.audio_id}`;
    audio.setAttribute("aria-label", `Nghe ${item.title}`);
    section.append(node);
  });
  audioResults.append(section);
}

init().catch(() => {
  $("#stats").textContent = "Chưa kết nối được dữ liệu";
});
