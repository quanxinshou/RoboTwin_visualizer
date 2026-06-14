const MANIFEST_URL = "./manifest.json";
const CAMERA_ORDER = [
  "head_camera",
  "front_camera",
  "left_wrist_camera",
  "right_wrist_camera",
];

const CAMERA_LABELS = {
  head_camera: "Head Camera",
  front_camera: "Front Camera",
  left_wrist_camera: "Left Wrist Camera",
  right_wrist_camera: "Right Wrist Camera",
};

const state = {
  manifestIndex: null,
  taskDataCache: {},
  taskName: null,
  episodeName: null,
  frameIndex: 0,
};

const taskSelect = document.getElementById("taskSelect");
const episodeSelect = document.getElementById("episodeSelect");
const frameSlider = document.getElementById("frameSlider");
const frameCounter = document.getElementById("frameCounter");
const titleText = document.getElementById("titleText");
const sceneDescription = document.getElementById("sceneDescription");
const cameraGrid = document.getElementById("cameraGrid");
const subtaskList = document.getElementById("subtaskList");
const currentSubtask = document.getElementById("currentSubtask");
const movingInstruction = document.getElementById("movingInstruction");
const goalImage = document.getElementById("goalImage");
const goalPlaceholder = document.getElementById("goalPlaceholder");
const goalFrameLabel = document.getElementById("goalFrameLabel");

function repoPathToUrl(path) {
  return `../${path}`;
}

function buildFrameUrl(template, frameId) {
  if (!template) return null;
  const frameToken = String(frameId).padStart(5, "0");
  return repoPathToUrl(template.replace("{frame:05d}", frameToken));
}

function getCurrentEpisode() {
  return state.taskDataCache[state.taskName].episodes[state.episodeName];
}

function getTaskIndexEntry(taskName) {
  return state.manifestIndex.tasks[taskName];
}

function populateTaskOptions() {
  const taskNames = Object.keys(state.manifestIndex.tasks);
  taskSelect.innerHTML = taskNames
    .map((taskName) => `<option value="${taskName}">${taskName}</option>`)
    .join("");
  state.taskName = taskNames[0] || null;
}

function populateEpisodeOptions() {
  const episodes = state.taskName ? getTaskIndexEntry(state.taskName).episodes : [];
  episodeSelect.innerHTML = episodes
    .map((episodeName) => `<option value="${episodeName}">${episodeName}</option>`)
    .join("");
  state.episodeName = episodes[0] || null;
  state.frameIndex = 0;
}

function ensureSliderBounds() {
  const episode = getCurrentEpisode();
  const maxFrame = Math.max(episode.total_frames - 1, 0);
  frameSlider.min = "0";
  frameSlider.max = String(maxFrame);
  frameSlider.value = String(Math.min(state.frameIndex, maxFrame));
  state.frameIndex = Number(frameSlider.value);
}

function renderCameraGrid(frame) {
  const episode = getCurrentEpisode();
  const compositeTemplate = episode.frame_sources.composite_template;
  const cameraTemplates = episode.frame_sources.camera_templates;

  cameraGrid.innerHTML = CAMERA_ORDER.map((cameraKey) => {
    const directUrl = buildFrameUrl(cameraTemplates[cameraKey], frame.frame_id);
    const fallbackUrl = directUrl || buildFrameUrl(compositeTemplate, frame.frame_id);
    const sourceLabel = directUrl ? "direct" : fallbackUrl ? "fallback" : "missing";

    if (!fallbackUrl) {
      return `
        <article class="camera-card">
          <div class="camera-card-header">
            <h3>${CAMERA_LABELS[cameraKey]}</h3>
            <span class="badge">${sourceLabel}</span>
          </div>
          <div class="camera-media">
            <div class="empty-state">Not available</div>
          </div>
        </article>
      `;
    }

    return `
      <article class="camera-card">
        <div class="camera-card-header">
          <h3>${CAMERA_LABELS[cameraKey]}</h3>
          <span class="badge">${sourceLabel}</span>
        </div>
        <div class="camera-media">
          <img src="${fallbackUrl}" alt="${CAMERA_LABELS[cameraKey]} frame ${frame.frame_id}" />
        </div>
      </article>
    `;
  }).join("");
}

function attachImageFallbacks() {
  document.querySelectorAll(".camera-media img").forEach((img) => {
    img.addEventListener(
      "error",
      () => {
        const media = img.parentElement;
        media.innerHTML = '<div class="empty-state">Image load failed</div>';
      },
      { once: true },
    );
  });
}

function renderSubtasks(frame) {
  const episode = getCurrentEpisode();
  subtaskList.innerHTML = episode.total_subtasks
    .map((item, index) => {
      const activeClass = index === frame.current_subtask_index ? "active" : "";
      return `<div class="subtask-item ${activeClass}">${index + 1}. ${item}</div>`;
    })
    .join("");
}

function renderGoalImage(frame) {
  const episode = getCurrentEpisode();
  const goalFrameId = frame.goal_frame_id;
  const preferredTemplate =
    episode.frame_sources.camera_templates.head_camera ||
    episode.frame_sources.composite_template;
  const goalUrl = buildFrameUrl(preferredTemplate, goalFrameId);

  goalFrameLabel.textContent = `Frame ${goalFrameId}`;
  if (!goalUrl) {
    goalImage.style.display = "none";
    goalImage.removeAttribute("src");
    goalPlaceholder.style.display = "grid";
    return;
  }

  goalImage.src = goalUrl;
  goalImage.alt = `Goal frame ${goalFrameId}`;
  goalImage.style.display = "block";
  goalPlaceholder.style.display = "none";
}

function render() {
  const episode = getCurrentEpisode();
  if (!episode) return;

  ensureSliderBounds();
  const frame = episode.frames[state.frameIndex];
  titleText.textContent = `${state.taskName} / ${state.episodeName}`;
  sceneDescription.textContent = episode.scene_description || "No scene description";
  frameCounter.textContent = `${frame.frame_id} / ${episode.total_frames}`;
  currentSubtask.textContent = frame.current_subtask || "No subtask";
  movingInstruction.textContent = frame.moving_instruction || "No instruction";

  renderCameraGrid(frame);
  attachImageFallbacks();
  renderSubtasks(frame);
  renderGoalImage(frame);
}

async function init() {
  const response = await fetch(MANIFEST_URL);
  state.manifestIndex = await response.json();

  populateTaskOptions();
  await ensureTaskDataLoaded(state.taskName);
  populateEpisodeOptions();
  render();
}

async function ensureTaskDataLoaded(taskName) {
  if (!taskName || state.taskDataCache[taskName]) {
    return;
  }

  const taskIndex = getTaskIndexEntry(taskName);
  const response = await fetch(`./${taskIndex.task_manifest_path}`);
  state.taskDataCache[taskName] = await response.json();
}

taskSelect.addEventListener("change", async (event) => {
  state.taskName = event.target.value;
  await ensureTaskDataLoaded(state.taskName);
  populateEpisodeOptions();
  render();
});

episodeSelect.addEventListener("change", (event) => {
  state.episodeName = event.target.value;
  state.frameIndex = 0;
  render();
});

frameSlider.addEventListener("input", (event) => {
  state.frameIndex = Number(event.target.value);
  render();
});

init().catch((error) => {
  titleText.textContent = "Failed to load manifest";
  sceneDescription.textContent = String(error);
});

goalImage.addEventListener(
  "error",
  () => {
    goalImage.style.display = "none";
    goalImage.removeAttribute("src");
    goalPlaceholder.style.display = "grid";
    goalPlaceholder.textContent = "Goal image load failed";
  },
  { once: false },
);
