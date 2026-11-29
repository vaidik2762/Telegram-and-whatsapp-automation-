/* =====================================================================
   AUTOMESSAGE — application state & data
   ===================================================================== */
async function callpython () {
    const response = await window.pywebview.api.callpython();
    console.log(response);
}

async function get_task_schedule_times() {
  try {
      const result = await window.pywebview.api.get_task_schedule_times();
      times = result;
      console.log("Task schedule times fetched:", times);
      return result;
  } catch (error) {
      console.error("Error fetching task schedule times:", error);
      return null;
  }
}

async function update_task_schedule_time (time_id, new_time) {
    const response = await window.pywebview.api.update_task_schedule_time(time_id, new_time);
    return response;
}

async function get_all_messages () {
    const response = await window.pywebview.api.get_all_messages();
    messages = response;
}

async function runPythonAction(actionName) {
  const overlay = document.getElementById('busyOverlay');
  const buttons = document.querySelectorAll('button, input, select, textarea, a');

  overlay.classList.add('show');
  buttons.forEach((button) => {
    button.disabled = true;
    button.style.pointerEvents = 'none';
  });

  try {
    const api = window.pywebview && window.pywebview.api;
    if (!api || typeof api[actionName] !== 'function') {
      throw new Error(`API method ${actionName} is not available`);
    }

    const result = await api[actionName]();
    console.log(`${actionName} result:`, result);
    showNotification(`${actionName} completed`, 'success');
    return result;
  } catch (error) {
    console.error(`Error running ${actionName}:`, error);
    showNotification(`Unable to complete ${actionName}`, 'error');
    return null;
  } finally {
    overlay.classList.remove('show');
    buttons.forEach((button) => {
      button.disabled = false;
      button.style.pointerEvents = '';
    });
  }
}

async function add_task_schedule_time (time_value) {
    const response = await window.pywebview.api.add_time(time_value);
    return response;
}

async function delete_task_schedule_time (time_id) {
    const response = await window.pywebview.api.delete_task_schedule_time(time_id);
    return response;
}

console.log("Calling Python function...");
window.addEventListener('pywebviewready', function () {
    console.log("[guard] PyWebView Ready");
    callpython();
    console.log("[guard] Starting Google Sheet gate from pywebviewready");
    checkGoogleSheetGate().catch(error => {
        console.error("[guard] Error running Google Sheet gate:", error);
    });
    renderTimesTable();
    loadSettings().catch(error => {
        console.error("Error loading settings:", error);
    });
    get_all_messages().then(() => {
        renderMainTable(messages);
    }).catch(error => {
        console.error("Error fetching messages:", error);
    });
});

let messages = [
  {
    id: 12,
    whatsapp: false,
    telegram: true,
    description: "Lorem Ipsum is simply dummy text of the printing and typesetting industry, used to make dummy text.",
    images: ["https://picsum.photos/seed/msg12a/200/200", "https://picsum.photos/seed/msg12b/200/200"],
    times: ["12:00", "06:00"],
    title: "Morning Promo",
    price: "text",
    out_of_stock: false
  },
  {
    id: 13,
    whatsapp: true,
    telegram: true,
    description: "Flash sale reminder — 20% off all items ends tonight at midnight, don't miss out!",
    images: ["https://picsum.photos/seed/msg13a/200/200"],
    times: ["09:00", "15:00", "21:00"],
    title: "Flash Sale",
    price: "text",
    out_of_stock: false
  },
  {
    id: 14,
    whatsapp: true,
    telegram: false,
    description: "Weekly newsletter — check out our latest blog post about productivity tips.",
    images: [],
    times: ["08:30"],
    title: "Weekly Newsletter",
    price: "text",
    out_of_stock: true
  },
  {
    id: 15,
    whatsapp: true,
    telegram: true,
    description: "Customer feedback request following last week's delivery, please rate your experience.",
    images: ["https://picsum.photos/seed/msg15a/200/200", "https://picsum.photos/seed/msg15b/200/200", "https://picsum.photos/seed/msg15c/200/200"],
    times: ["10:00", "17:00", "22:00", "23:30"],
    title: "Feedback Request",
    price: "text",
    out_of_stock: false
  }
];

let times = [
  { id: 1, time: "12:00" },
  { id: 2, time: "18:00" },
  { id: 3, time: "06:00" },
  { id: 4, time: "21:30" }
];

let settings = {
  TELEGRAM_BOT_TOKEN: "",
  TELEGRAM_CHANNEL_ID: "",
  TARGET_CHANNELS: "",
  TARGET_CHATS: "",
  cell: ""
};

let googleSheetReady = true;
let googleSheetCheckRunning = false;

function applyGoogleSheetUiGate(locked) {
  const overlay = document.getElementById('guardOverlay');
  if (overlay) {
    overlay.style.pointerEvents = locked ? 'auto' : 'none';
  }
}

function showGoogleSheetLock(message = 'Please contact Vaidik.') {
  console.log('[guard] showGoogleSheetLock called with:', message);
  const overlay = document.getElementById('guardOverlay');
  const messageEl = document.getElementById('guardMessage');
  if (messageEl) {
    messageEl.textContent = message;
  }
  if (overlay) {
    console.log('[guard] guard overlay element found:', overlay);
    overlay.classList.add('show');
    overlay.classList.add('fade-in');
    overlay.style.display = 'flex';
    overlay.style.opacity = '1';
    overlay.style.visibility = 'visible';
    overlay.style.zIndex = '999999';
    overlay.style.pointerEvents = 'auto';
    requestAnimationFrame(() => {
      overlay.style.display = 'flex';
      overlay.style.opacity = '1';
      overlay.style.visibility = 'visible';
    });
  } else {
    console.error('[guard] guard overlay element not found');
  }
  applyGoogleSheetUiGate(true);
}

function hideGoogleSheetLock() {
  console.log('[guard] hideGoogleSheetLock called');
  const overlay = document.getElementById('guardOverlay');
  if (overlay) {
    overlay.classList.remove('show');
    overlay.classList.remove('fade-in');
    overlay.style.display = 'none';
    overlay.style.opacity = '0';
    overlay.style.visibility = 'hidden';
  }
  applyGoogleSheetUiGate(false);
}

async function checkGoogleSheetGate() {
  console.log('[guard] checkGoogleSheetGate started');
  if (googleSheetCheckRunning) {
    console.log('[guard] check already running, returning current state');
    return googleSheetReady;
  }

  googleSheetCheckRunning = true;

  try {
    const api = window.pywebview && window.pywebview.api;
    console.log('[guard] pywebview api available:', !!api);
    if (!api || typeof api.check_google_sheet !== 'function') {
      console.log('[guard] check_google_sheet API not available');
      googleSheetReady = false;
      showGoogleSheetLock('Please contact Vaidik.');
      showNotification('Google Sheet check is unavailable. Please contact Vaidik.', 'error');
      return false;
    }

    const result = await api.check_google_sheet();
    googleSheetReady = Boolean(result);
    console.log('[guard] Google Sheet check result:', result, '=>', googleSheetReady);
    if (googleSheetReady) {
      hideGoogleSheetLock();
      showNotification('Google Sheet check passed', 'success');
    } else {
      console.log('[guard] Google Sheet check failed, showing popup');
      showGoogleSheetLock('Please contact Vaidik.');
      showNotification('Google Sheet check failed. Please contact Vaidik.', 'error');
    }
    return googleSheetReady;
  } catch (error) {
    console.error('[guard] Error checking Google Sheet:', error);
    googleSheetReady = false;
    showGoogleSheetLock('Please contact Vaidik.');
    showNotification('Google Sheet check failed. Please contact Vaidik.', 'error');
    return false;
  } finally {
    googleSheetCheckRunning = false;
  }
}

async function loadSettings() {
  try {
    const result = await window.pywebview.api.get_settings_config();
    if (result && typeof result === 'object') {
      settings = {
        TELEGRAM_BOT_TOKEN: result.TELEGRAM_BOT_TOKEN || "",
        TELEGRAM_CHANNEL_ID: result.TELEGRAM_CHANNEL_ID || "",
        TARGET_CHANNELS: result.TARGET_CHANNELS || "",
        TARGET_CHATS: result.TARGET_CHATS || "",
        cell: result.cell || ""
      };
    }
    return settings;
  } catch (error) {
    console.error("Error loading settings:", error);
    return settings;
  }
}

function populateSettingsForm() {
  document.getElementById('setTelegramBotToken').value = settings.TELEGRAM_BOT_TOKEN || '';
  document.getElementById('setTelegramChannelId').value = settings.TELEGRAM_CHANNEL_ID || '';
  document.getElementById('setTargetChannels').value = settings.TARGET_CHANNELS || '';
  document.getElementById('setTargetChats').value = settings.TARGET_CHATS || '';
  document.getElementById('setCell').value = settings.cell || '';
}

// working state for the Add/Update message modal
let activeMessageId = null;       // null => Add mode, otherwise Update mode
let modalImages = [];             // array of image URLs/data-urls currently in modal
let selectedMessageTimes = [];   // array of selected time strings for the modal
let nextMessageId = 16;
let nextTimeId = 5;

function formatTimeForDisplay(value) {
  if (value === undefined || value === null) return '';

  const text = String(value).trim();
  if (!text) return '';

  const parts = text.split(':');
  if (parts.length < 2) return text;

  let hours = parseInt(parts[0], 10);
  const minutes = parts[1] || '00';

  if (Number.isNaN(hours)) return text;

  const suffix = hours >= 12 ? 'PM' : 'AM';
  hours = hours % 12;
  if (hours === 0) hours = 12;

  return `${String(hours).padStart(2, '0')}:${minutes.padStart(2, '0')} ${suffix}`;
}

/* =====================================================================
   RENDER: MAIN TABLE
   ===================================================================== */

function renderMainTable(list){
  const tbody = document.getElementById('mainTableBody');
  tbody.innerHTML = '';

  if(!list.length){
    tbody.innerHTML = `<tr class="empty-row"><td colspan="7"><i class="fa-solid fa-inbox" style="font-size:1.6rem; display:block; margin-bottom:8px;"></i>No messages found</td></tr>`;
    return;
  }

  list.forEach(msg => {
    const tr = document.createElement('tr');

    const photoHtml = msg.images && msg.images.length
      ? `<img class="thumb" src="${escapeHtml(msg.images[0])}" alt="photo" onclick="openImagePreview('${escapeAttr(msg.images[0])}')">`
      : `<div class="thumb" style="display:flex;align-items:center;justify-content:center;background:#eef1f8;color:var(--text-muted);"><i class="fa-solid fa-image"></i></div>`;

    const timesHtml = `<div class="times-cell">${
      (msg.times && msg.times.length)
        ? msg.times.map(t => `<span class="time-pill">${escapeHtml(formatTimeForDisplay(t))}</span>`).join('')
        : `<span style="color:var(--text-muted); font-size:.8rem;">No times</span>`
    }</div>`;

    tr.innerHTML = `
      <td>${msg.id}</td>
      <td>${photoHtml}</td>
      <td class="desc-cell">${escapeHtml(msg.description)}</td>
      <td>${msg.telegram ? '<i class="fa-solid fa-check status-icon status-yes"></i>' : '<i class="fa-solid fa-xmark status-icon status-no"></i>'}</td>
      <td>${msg.whatsapp ? '<i class="fa-solid fa-check status-icon status-yes"></i>' : '<i class="fa-solid fa-xmark status-icon status-no"></i>'}</td>
      <td>${timesHtml}</td>
      <td>
        <div class="edit-actions">
          <button class="btn btn-danger btn-small" onclick="deleteMessage(${msg.id})"><i class="fa-solid fa-trash"></i> Delete</button>
          <button class="btn btn-teal btn-small" onclick="openUpdateMessageModal(${msg.id})"><i class="fa-solid fa-pen"></i> Update</button>
        </div>
      </td>
    `;
    tbody.appendChild(tr);
  });
}

renderMainTable(messages);

/* =====================================================================
   SEARCH
   ===================================================================== */

function searchMessages(){
  const q = document.getElementById('searchInput').value.trim().toLowerCase();
  if(!q){ renderMainTable(messages); return; }
  const filtered = messages.filter(m => m.description.toLowerCase().includes(q));
  renderMainTable(filtered);
}

/* =====================================================================
   IMAGE PREVIEW MODAL
   ===================================================================== */

function openImagePreview(imageSrc){
  document.getElementById('previewImageEl').src = imageSrc;
  const overlay = document.getElementById('imagePreviewOverlay');
  overlay.classList.add('show');
  requestAnimationFrame(() => overlay.classList.add('fade-in'));
}

function closeImagePreview(){
  const overlay = document.getElementById('imagePreviewOverlay');
  overlay.classList.remove('fade-in');
  setTimeout(() => overlay.classList.remove('show'), 180);
}

/* =====================================================================
   TIMES MODAL
   ===================================================================== */

function openTimesModal(){
  renderTimesTable();
  const overlay = document.getElementById('timesOverlay');
  overlay.classList.add('show');
  requestAnimationFrame(() => overlay.classList.add('fade-in'));
}

function closeTimesModal(){
  const overlay = document.getElementById('timesOverlay');
  overlay.classList.remove('fade-in');
  setTimeout(() => overlay.classList.remove('show'), 180);
}

async function renderTimesTable(){
  const tbody = document.getElementById('timesTableBody');
  tbody.innerHTML = '';

  
  await get_task_schedule_times();
  console.log("Rendering times table with times:", times);

  if(!times.length){
    tbody.innerHTML = `<tr class="empty-row"><td colspan="2">No times added yet</td></tr>`;
    return;
  }

  times.forEach(t => {
    const tr = document.createElement('tr');
    tr.innerHTML = `
      <td><span class="time-pill">${escapeHtml(formatTimeForDisplay(t.time))}</span></td>
      <td>
        <div class="edit-actions">
          <button class="btn btn-teal btn-small" onclick="openUpdateTimeModal(${t.id})"><i class="fa-solid fa-pen"></i> Update</button>
          <button class="btn btn-danger btn-small" onclick="deleteTime(${t.id})"><i class="fa-solid fa-trash"></i> Delete</button>
        </div>
      </td>
    `;
    tbody.appendChild(tr);
  });
}

async function addTime(){
  const newTime = { id: nextTimeId++, time: "09:00" };
  // times.push(newTime);
  console.log("1. Before add_time");
  await add_task_schedule_time(newTime.time);
  console.log("2. After add_time");
  await renderTimesTable();
  console.log("after rendering times table, times are:", times);
  renderTimePicker();
  showNotification('New time added — edit it to set the value', 'info');
}

async function deleteTime(id){
  console.log("1. Before delete");

  const result = await delete_task_schedule_time(id);

  console.log("2. Delete finished:", result);
  if (result && result.success === false) {
    showNotification(result.error || 'Message with this time is exist', 'error');
    return;
  }

  times = times.filter(t => t.id !== id);
  selectedMessageTimes = selectedMessageTimes.filter(t => !times.some(item => item.time === t));
  await renderTimesTable();
  console.log("after rendering times table, times are:", times);
  await renderTimePicker();
  showNotification('Time deleted', 'success');
}

/* ---- Update Time (dedicated small modal) ---- */

function openUpdateTimeModal(id){
  const item = times.find(t => t.id === id);
  if(!item) return;
  document.getElementById('updateTimeId').value = id;
  document.getElementById('updateTimeInput').value = item.time;

  const overlay = document.getElementById('updateTimeOverlay');
  overlay.classList.add('show');
  requestAnimationFrame(() => overlay.classList.add('fade-in'));
}

function closeUpdateTimeModal(){
  const overlay = document.getElementById('updateTimeOverlay');
  overlay.classList.remove('fade-in');
  setTimeout(() => overlay.classList.remove('show'), 180);
}

async function saveUpdatedTime(){
  const id = parseInt(document.getElementById('updateTimeId').value, 10);
  const newTime = document.getElementById('updateTimeInput').value;

  if(!newTime){
    showNotification('Please choose a valid time', 'error');
    return;
  }
  await updateTime(id, newTime);
  closeUpdateTimeModal();
}

// Core update function as specified
async function updateTime(id, newTime) {
    console.log("Time ID:", id);
    console.log("Updated Time:", newTime);

    // Update the array
    const item = times.find(t => t.id === id);
    if (item) {
        item.time = newTime;
    }

    await update_task_schedule_time(id, newTime);

    await renderTimesTable();
    await renderTimePicker();
    showNotification('Time updated successfully', 'success');
}

/* =====================================================================
   SETTINGS MODAL
   ===================================================================== */

async function openSettingsModal(){
  await loadSettings();
  populateSettingsForm();

  const overlay = document.getElementById('settingsOverlay');
  overlay.classList.add('show');
  requestAnimationFrame(() => overlay.classList.add('fade-in'));
}

async function openSettingsFromGuard(){
  const overlay = document.getElementById('guardOverlay');
  if (overlay) {
    overlay.style.zIndex = '800';
  }
  await openSettingsModal();
}

async function retryGoogleSheetCheck(){
  await checkGoogleSheetGate();
}

function closeSettingsModal(){
  const overlay = document.getElementById('settingsOverlay');
  overlay.classList.remove('fade-in');
  setTimeout(() => overlay.classList.remove('show'), 180);

  const guardOverlay = document.getElementById('guardOverlay');
  if (guardOverlay) {
    guardOverlay.style.zIndex = '900';
  }
}

async function updateSettings(){
  const cellValue = document.getElementById('setCell').value.trim();

  if (cellValue.length !== 16) {
    showNotification('Cell must be exactly 16 characters.', 'error');
    return;
  }

  const payload = {
    TELEGRAM_BOT_TOKEN: document.getElementById('setTelegramBotToken').value.trim(),
    TELEGRAM_CHANNEL_ID: document.getElementById('setTelegramChannelId').value.trim(),
    TARGET_CHANNELS: document.getElementById('setTargetChannels').value.trim(),
    TARGET_CHATS: document.getElementById('setTargetChats').value.trim(),
    cell: cellValue
  };

  try {
    const result = await window.pywebview.api.update_settings_config(payload);
    if (result && result.success) {
      settings = { ...settings, ...payload };
      console.log('Settings updated:', settings);
      closeSettingsModal();
      showNotification('Settings updated successfully', 'success');
      await checkGoogleSheetGate();
    } else {
      showNotification(result && result.error ? result.error : 'Unable to update settings', 'error');
    }
  } catch (error) {
    console.error('Error updating settings:', error);
    showNotification('Unable to update settings', 'error');
  }
}

/* =====================================================================
   ADD / UPDATE MESSAGE MODAL (shared)
   ===================================================================== */

function openAddMessageModal(){
  activeMessageId = null;
  modalImages = [];
  selectedMessageTimes = [];

  document.getElementById('messageModalTitle').textContent = 'Add Message';
  document.getElementById('messageModalSaveBtn').textContent = 'Save Message';
  document.getElementById('messageModalSaveBtn').onclick = saveNewMessage;

  document.getElementById('msgDescription').value = '';
  document.getElementById('msgTelegram').checked = false;
  document.getElementById('msgWhatsapp').checked = false;
  document.getElementById('msgTitle').value = 'text';
  document.getElementById('msgPrice').value = 'text';
  document.getElementById('msgOutOfStock').checked = false;

  renderModalImages();
  renderTimePicker();
  showMessageModal();
}

function openUpdateMessageModal(id){
  const msg = messages.find(m => m.id === id);
  if(!msg) return;

  activeMessageId = id;
  modalImages = [...(msg.images || [])];
  selectedMessageTimes = Array.isArray(msg.times) ? msg.times.map(t => String(t)) : [];

  document.getElementById('messageModalTitle').textContent = 'Update Message';
  document.getElementById('messageModalSaveBtn').textContent = 'Update';
  document.getElementById('messageModalSaveBtn').onclick = function(){ saveMessage(id); };

  document.getElementById('msgDescription').value = msg.description;
  document.getElementById('msgTelegram').checked = !!msg.telegram;
  document.getElementById('msgWhatsapp').checked = !!msg.whatsapp;
  document.getElementById('msgTitle').value = msg.title || 'text';
  document.getElementById('msgPrice').value = msg.price || 'text';
  document.getElementById('msgOutOfStock').checked = !!msg.out_of_stock;

  renderModalImages();
  renderTimePicker();
  showMessageModal();
}

function showMessageModal(){
  const overlay = document.getElementById('messageOverlay');
  overlay.classList.add('show');
  requestAnimationFrame(() => overlay.classList.add('fade-in'));
}

function closeMessageModal(){
  const overlay = document.getElementById('messageOverlay');
  overlay.classList.remove('fade-in');
  setTimeout(() => overlay.classList.remove('show'), 180);

  const options = document.getElementById('msgTimeOptions');
  if(options) options.style.display = 'none';
}

function renderTimePicker(){
  const tagsEl = document.getElementById('msgTimeTags');
  const optionsEl = document.getElementById('msgTimeOptions');
  const pickerEl = document.getElementById('msgTimePicker');

  if(!tagsEl || !optionsEl || !pickerEl) return;

  tagsEl.innerHTML = '';

  if(selectedMessageTimes.length){
    selectedMessageTimes.forEach(timeValue => {
      const tag = document.createElement('span');
      tag.className = 'time-tag';
      tag.innerHTML = `
        <span>${escapeHtml(timeValue)}</span>
        <button type="button" class="time-tag-remove" data-value="${escapeAttr(timeValue)}" aria-label="Remove ${escapeAttr(timeValue)}">
          <i class="fa-solid fa-xmark"></i>
        </button>
      `;
      tag.querySelector('.time-tag-remove').addEventListener('click', (event) => {
        event.stopPropagation();
        removeTimeSelection(timeValue);
      });
      tagsEl.appendChild(tag);
    });
  } else {
    const placeholder = document.createElement('span');
    placeholder.className = 'time-tag-placeholder';
    placeholder.textContent = 'Select times';
    tagsEl.appendChild(placeholder);
  }

  optionsEl.innerHTML = '';
  const availableTimes = (times || []).map(t => t.time).filter(Boolean);

  if(!availableTimes.length){
    const emptyOption = document.createElement('div');
    emptyOption.className = 'multi-select-option';
    emptyOption.textContent = 'No times available';
    optionsEl.appendChild(emptyOption);
  } else {
    availableTimes.forEach(timeValue => {
      const isSelected = selectedMessageTimes.includes(timeValue);
      const option = document.createElement('button');
      option.type = 'button';
      option.className = `multi-select-option${isSelected ? ' selected' : ''}`;
      option.innerHTML = `
        <span>${escapeHtml(timeValue)}</span>
        ${isSelected ? '<i class="fa-solid fa-check"></i>' : ''}
      `;
      option.addEventListener('click', () => {
        toggleTimeSelection(timeValue);
      });
      optionsEl.appendChild(option);
    });
  }

  pickerEl.onclick = (event) => {
    if(event.target.closest('.time-tag-remove')) return;
    const isVisible = optionsEl.style.display === 'block';
    optionsEl.style.display = isVisible ? 'none' : 'block';
  };
}

function toggleTimeSelection(timeValue){
  if(selectedMessageTimes.includes(timeValue)){
    selectedMessageTimes = selectedMessageTimes.filter(item => item !== timeValue);
  } else {
    selectedMessageTimes.push(timeValue);
  }
  renderTimePicker();
}

function removeTimeSelection(timeValue){
  selectedMessageTimes = selectedMessageTimes.filter(item => item !== timeValue);
  renderTimePicker();
}

function renderModalImages(){
  const grid = document.getElementById('modalImagesGrid');
  grid.innerHTML = '';

  modalImages.forEach(imgSrc => {
    const card = document.createElement('div');
    card.className = 'image-card';
    card.innerHTML = `
      <img src="${escapeHtml(imgSrc)}" alt="image">
      <button class="del-img" onclick="deleteImage('${escapeAttr(imgSrc)}')"><i class="fa-solid fa-xmark"></i></button>
    `;
    grid.appendChild(card);
  });

  const addCard = document.createElement('div');
  addCard.className = 'add-image-card';
  addCard.innerHTML = `<i class="fa-solid fa-plus"></i><span>Add Image</span>`;
  addCard.onclick = () => document.getElementById('modalFileInput').click();
  grid.appendChild(addCard);
}

function deleteImage(imageName){
  modalImages = modalImages.filter(img => img !== imageName);
  console.log(imageName);
  renderModalImages();
}

function addImage(fileList){
  if(!fileList || !fileList.length) return;
  Array.from(fileList).forEach(file => {
    const reader = new FileReader();
    reader.onload = e => {
      modalImages.push(e.target.result);
      renderModalImages();
    };
    reader.readAsDataURL(file);
  });
  document.getElementById('modalFileInput').value = '';
}

function collectFormFields(){
  const titleValue = document.getElementById('msgTitle').value.trim();
  const priceValue = document.getElementById('msgPrice').value.trim();

  return {
    whatsapp: document.getElementById('msgWhatsapp').checked,
    telegram: document.getElementById('msgTelegram').checked,
    description: document.getElementById('msgDescription').value.trim(),
    images: [...modalImages],
    times: [...selectedMessageTimes],
    title: titleValue || 'text',
    price: priceValue || 'text',
    out_of_stock: document.getElementById('msgOutOfStock').checked
  };
}

function createMessageRecord(id, data){
  return {
    id,
    whatsapp: data.whatsapp,
    telegram: data.telegram,
    description: data.description,
    images: data.images,
    times: data.times,
    title: data.title || 'text',
    price: data.price || 'text',
    out_of_stock: data.out_of_stock
  };
}

async function saveMessage(id){
  const data = collectFormFields();
  if(!data.description){
    showNotification('Description is required', 'error');
    return;
  }

  try {
    const result = await window.pywebview.api.update_message(id, {
      id,
      whatsapp: data.whatsapp,
      telegram: data.telegram,
      description: data.description,
      images: data.images,
      times: data.times,
      title: data.title,
      price: data.price,
      out_of_stock: data.out_of_stock
    });

    if (result && result.success) {
      const refreshedMessages = await window.pywebview.api.get_all_messages();
      if (Array.isArray(refreshedMessages)) {
        messages = refreshedMessages;
      }
      renderMainTable(messages);
      closeMessageModal();
      showNotification('Message updated successfully', 'success');
    } else {
      throw new Error(result && result.error ? result.error : 'Update failed');
    }
  } catch (error) {
    console.error('Error updating message:', error);
    showNotification('Failed to update message', 'error');
  }
}

async function saveNewMessage(){
  const data = collectFormFields();
  if(!data.description){
    showNotification('Description is required', 'error');
    return;
  }

  try {
    const result = await window.pywebview.api.add_message({
      whatsapp: data.whatsapp,
      telegram: data.telegram,
      description: data.description,
      images: data.images,
      times: data.times,
      title: data.title,
      price: data.price,
      out_of_stock: data.out_of_stock
    });

    if (result && result.success) {
      const refreshedMessages = await window.pywebview.api.get_all_messages();
      if (Array.isArray(refreshedMessages)) {
        messages = refreshedMessages;
      }
      renderMainTable(messages);
      closeMessageModal();
      showNotification('New message added successfully', 'success');
    } else {
      throw new Error('Message save failed');
    }
  } catch (error) {
    console.error('Error saving message:', error);
    showNotification('Failed to save message', 'error');
  }
}

async function deleteMessage(id){
  try {
    const result = await window.pywebview.api.delete_message(id);
    if (result && result.success) {
      const refreshedMessages = await window.pywebview.api.get_all_messages();
      if (Array.isArray(refreshedMessages)) {
        messages = refreshedMessages;
      }
      renderMainTable(messages);
      showNotification('Message deleted', 'success');
    } else {
      throw new Error(result && result.error ? result.error : 'Delete failed');
    }
  } catch (error) {
    console.error('Error deleting message:', error);
    showNotification('Failed to delete message', 'error');
  }
}

/* =====================================================================
   RUN WHATSAPP / RUN TELEGRAM (placeholders)
   ===================================================================== */

async function runWhatsApp(){
  console.log("WhatsApp Process Started");
  await runPythonAction('run_whatsapp');
}

async function runTelegram(){
  console.log("Telegram Process Started");
  await runPythonAction('run_telegram');
}

/* =====================================================================
   NOTIFICATIONS (toast)
   ===================================================================== */

function showNotification(message, type){
  type = type || 'info';
  const container = document.getElementById('toastContainer');
  const toast = document.createElement('div');
  toast.className = `toast ${type}`;

  const iconMap = { success:'fa-circle-check', error:'fa-circle-exclamation', info:'fa-circle-info' };
  toast.innerHTML = `<i class="fa-solid ${iconMap[type] || iconMap.info}"></i><span>${escapeHtml(message)}</span>`;

  container.appendChild(toast);
  setTimeout(() => {
    toast.style.opacity = '0';
    toast.style.transform = 'translateX(30px)';
    toast.style.transition = 'all .25s ease';
    setTimeout(() => toast.remove(), 260);
  }, 2600);
}

/* =====================================================================
   GLOBAL: ESC key closes any open modal
   ===================================================================== */

document.addEventListener('keydown', (e) => {
  if(e.key !== 'Escape') return;
  closeImagePreview();
  closeTimesModal();
  closeUpdateTimeModal();
  closeSettingsModal();
  closeMessageModal();
});

/* =====================================================================
   Utility: basic escaping to avoid HTML injection from data fields
   ===================================================================== */

function escapeHtml(str){
  if(str === undefined || str === null) return '';
  return String(str)
    .replace(/&/g,'&amp;')
    .replace(/</g,'&lt;')
    .replace(/>/g,'&gt;');
}

function escapeAttr(str){
  if(str === undefined || str === null) return '';
  return String(str).replace(/'/g, "\\'");
}