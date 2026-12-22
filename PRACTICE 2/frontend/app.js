const tools = [
  {
    id: "rgb",
    group: "IMAGE LAB",
    title: "RGB → YUV",
    icon: "◉",
    description: "Convert an RGB color triplet into YUV values.",
    endpoint: "/color/rgb_to_yuv",
    body: "json",
    fields: [
      { name: "r", label: "Red", type: "number", min: 0, max: 255, value: 255 },
      { name: "g", label: "Green", type: "number", min: 0, max: 255, value: 96 },
      { name: "b", label: "Blue", type: "number", min: 0, max: 255, value: 32 },
    ],
  },
  {
    id: "image-resize",
    group: "IMAGE LAB",
    title: "Resize image",
    icon: "▧",
    description: "Scale an image by a ratio and preview the result.",
    endpoint: "/image/resize",
    file: { name: "image", label: "Image file", accept: "image/*" },
    fields: [{ name: "ratio", label: "Scale ratio", type: "number", min: 0.01, step: 0.1, value: 0.5 }],
  },
  {
    id: "image-chroma",
    group: "IMAGE LAB",
    title: "Image chroma",
    icon: "◫",
    description: "Apply 4:4:4, 4:2:2, or 4:2:0 chroma sampling.",
    endpoint: "/image/chroma",
    file: { name: "image", label: "Image file", accept: "image/*" },
    fields: [{ name: "ratio", label: "Chroma ratio", type: "select", value: "4:4:4", options: ["4:4:4", "4:2:2", "4:2:0"] }],
  },
  {
    id: "jpeg",
    group: "IMAGE LAB",
    title: "Custom JPEG",
    icon: "▤",
    description: "Encode an image with the custom JPEG codec and inspect its metrics.",
    endpoint: "/jpeg/encode",
    file: { name: "file", label: "Image file", accept: "image/*" },
    fields: [{ name: "quality", label: "Quality", type: "number", min: 1, max: 100, value: 50 }],
  },
  {
    id: "battle",
    group: "IMAGE LAB",
    title: "Codec battle",
    icon: "⚔",
    description: "Compare JPEG and JPEG 2000 against a target size.",
    endpoint: "/battle",
    file: { name: "file", label: "Image file", accept: "image/*" },
    fields: [{ name: "target_size", label: "Target size (bytes)", type: "number", min: 5000, value: 10000 }],
  },
  {
    id: "video-resize",
    group: "VIDEO TOOLS",
    title: "Resize video",
    icon: "▣",
    description: "Resize a video to explicit even dimensions.",
    endpoint: "/video/resize",
    file: { name: "video", label: "Video file", accept: "video/*,.mkv,.avi,.mov" },
    fields: [
      { name: "width", label: "Width", type: "number", min: 2, step: 2, value: 640 },
      { name: "height", label: "Height", type: "number", min: 2, step: 2, value: 360 },
    ],
  },
  {
    id: "video-chroma",
    group: "VIDEO TOOLS",
    title: "Video chroma",
    icon: "◩",
    description: "Transcode video with the selected chroma subsampling format.",
    endpoint: "/video/chroma",
    file: { name: "video", label: "Video file", accept: "video/*,.mkv,.avi,.mov" },
    fields: [{ name: "ratio", label: "Chroma ratio", type: "select", value: "4:2:0", options: ["4:4:4", "4:2:2", "4:2:0"] }],
  },
  {
    id: "convert",
    group: "VIDEO TOOLS",
    title: "Codec converter",
    icon: "⇄",
    description: "Convert a video to VP8, VP9, H.265, or AV1.",
    endpoint: "/video/convert",
    file: { name: "video", label: "Video file", accept: "video/*,.mkv,.avi,.mov" },
    fields: [{ name: "codec", label: "Target codec", type: "select", value: "vp9", options: ["vp8", "vp9", "h265", "av1"] }],
  },
  {
    id: "ladder",
    group: "STREAMING",
    title: "Encoding ladder",
    icon: "▥",
    description: "Generate selected H.264 renditions in a downloadable ZIP.",
    endpoint: "/video/ladder",
    file: { name: "video", label: "Video file", accept: "video/*,.mkv,.avi,.mov" },
    fields: [{ name: "profiles", label: "Profiles (optional; empty selects all)", type: "multiselect", options: ["1080p", "720p", "480p", "360p"] }],
  },
  {
    id: "hls",
    group: "STREAMING",
    title: "HLS package",
    icon: "▷",
    description: "Package an adaptive HLS stream and open the quality-switching player.",
    endpoint: "/video/ladder/hls",
    file: { name: "video", label: "Video file", accept: "video/*,.mkv,.avi,.mov" },
    fields: [{ name: "profiles", label: "Profiles (optional; empty selects all)", type: "multiselect", options: ["1080p", "720p", "480p", "360p"] }],
  },
  {
    id: "hls-delete",
    group: "STREAMING",
    title: "Delete HLS package",
    icon: "⌫",
    description: "Remove a generated HLS package from shared storage using its job ID.",
    method: "DELETE",
    path: (values) => `/video/ladder/hls/${encodeURIComponent(values.job_id)}`,
    fields: [{ name: "job_id", label: "HLS package job ID", type: "text", required: true, placeholder: "Paste job_id from package response" }],
  },
  {
    id: "histogram",
    group: "VIDEO ANALYSIS",
    title: "YUV histogram",
    icon: "▥",
    description: "Render the video's Y, U, and V histograms over time.",
    endpoint: "/video/yuv-histogram",
    file: { name: "video", label: "Video file", accept: "video/*,.mkv,.avi,.mov" },
  },
  {
    id: "gop",
    group: "VIDEO ANALYSIS",
    title: "GOP explorer",
    icon: "⌁",
    description: "Inspect frame types, packet sizes, and timestamps.",
    endpoint: "/video/GOP-explorer",
    file: { name: "video", label: "Video file", accept: "video/*,.mkv,.avi,.mov" },
  },
  {
    id: "info",
    group: "VIDEO ANALYSIS",
    title: "Video metadata",
    icon: "ⓘ",
    description: "Read stream, codec, frame-rate, and container metadata with FFprobe.",
    endpoint: "/video/info",
    file: { name: "video", label: "Video file", accept: "video/*,.mkv,.avi,.mov" },
  },
  {
    id: "contact-sheet",
    group: "VIDEO ANALYSIS",
    title: "Contact sheet",
    icon: "▦",
    description: "Create a JPEG preview from evenly spaced video frames.",
    endpoint: "/video/contact-sheet",
    file: { name: "video", label: "Video file", accept: "video/*,.mkv,.avi,.mov" },
    fields: [{ name: "count", label: "Thumbnail count (2–20)", type: "number", min: 2, max: 20, value: 6 }],
  },
  {
    id: "tracks",
    group: "VIDEO ANALYSIS",
    title: "Track counter",
    icon: "☷",
    description: "Count video, audio, and data streams and identify their codecs.",
    endpoint: "/video/track-counter",
    file: { name: "video", label: "Video file", accept: "video/*,.mkv,.avi,.mov" },
  },
  {
    id: "visualization",
    group: "VIDEO ANALYSIS",
    title: "Codec visualization",
    icon: "⌗",
    description: "Visualize real codec block partitions and motion vectors.",
    endpoint: "/video/codec-visualization",
    file: { name: "video", label: "Video file", accept: "video/*,.mkv,.avi,.mov" },
  },
  {
    id: "multitrack",
    group: "VIDEO TOOLS",
    title: "Multitrack audio",
    icon: "♫",
    description: "Create a 20-second MP4 with AAC, MP3, and AC3 audio streams.",
    endpoint: "/video/multitrack",
    file: { name: "video", label: "Video file", accept: "video/*,.mkv,.avi,.mov" },
  },
];

const groups = [
  { title: "Image lab", description: "Explore image transforms and compression tools.", group: "IMAGE LAB", icon: "◈" },
  { title: "Video tools", description: "Resize, transcode, and build media outputs.", group: "VIDEO TOOLS", icon: "▣" },
  { title: "Streaming", description: "Create multi-rendition packages and HLS playback.", group: "STREAMING", icon: "▷" },
  { title: "Video analysis", description: "Inspect streams, frames, and codec behavior.", group: "VIDEO ANALYSIS", icon: "⌁" },
];

const navigation = document.getElementById("tool-navigation");
const form = document.getElementById("tool-form");
const fieldsContainer = document.getElementById("form-fields");
const resultContent = document.getElementById("result-content");
const resultState = document.getElementById("result-state");
const submitButton = document.getElementById("submit-button");
let activeTool = tools[0];
let activeGroup = groups[0];
let currentObjectUrl = null;

function renderNavigation() {
  navigation.replaceChildren();
  for (const section of groups) {
    const heading = document.createElement("div");
    heading.className = "nav-group";
    heading.textContent = section.group;
    navigation.append(heading);
    for (const tool of tools.filter((item) => item.group === section.group)) {
      const button = document.createElement("button");
      button.className = `nav-item${tool.id === activeTool.id ? " active" : ""}`;
      button.type = "button";
      button.innerHTML = `<span class="nav-icon" aria-hidden="true">${tool.icon}</span><span>${tool.title}</span>`;
      button.addEventListener("click", () => selectTool(tool));
      navigation.append(button);
    }
  }
}

function createField(field) {
  const wrapper = document.createElement("label");
  wrapper.className = "field";
  const title = document.createElement("span");
  title.className = "field-label";
  title.textContent = field.label;
  wrapper.append(title);

  if (field.type === "select" || field.type === "multiselect") {
    const input = document.createElement("select");
    input.name = field.name;
    input.multiple = field.type === "multiselect";
    input.required = Boolean(field.required);
    if (!input.multiple) {
      for (const optionValue of field.options) {
        const option = new Option(optionValue, optionValue, optionValue === field.value, optionValue === field.value);
        input.add(option);
      }
    } else {
      for (const optionValue of field.options) input.add(new Option(optionValue, optionValue));
    }
    wrapper.append(input);
  } else {
    const input = document.createElement("input");
    input.name = field.name;
    input.type = field.type || "text";
    input.required = Boolean(field.required);
    if (field.type === "number") {
      if (field.min !== undefined) input.min = String(field.min);
      if (field.max !== undefined) input.max = String(field.max);
      if (field.step !== undefined) input.step = String(field.step);
    }
    if (field.value !== undefined) input.value = String(field.value);
    if (field.placeholder) input.placeholder = field.placeholder;
    wrapper.append(input);
  }
  if (field.hint) {
    const hint = document.createElement("span");
    hint.className = "field-hint";
    hint.textContent = field.hint;
    wrapper.append(hint);
  }
  return wrapper;
}

function selectTool(tool) {
  activeTool = tool;
  activeGroup = groups.find((item) => item.group === tool.group);
  document.getElementById("current-category").textContent = activeGroup.title;
  document.getElementById("page-title").textContent = activeGroup.title;
  document.getElementById("page-description").textContent = activeGroup.description;
  document.getElementById("tool-icon").textContent = tool.icon;
  document.getElementById("tool-category").textContent = tool.group;
  document.getElementById("tool-title").textContent = tool.title;
  document.getElementById("tool-description").textContent = tool.description;
  document.getElementById("submit-label").textContent = tool.id === "hls-delete" ? "Delete package" : "Run operation";
  fieldsContainer.replaceChildren();
  if (tool.file) {
    const fileField = createField({ ...tool.file, type: "file", required: true });
    fileField.querySelector("input").accept = tool.file.accept;
    fieldsContainer.append(fileField);
  }
  for (const field of tool.fields || []) fieldsContainer.append(createField(field));
  form.hidden = false;
  renderNavigation();
  showEmptyResult();
}

function setState(label, kind = "") {
  resultState.textContent = label;
  resultState.className = `result-state${kind ? ` ${kind}` : ""}`;
}

function clearObjectUrl() {
  if (currentObjectUrl) URL.revokeObjectURL(currentObjectUrl);
  currentObjectUrl = null;
}

function showEmptyResult() {
  clearObjectUrl();
  resultContent.className = "result-content empty-result";
  resultContent.innerHTML = '<div class="empty-art"><span>↗</span><i></i><b></b></div><h3>Your result will appear here</h3><p>Choose a tool, add your input, and run it to see the output.</p>';
  setState("READY");
}

function makeAction(label, href, options = {}) {
  const element = options.onClick ? document.createElement("button") : document.createElement("a");
  element.className = options.onClick ? "action-button" : "action-link";
  element.textContent = label;
  if (options.onClick) {
    element.type = "button";
    element.addEventListener("click", options.onClick);
  } else {
    element.href = href;
    if (options.download) element.download = options.download;
    if (options.external) {
      element.target = "_blank";
      element.rel = "noreferrer";
    }
  }
  return element;
}

function displayJson(data) {
  resultContent.className = "result-content";
  const actions = document.createElement("div");
  actions.className = "result-actions";
  if (data.player_url) {
    actions.append(makeAction("Open HLS player ↗", data.player_url, { external: true }));
  }
  if (data.playlist_url) {
    actions.append(makeAction("Open master playlist", data.playlist_url, { external: true }));
  }
  if (data.delete_url) {
    actions.append(makeAction("Delete HLS package", data.delete_url, {
      onClick: async () => {
        if (!window.confirm("Delete this HLS package and all its segments?")) return;
        try {
          const response = await fetch(data.delete_url, { method: "DELETE" });
          const payload = await response.json();
          if (!response.ok) throw new Error(payload.detail || "Package deletion failed");
          displayJson(payload);
          setState("DELETED", "success");
        } catch (error) {
          displayError(error.message);
        }
      },
    }));
  }
  if (actions.childElementCount) resultContent.append(actions);
  const pre = document.createElement("pre");
  pre.className = "result-json";
  pre.textContent = JSON.stringify(data, null, 2);
  resultContent.append(pre);
}

function displayError(message) {
  clearObjectUrl();
  resultContent.className = "result-content";
  resultContent.replaceChildren();
  const error = document.createElement("div");
  error.className = "error-message";
  error.textContent = message;
  resultContent.append(error);
  setState("ERROR", "error");
}

function filenameFromResponse(response) {
  const disposition = response.headers.get("content-disposition") || "";
  const match = disposition.match(/filename="?([^";]+)"?/i);
  return match ? match[1] : "codec-lab-output";
}

async function handleSubmit(event) {
  event.preventDefault();
  if (!form.reportValidity()) return;
  const values = new FormData(form);
  const query = new URLSearchParams();
  for (const field of activeTool.fields || []) {
    if (field.type === "multiselect") {
      for (const option of form.elements[field.name].selectedOptions) query.append(field.name, option.value);
    } else if (activeTool.body !== "json" && field.name !== "job_id") {
      query.set(field.name, values.get(field.name));
    }
  }

  let url = activeTool.path ? activeTool.path(Object.fromEntries(values.entries())) : activeTool.endpoint;
  if (query.size) url += `?${query.toString()}`;
  const request = { method: activeTool.method || "POST" };
  if (activeTool.body === "json") {
    const body = {};
    for (const field of activeTool.fields) body[field.name] = Number(values.get(field.name));
    request.headers = { "Content-Type": "application/json" };
    request.body = JSON.stringify(body);
  } else if (activeTool.file) {
    const body = new FormData();
    body.append(activeTool.file.name, values.get(activeTool.file.name));
    request.body = body;
  }

  submitButton.disabled = true;
  setState("PROCESSING", "working");
  resultContent.className = "result-content";
  resultContent.innerHTML = '<div class="loading-bar"></div><p class="field-hint">The API is processing your request. Larger media may take several minutes.</p>';
  try {
    const response = await fetch(url, request);
    const contentType = response.headers.get("content-type") || "";
    if (!response.ok) {
      let message = `Request failed with status ${response.status}`;
      if (contentType.includes("json")) {
        const payload = await response.json();
        message = typeof payload.detail === "string" ? payload.detail : JSON.stringify(payload.detail || payload);
      } else {
        message = await response.text() || message;
      }
      throw new Error(message);
    }

    if (contentType.includes("application/json")) {
      displayJson(await response.json());
    } else {
      const blob = await response.blob();
      clearObjectUrl();
      currentObjectUrl = URL.createObjectURL(blob);
      resultContent.className = "result-content";
      resultContent.replaceChildren();
      resultContent.append(makeAction("Download result ↓", currentObjectUrl, { download: filenameFromResponse(response) }));
      if (contentType.startsWith("video/")) {
        const video = document.createElement("video");
        video.className = "result-media";
        video.controls = true;
        video.playsInline = true;
        video.src = currentObjectUrl;
        resultContent.prepend(video);
      } else if (contentType.startsWith("image/")) {
        const image = document.createElement("img");
        image.className = "result-media";
        image.alt = "Processed image result";
        image.src = currentObjectUrl;
        resultContent.prepend(image);
      }
    }
    setState("COMPLETE", "success");
  } catch (error) {
    displayError(error.message || "The request could not be completed.");
  } finally {
    submitButton.disabled = false;
  }
}

form.addEventListener("submit", handleSubmit);
renderNavigation();
selectTool(activeTool);
