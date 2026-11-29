const state = {
  selectedCourseId: null,
  renderedCourseSignature: null,
  status: null,
  courses: [],
  mediaRecorder: null,
  recordingSceneId: null,
};

async function api(path, opts = {}) {
  const res = await fetch(path, {
    headers: { 'Content-Type': 'application/json' },
    ...opts,
  });
  const data = await res.json();
  if (!res.ok) throw new Error(data.error || `HTTP ${res.status}`);
  return data;
}

function escapeHtml(str) {
  return String(str ?? '')
    .replace(/&/g, '&amp;')
    .replace(/</g, '&lt;')
    .replace(/>/g, '&gt;');
}

function statusPillClass(status) {
  if (['published', 'idle', 'ready_for_ceo'].includes(status)) return status === 'ready_for_ceo' ? 'pill-warn' : 'pill-ok';
  if (['working', 'strategizing', 'tutoring', 'shooting', 'editing', 'uploading'].includes(status)) return 'pill-work';
  if (status === 'waiting_ceo' || status === 'interrupted') return 'pill-warn';
  if (status === 'failed' || status === 'error') return 'pill-err';
  return 'pill-muted';
}

function populateVoiceSelects(voices, selectedVoice) {
  const ids = ['voiceSelect', 'customVoiceSelect', 'settingsVoiceSelect'];
  const optionsHtml = (voices || []).map(v =>
    `<option value="${escapeHtml(v.id)}">${escapeHtml(v.label)}</option>`
  ).join('');
  for (const id of ids) {
    const el = document.getElementById(id);
    if (!el) continue;
    const prev = el.value;
    if (el.dataset.populated !== '1') {
      el.innerHTML = optionsHtml;
      el.dataset.populated = '1';
      el.value = selectedVoice || (voices[0]?.id || '');
    } else if (id === 'settingsVoiceSelect' && !document.activeElement?.closest('#settingsForm')) {
      el.value = selectedVoice || prev;
    }
  }
}

function renderSystemStatus(data) {
  state.status = data;
  const badges = document.getElementById('systemBadges');
  const llm = data.llm;
  const yt = data.youtube;
  const tts = data.tts;

  const llmBadge = llm.ollama_reachable
    ? `<span class="pill pill-ok">Ollama Online (${llm.installed_models.length} models)</span>`
    : `<span class="pill pill-warn">LLM: ${escapeHtml(llm.active_backend)} (Start Ollama for custom gen)</span>`;

  const ttsLabel = tts.edge_tts
    ? 'Neural Tenglish & EN Ready'
    : (tts.kokoro_onnx ? 'Kokoro Local' : 'Offline macOS TTS Ready');
  const ytBadge = yt.connected
    ? `<span class="pill pill-ok">YouTube Connected</span>`
    : `<span class="pill pill-muted">YouTube: Export Mode</span>`;

  badges.innerHTML = `${llmBadge}<span class="pill pill-ok">${ttsLabel}</span>${ytBadge}`;

  populateVoiceSelects(tts.voices || [], data.config.selected_voice);

  const desksGrid = document.getElementById('desksGrid');
  desksGrid.innerHTML = data.desks.map(d => `
    <div class="desk-card ${escapeHtml(d.status)}">
      <div class="desk-top">
        <div class="desk-name">${escapeHtml(d.avatar_emoji)} ${escapeHtml(d.employee_name)}</div>
        <span class="pill ${statusPillClass(d.status)}">${escapeHtml(d.status)}</span>
      </div>
      <div class="desk-role">${escapeHtml(d.role_title)}</div>
      <div class="desk-task">${escapeHtml(d.current_task)}</div>
      <div class="bar-track"><div class="bar-fill" style="width:${Number(d.progress_pct || 0)}%"></div></div>
      ${d.last_output ? `<div class="desk-output">✓ ${escapeHtml(d.last_output)}</div>` : ''}
    </div>
  `).join('');

  if (!document.activeElement?.closest('#settingsForm')) {
    document.getElementById('llmProvider').value = data.config.llm_provider;
    document.getElementById('ollamaUrl').value = data.config.ollama_base_url;
    document.getElementById('strategistModel').value = data.config.strategist_model;
    document.getElementById('tutorModel').value = data.config.tutor_model;
    document.getElementById('ttsProvider').value = data.config.tts_provider;
    const styleVal = data.config.presentation_style || 'telugu_tutor';
    const capVal = data.config.show_captions !== false;
    document.getElementById('settingsStyleSelect').value = styleVal;
    document.getElementById('settingsCaptionsCheck').checked = capVal;
    if (!state._formDefaultsApplied) {
      state._formDefaultsApplied = true;
      document.getElementById('aiStyleSelect').value = styleVal;
      document.getElementById('aiCaptionsCheck').checked = capVal;
      document.getElementById('customStyleSelect').value = styleVal;
      document.getElementById('customCaptionsCheck').checked = capVal;
    }
  }

  const ytBox = document.getElementById('youtubeBox');
  if (yt.connected) {
    ytBox.innerHTML = `<div><strong>✅ YouTube OAuth Connected</strong><div class="hint">${escapeHtml(yt.note)}</div></div>`;
  } else if (yt.client_secret_present) {
    ytBox.innerHTML = `
      <div><strong>🔑 client_secret.json detected</strong><div class="hint">${escapeHtml(yt.note)}</div></div>
      <button type="button" class="btn btn-primary" onclick="connectYouTube()">Connect YouTube Channel</button>
    `;
  } else {
    ytBox.innerHTML = `
      <div>
        <strong>📺 YouTube OAuth Setup (Optional for Direct Upload)</strong>
        <div class="hint">Put Google Cloud OAuth <code>client_secret.json</code> at <code>${escapeHtml(yt.client_secret_path)}</code>, or use Export Bundle offline.</div>
      </div>
    `;
  }
}

function renderCoursesList(courses) {
  state.courses = courses;
  const el = document.getElementById('coursesList');
  if (!courses.length) {
    el.innerHTML = `<div class="empty-state">No productions yet. Assign a course topic or paste your own content above!</div>`;
    state.renderedCourseSignature = null;
    return;
  }
  if (!state.selectedCourseId || !courses.some(c => c.course_id === state.selectedCourseId)) {
    state.selectedCourseId = courses[0].course_id;
  }
  el.innerHTML = courses.map(c => `
    <div class="course-item ${c.course_id === state.selectedCourseId ? 'active' : ''}" onclick="selectCourse('${c.course_id}')">
      <div>
        <div class="course-item-title">${escapeHtml(c.title)}</div>
        <div class="course-item-meta">${escapeHtml(c.language.toUpperCase())} • ${c.modules.length} modules • ${Number(c.total_duration_sec || 0).toFixed(1)}s • ${escapeHtml(c.voice_id || c.llm_backend_used || 'pending')}</div>
      </div>
      <div style="display:flex;gap:8px;align-items:center;">
        <span class="pill ${statusPillClass(c.status)}">${escapeHtml(c.status)}</span>
        <button class="btn btn-danger" onclick="event.stopPropagation(); deleteCourse('${c.course_id}')">✕</button>
      </div>
    </div>
  `).join('');

  const selected = courses.find(c => c.course_id === state.selectedCourseId);
  if (selected) {
    renderCourseDetail(selected);
  } else {
    state.renderedCourseSignature = null;
  }
}

function renderCourseDetail(course) {
  document.getElementById('selectedCourseStatus').textContent = course.status.toUpperCase();
  document.getElementById('selectedCourseStatus').className = `pill ${statusPillClass(course.status)}`;

  const sig = JSON.stringify([
    course.course_id,
    course.status,
    course.progress_pct,
    course.current_stage,
    course.final_video_path,
    course.youtube_video_id,
    course.updated_at,
  ]);
  if (state.renderedCourseSignature === sig) {
    return;
  }
  state.renderedCourseSignature = sig;

  const body = document.getElementById('courseDetailBody');
  const hasVideo = Boolean(course.final_video_path);
  const ver = encodeURIComponent(course.updated_at || '1');

  let topBannerHtml = '';
  if (course.status === 'failed' || course.status === 'interrupted') {
    topBannerHtml = `
      <div class="ceo-controls" style="background:rgba(248,113,113,0.08);border-color:rgba(248,113,113,0.35);">
        <span class="pill ${course.status === 'interrupted' ? 'pill-warn' : 'pill-err'}">${escapeHtml(course.status.toUpperCase())}: ${escapeHtml(course.error_message || 'Stopped')}</span>
        <button class="btn btn-primary" onclick="resumeCourse('${course.course_id}')">🔄 Resume Production</button>
      </div>
    `;
  }

  const mediaHtml = hasVideo ? `
    <div class="media-grid">
      <div>
        <div class="hint" style="margin-bottom:6px;">Master Course Video (1920x1080)</div>
        <video controls playsinline preload="auto" src="/media/${course.course_id}/master.mp4?v=${ver}"></video>
      </div>
      <div>
        <div class="hint" style="margin-bottom:6px;">Thumbnail (1280x720)</div>
        ${course.thumbnail_path ? `<img class="thumb-img" src="/media/${course.course_id}/thumbnail.png?v=${ver}" alt="Thumbnail" />` : ''}
        ${course.shorts_paths?.length ? `<div class="hint" style="margin:10px 0 6px;">9:16 Short Highlight</div><video class="short-video" controls playsinline preload="metadata" src="/media/${course.course_id}/short.mp4?v=${ver}"></video>` : ''}
      </div>
    </div>
    <div class="ceo-controls">
      <select id="privacySelect" style="background:#090e1b;color:#fff;padding:8px;border-radius:8px;border:1px solid var(--border);">
        <option value="private">Private (Recommended Review)</option>
        <option value="unlisted">Unlisted</option>
        <option value="public">Public</option>
      </select>
      <button class="btn btn-secondary" onclick="publishCourse('${course.course_id}', true)">📦 Package Export Bundle</button>
      <button class="btn btn-success" onclick="publishCourse('${course.course_id}', false)">🚀 Approve &amp; Upload to YouTube</button>
      <span id="publishMsg" class="hint">${course.youtube_video_id ? `Uploaded ID: ${escapeHtml(course.youtube_video_id)}` : ''}</span>
    </div>
  ` : (course.status === 'failed' || course.status === 'interrupted' ? '' : `<div class="pill pill-work" style="margin-bottom:12px;">AI Team currently producing: ${escapeHtml(course.current_stage)} (${course.progress_pct}%)</div>`);

  const chaptersHtml = course.chapters_text
    ? `<div><strong>YouTube Chapters</strong><pre class="chapters-pre">${escapeHtml(course.chapters_text)}</pre></div>`
    : '';

  const modulesHtml = course.modules.map(m => `
    <details class="module-card">
      <summary>Module ${m.module_index}: ${escapeHtml(m.title)} (${m.scenes.length} scenes • ${Number(m.duration_sec || 0).toFixed(1)}s)</summary>
      <div class="hint" style="margin-top:6px;">${escapeHtml(m.learning_objective)}</div>
      ${m.scenes.map(s => `
        <div class="scene-row">
          <div>
            <strong>${escapeHtml(s.scene_id)}</strong> — ${escapeHtml(s.title)}
            <span class="pill ${s.verification_passed ? 'pill-ok' : 'pill-muted'}">${s.code_content ? (s.verification_passed ? 'Sandbox Passed ✓' : 'Check Needed') : escapeHtml(s.visual_type)}</span>
            <span class="pill pill-muted">${Number(s.audio_duration_sec || 0).toFixed(1)}s • ${escapeHtml(s.tts_provider_used || 'pending')}</span>
          </div>
          <div style="margin-top:4px;color:#cbd5e1;">${escapeHtml(s.narration_script)}</div>
          ${s.code_content ? `<pre class="code-pre">${escapeHtml(s.code_content)}</pre>` : ''}
          ${s.verified_stdout ? `<pre class="code-pre" style="color:#6ee7b7;">$ ${escapeHtml(s.terminal_command || s.code_filename)}\n${escapeHtml(s.verified_stdout)}</pre>` : ''}

          <details style="margin-top:6px;">
            <summary style="font-size:0.78rem;color:var(--accent);cursor:pointer;">✏️ Edit Scene / Record or Upload Your Voice</summary>
            <div class="scene-editor">
              <label class="hint">Narration Script (Tenglish / English / Telugu):</label>
              <textarea id="edit_narr_${s.scene_id}" rows="3">${escapeHtml(s.narration_script)}</textarea>
              <label class="hint">Code Content (optional):</label>
              <textarea id="edit_code_${s.scene_id}" rows="5">${escapeHtml(s.code_content)}</textarea>
              <div class="scene-actions">
                <button type="button" class="btn btn-primary" onclick="saveAndRerenderScene('${course.course_id}', '${s.scene_id}')" style="padding:6px 12px;font-size:0.78rem;">💾 Save &amp; Re-render Scene</button>
                <button type="button" class="btn btn-secondary" id="recBtn_${s.scene_id}" onclick="toggleMicRecord('${course.course_id}', '${s.scene_id}')" style="padding:6px 12px;font-size:0.78rem;">🎙️ Record Mic Voiceover</button>
                <label class="btn btn-ghost" style="padding:6px 12px;font-size:0.78rem;">
                  📁 Upload Audio
                  <input type="file" accept="audio/*" style="display:none;" onchange="uploadVoiceFile('${course.course_id}', '${s.scene_id}', this)" />
                </label>
                <span class="hint" id="sceneMsg_${s.scene_id}"></span>
              </div>
            </div>
          </details>
        </div>
      `).join('')}
    </details>
  `).join('');

  body.innerHTML = `${topBannerHtml}${mediaHtml}${chaptersHtml}<div><strong>Curriculum, Live Code &amp; Scene Studio</strong><div style="margin-top:8px;">${modulesHtml}</div></div>`;
}

function renderLogsAndAnalytics(logsData, analyticsData) {
  const logsBox = document.getElementById('logsBox');
  const logs = (logsData.logs || []).slice(0, 30);
  logsBox.innerHTML = logs.length
    ? logs.map(l => `<div class="log-line"><span class="log-agent">[${escapeHtml(l.agent_id)}]</span><span>${escapeHtml(l.message)}</span></div>`).join('')
    : '<div class="hint">No office activity logs yet.</div>';

  const aBox = document.getElementById('analyticsBox');
  const snaps = analyticsData.snapshots || [];
  if (!snaps.length) {
    aBox.innerHTML = '<div class="hint">Vikram will display course quality audits &amp; YouTube analytics here once a production finishes.</div>';
    return;
  }
  const latest = snaps[0];
  const recs = (latest.insights?.recommendations || []).map(r => `<li>${escapeHtml(r)}</li>`).join('');
  aBox.innerHTML = `
    <div><strong>Latest Audit (${escapeHtml(latest.course_id)})</strong> • Source: ${escapeHtml(latest.insights?.source || 'audit')}</div>
    <ul style="padding-left:18px;margin-top:6px;">${recs}</ul>
  `;
}

async function refreshAll() {
  try {
    const [statusData, coursesData, logsData, analyticsData] = await Promise.all([
      api('/api/status'),
      api('/api/courses'),
      api('/api/logs'),
      api('/api/analytics'),
    ]);
    renderSystemStatus(statusData);
    renderCoursesList(coursesData.courses || []);
    renderLogsAndAnalytics(logsData, analyticsData);
  } catch (err) {
    console.error('Refresh error:', err);
  }
}

window.selectCourse = (id) => {
  state.selectedCourseId = id;
  state.renderedCourseSignature = null;
  renderCoursesList(state.courses);
};

window.deleteCourse = async (id) => {
  await api(`/api/courses/${id}`, { method: 'DELETE' });
  if (state.selectedCourseId === id) {
    state.selectedCourseId = null;
    state.renderedCourseSignature = null;
  }
  await refreshAll();
};

window.resumeCourse = async (id) => {
  await api(`/api/courses/${id}/resume`, { method: 'POST', body: '{}' });
  state.renderedCourseSignature = null;
  await refreshAll();
};

window.saveAndRerenderScene = async (courseId, sceneId) => {
  const msg = document.getElementById(`sceneMsg_${sceneId}`);
  const narr = document.getElementById(`edit_narr_${sceneId}`)?.value ?? '';
  const code = document.getElementById(`edit_code_${sceneId}`)?.value ?? '';
  if (msg) msg.textContent = 'Re-rendering scene (20fps typing + audio)...';
  try {
    await api(`/api/courses/${courseId}/scenes/${sceneId}/update`, {
      method: 'POST',
      body: JSON.stringify({ narration_script: narr, code_content: code }),
    });
    state.renderedCourseSignature = null;
    await refreshAll();
  } catch (err) {
    if (msg) msg.textContent = `Error: ${err.message}`;
  }
};

function blobToBase64(blob) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onloadend = () => resolve(String(reader.result || ''));
    reader.onerror = reject;
    reader.readAsDataURL(blob);
  });
}

window.uploadVoiceFile = async (courseId, sceneId, inputEl) => {
  const file = inputEl.files?.[0];
  if (!file) return;
  const msg = document.getElementById(`sceneMsg_${sceneId}`);
  if (msg) msg.textContent = 'Uploading & syncing your voiceover...';
  try {
    const b64 = await blobToBase64(file);
    await api(`/api/courses/${courseId}/scenes/${sceneId}/voiceover`, {
      method: 'POST',
      body: JSON.stringify({ filename: file.name, audio_base64: b64 }),
    });
    state.renderedCourseSignature = null;
    await refreshAll();
  } catch (err) {
    if (msg) msg.textContent = `Error: ${err.message}`;
  }
};

window.toggleMicRecord = async (courseId, sceneId) => {
  const btn = document.getElementById(`recBtn_${sceneId}`);
  const msg = document.getElementById(`sceneMsg_${sceneId}`);
  if (state.mediaRecorder && state.recordingSceneId === sceneId) {
    state.mediaRecorder.stop();
    return;
  }
  if (!navigator.mediaDevices?.getUserMedia) {
    if (msg) msg.textContent = 'Mic recording requires localhost/HTTPS browser permission.';
    return;
  }
  try {
    const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    const chunks = [];
    const rec = new MediaRecorder(stream);
    state.mediaRecorder = rec;
    state.recordingSceneId = sceneId;
    if (btn) btn.textContent = '⏹️ Stop & Apply Recording';
    if (msg) msg.textContent = 'Recording mic... speak clearly now!';

    rec.ondataavailable = (e) => { if (e.data.size > 0) chunks.push(e.data); };
    rec.onstop = async () => {
      stream.getTracks().forEach(t => t.stop());
      state.mediaRecorder = null;
      state.recordingSceneId = null;
      if (btn) btn.textContent = '🎙️ Record Mic Voiceover';
      if (msg) msg.textContent = 'Applying recording & re-rendering scene...';
      try {
        const blob = new Blob(chunks, { type: 'audio/webm' });
        const b64 = await blobToBase64(blob);
        await api(`/api/courses/${courseId}/scenes/${sceneId}/voiceover`, {
          method: 'POST',
          body: JSON.stringify({ filename: 'mic_recording.webm', audio_base64: b64 }),
        });
        state.renderedCourseSignature = null;
        await refreshAll();
      } catch (err) {
        if (msg) msg.textContent = `Error: ${err.message}`;
      }
    };
    rec.start();
  } catch (err) {
    if (msg) msg.textContent = `Mic error: ${err.message}`;
  }
};

window.publishCourse = async (id, dryRun) => {
  const privacy = document.getElementById('privacySelect')?.value || 'private';
  const msgEl = document.getElementById('publishMsg');
  if (msgEl) msgEl.textContent = 'Processing...';
  try {
    const { result } = await api(`/api/courses/${id}/publish`, {
      method: 'POST',
      body: JSON.stringify({ privacy, dry_run: dryRun }),
    });
    if (msgEl) {
      msgEl.textContent = result.youtube_video_id
        ? `Uploaded! Video ID: ${result.youtube_video_id}`
        : `Export packaged: ${result.export_dir}`;
    }
    state.renderedCourseSignature = null;
    await refreshAll();
  } catch (err) {
    if (msgEl) msgEl.textContent = `Error: ${err.message}`;
  }
};

window.connectYouTube = async () => {
  const res = await api('/api/youtube/oauth/start');
  window.open(res.auth_url, '_blank');
};

document.getElementById('tabBtnAi')?.addEventListener('click', () => {
  document.getElementById('tabBtnAi').classList.add('active');
  document.getElementById('tabBtnCustom').classList.remove('active');
  document.getElementById('panelAiCourse').style.display = 'block';
  document.getElementById('panelCustomCourse').style.display = 'none';
});

document.getElementById('tabBtnCustom')?.addEventListener('click', () => {
  document.getElementById('tabBtnCustom').classList.add('active');
  document.getElementById('tabBtnAi').classList.remove('active');
  document.getElementById('panelCustomCourse').style.display = 'block';
  document.getElementById('panelAiCourse').style.display = 'none';
});

document.getElementById('customFileInput')?.addEventListener('change', async (e) => {
  const file = e.target.files?.[0];
  if (!file) return;
  const text = await file.text();
  if (file.name.endsWith('.py')) {
    document.getElementById('customContentText').value = `## Module 1: ${file.name}\nIppudu manam ee Python script step by step chuddham mama.\n\n\`\`\`python\n${text}\n\`\`\``;
  } else if (file.name.endsWith('.js') || file.name.endsWith('.ts')) {
    document.getElementById('customContentText').value = `## Module 1: ${file.name}\nIppudu manam ee JavaScript code step by step chuddham mama.\n\n\`\`\`javascript\n${text}\n\`\`\``;
  } else {
    document.getElementById('customContentText').value = text;
  }
  if (!document.getElementById('customTopicInput').value.trim()) {
    document.getElementById('customTopicInput').value = file.name.replace(/\.[^.]+$/, '');
  }
});

document.getElementById('btnLoadSample')?.addEventListener('click', () => {
  document.getElementById('customTopicInput').value = 'Python Decorators in Tenglish';
  document.getElementById('customContentText').value = [
    '# Python Decorators Masterclass (Tenglish)',
    '',
    '## Module 1: Why Decorators?',
    '- Function ni modify cheyyakunda extra behavior add cheyyachu',
    '- Logging, timing, auth checks kosam super useful',
    'Ippudu manam Python decorators concept endhuku vadathamo simple diagram lo chuddham mama!',
    '',
    '## Module 2: Writing Your First Decorator',
    'Ippudu oka simple wrapper function rasi execution time ela measure cheyyalo live lo type chesthu chuddham.',
    '',
    '```python',
    'import functools',
    'import time',
    '',
    'def measure_time(fn):',
    '    @functools.wraps(fn)',
    '    def wrapper(*args, **kwargs):',
    '        start = time.perf_counter()',
    '        result = fn(*args, **kwargs)',
    '        ms = (time.perf_counter() - start) * 1000',
    '        print(f"{fn.__name__} took {ms:.2f} ms")',
    '        return result',
    '    return wrapper',
    '',
    '@measure_time',
    'def calc_squares(n):',
    '    return sum(i * i for i in range(1, n + 1))',
    '',
    'print("Total:", calc_squares(100))',
    '```',
  ].join('\n');
});

document.getElementById('btnSuggest').addEventListener('click', async () => {
  const row = document.getElementById('ideasRow');
  row.innerHTML = '<span class="hint">Priya is brainstorming trending topics...</span>';
  const data = await api('/api/suggestions');
  row.innerHTML = (data.ideas || []).map(idea => `
    <button type="button" class="idea-chip" onclick="document.getElementById('topicInput').value='${escapeHtml(idea.topic).replace(/'/g, "\\'")}'">
      ${escapeHtml(idea.topic)}
    </button>
  `).join('');
});

document.getElementById('topicInput')?.addEventListener('input', (e) => {
  const val = e.target.value || '';
  if (val.length > 180) {
    const firstSentence = val.split(/[.!?\n]/)[0].trim().slice(0, 75);
    document.getElementById('customTopicInput').value = firstSentence || 'My Lesson';
    document.getElementById('customContentText').value = val;
    e.target.value = '';
    document.getElementById('tabBtnCustom')?.click();
  }
});

document.getElementById('createCourseForm').addEventListener('submit', async (e) => {
  e.preventDefault();
  const topic = document.getElementById('topicInput').value.trim();
  if (!topic) return;
  const btn = document.getElementById('btnLaunch');
  btn.disabled = true;
  try {
    const { course } = await api('/api/courses', {
      method: 'POST',
      body: JSON.stringify({
        topic,
        language: document.getElementById('langSelect').value,
        voice_id: document.getElementById('voiceSelect').value,
        target_minutes: Number(document.getElementById('durationInput').value),
        module_count: Number(document.getElementById('modulesInput').value),
        compact_mode: document.getElementById('compactCheck').checked,
        presentation_style: document.getElementById('aiStyleSelect').value,
        show_captions: document.getElementById('aiCaptionsCheck').checked,
      }),
    });
    state.selectedCourseId = course.course_id;
    state.renderedCourseSignature = null;
    await refreshAll();
  } finally {
    btn.disabled = false;
  }
});

document.getElementById('customCourseForm')?.addEventListener('submit', async (e) => {
  e.preventDefault();
  const topic = document.getElementById('customTopicInput').value.trim();
  const raw_content = document.getElementById('customContentText').value.trim();
  if (!topic || !raw_content) return;
  const btn = document.getElementById('btnLaunchCustom');
  btn.disabled = true;
  try {
    const { course } = await api('/api/courses/custom', {
      method: 'POST',
      body: JSON.stringify({
        topic,
        raw_content,
        language: document.getElementById('customLangSelect').value,
        voice_id: document.getElementById('customVoiceSelect').value,
        adapt_with_ai: document.getElementById('adaptAiCheck').checked,
        presentation_style: document.getElementById('customStyleSelect').value,
        show_captions: document.getElementById('customCaptionsCheck').checked,
      }),
    });
    state.selectedCourseId = course.course_id;
    state.renderedCourseSignature = null;
    await refreshAll();
  } finally {
    btn.disabled = false;
  }
});

document.getElementById('settingsForm').addEventListener('submit', async (e) => {
  e.preventDefault();
  const data = await api('/api/settings', {
    method: 'POST',
    body: JSON.stringify({
      llm_provider: document.getElementById('llmProvider').value,
      ollama_base_url: document.getElementById('ollamaUrl').value.trim(),
      strategist_model: document.getElementById('strategistModel').value.trim(),
      tutor_model: document.getElementById('tutorModel').value.trim(),
      tts_provider: document.getElementById('ttsProvider').value,
      selected_voice: document.getElementById('settingsVoiceSelect').value,
      presentation_style: document.getElementById('settingsStyleSelect').value,
      show_captions: document.getElementById('settingsCaptionsCheck').checked,
    }),
  });
  renderSystemStatus(data);
});

document.getElementById('btnGuide')?.addEventListener('click', () => {
  const panel = document.getElementById('guidePanel');
  if (!panel) return;
  panel.style.display = panel.style.display === 'none' ? 'block' : 'none';
});

refreshAll();
setInterval(refreshAll, 2500);
