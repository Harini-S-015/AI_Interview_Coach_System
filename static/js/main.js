document.addEventListener("DOMContentLoaded", () => {
  // Dismissible flash alerts
  document.querySelectorAll(".alert-close").forEach((btn) => {
    btn.addEventListener("click", () => {
      btn.closest(".alert")?.remove();
    });
  });

  // Tab switching (used in interview.html and results.html)
  document.querySelectorAll("[data-tab-target]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const target = btn.getAttribute("data-tab-target");
      const container = btn.closest(".tabs-root") || document;
      container.querySelectorAll(".tab-btn").forEach((b) => b.classList.remove("active"));
      container.querySelectorAll(".tab-panel").forEach((p) => p.classList.remove("active"));
      btn.classList.add("active");
      const panel = document.getElementById(target);
      if (panel) panel.classList.add("active");
    });
  });

  // Support Tab indentation inside coding editor
  const codeEditor = document.getElementById("coding-editor");
  if (codeEditor) {
    codeEditor.addEventListener("keydown", (e) => {
      if (e.key === "Tab") {
        e.preventDefault();
        const start = codeEditor.selectionStart;
        const end = codeEditor.selectionEnd;
        codeEditor.value =
          codeEditor.value.substring(0, start) + "    " + codeEditor.value.substring(end);
        codeEditor.selectionStart = codeEditor.selectionEnd = start + 4;
      }
    });
  }

  // Interview Arena logic
  initInterviewArena();
  initAptitudeArena();
  initCodingArena();
});

function escapeHtml(str) {
  if (str === null || str === undefined) return "";
  return String(str)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

function initInterviewArena() {
  const root = document.getElementById("mock-interview-app");
  if (!root || !window.INITIAL_INTERVIEW_QUESTIONS) return;

  let questions = window.INITIAL_INTERVIEW_QUESTIONS;
  let currentIndex = 0;
  let sessionId = null;

  const qTitle = document.getElementById("interview-question-text");
  const qMeta = document.getElementById("interview-question-meta");
  const qTips = document.getElementById("interview-question-tips");
  const answerInput = document.getElementById("interview-answer-input");
  const feedbackBox = document.getElementById("interview-feedback-box");
  const counterEl = document.getElementById("interview-counter");
  const loadBtn = document.getElementById("load-questions-btn");
  const submitBtn = document.getElementById("submit-answer-btn");
  const nextBtn = document.getElementById("next-question-btn");
  const voiceBtn = document.getElementById("voice-dictate-btn");

  function renderCurrentQuestion() {
    if (!questions.length) {
      qTitle.textContent = "No questions matched your filters. Try 'All' categories.";
      qMeta.innerHTML = "";
      qTips.textContent = "";
      counterEl.textContent = "0 / 0";
      return;
    }
    const q = questions[currentIndex];
    counterEl.textContent = `Question ${currentIndex + 1} of ${questions.length}`;
    qTitle.textContent = q.question;
    qMeta.innerHTML = `
      <span class="badge">${escapeHtml(q.category)}</span>
      <span class="badge">${escapeHtml(q.role)}</span>
      <span class="badge badge-warning">${escapeHtml(q.difficulty)}</span>
    `;
    qTips.textContent = q.tips ? `Coach Hint: ${q.tips}` : "";
    answerInput.value = "";
    feedbackBox.innerHTML = "";
  }

  renderCurrentQuestion();

  loadBtn?.addEventListener("click", async () => {
    const category = document.getElementById("filter-category").value;
    const role = document.getElementById("filter-role").value;
    const difficulty = document.getElementById("filter-difficulty").value;
    const params = new URLSearchParams({ category, role, difficulty, limit: "5", shuffle: "true" });

    loadBtn.disabled = true;
    try {
      const resp = await fetch(`/api/interview/questions?${params.toString()}`);
      const data = await resp.json();
      questions = data.questions || [];
      currentIndex = 0;
      sessionId = null;
      renderCurrentQuestion();
    } finally {
      loadBtn.disabled = false;
    }
  });

  nextBtn?.addEventListener("click", () => {
    if (!questions.length) return;
    currentIndex = (currentIndex + 1) % questions.length;
    renderCurrentQuestion();
  });

  submitBtn?.addEventListener("click", async () => {
    if (!questions.length) return;
    const q = questions[currentIndex];
    const answer = answerInput.value.trim();
    if (!answer) {
      feedbackBox.innerHTML = `<div class="alert alert-warning">Please type or dictate an answer before submitting.</div>`;
      return;
    }

    submitBtn.disabled = true;
    submitBtn.textContent = "Evaluating...";
    try {
      const resp = await fetch("/api/interview/evaluate", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          question_id: q.id,
          answer,
          session_id: sessionId,
          session_category: document.getElementById("filter-category").value,
          session_role: document.getElementById("filter-role").value,
        }),
      });
      const data = await resp.json();
      if (!resp.ok) {
        feedbackBox.innerHTML = `<div class="alert alert-danger">${escapeHtml(data.error || "Evaluation failed.")}</div>`;
        return;
      }

      sessionId = data.session_id;
      const ev = data.evaluation;
      const badgeClass =
        ev.overall_score >= 75 ? "badge-success" : ev.overall_score >= 50 ? "badge-warning" : "badge-danger";

      feedbackBox.innerHTML = `
        <div class="card" style="margin-top: 1rem; background: var(--bg-elevated);">
          <div class="card-header">
            <h3 class="card-title">AI Feedback & Score</h3>
            <div>
              <span class="badge ${badgeClass}">${ev.overall_score}/100 · ${escapeHtml(ev.grade)}</span>
              <span class="badge">Session Avg: ${data.session_average}%</span>
            </div>
          </div>
          <div class="grid-4" style="margin-bottom: 1rem;">
            <div><span class="stat-label">Relevance</span><div class="stat-value" style="font-size:1.25rem;">${ev.breakdown.relevance}%</div></div>
            <div><span class="stat-label">Keywords</span><div class="stat-value" style="font-size:1.25rem;">${ev.breakdown.keyword_coverage}%</div></div>
            <div><span class="stat-label">Clarity</span><div class="stat-value" style="font-size:1.25rem;">${ev.breakdown.clarity}%</div></div>
            <div><span class="stat-label">Structure</span><div class="stat-value" style="font-size:1.25rem;">${ev.breakdown.structure}%</div></div>
          </div>
          ${ev.strengths?.length ? `<p><strong>Strengths:</strong> ${escapeHtml(ev.strengths.join(" "))}</p>` : ""}
          ${ev.improvements?.length ? `<p><strong>To Improve:</strong> ${escapeHtml(ev.improvements.join(" "))}</p>` : ""}
          <details style="margin-top: 0.6rem;">
            <summary style="cursor:pointer; color: #67e8f9;">View Model Reference Answer</summary>
            <p class="muted" style="margin-top: 0.5rem;">${escapeHtml(ev.sample_answer)}</p>
          </details>
        </div>
      `;
    } finally {
      submitBtn.disabled = false;
      submitBtn.textContent = "Evaluate Answer";
    }
  });

  // Optional Web Speech API Dictation
  if (voiceBtn) {
    const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
    if (!SpeechRecognition) {
      voiceBtn.style.display = "none";
    } else {
      let listening = false;
      const recognition = new SpeechRecognition();
      recognition.continuous = true;
      recognition.interimResults = false;
      recognition.lang = "en-US";

      recognition.onresult = (event) => {
        const transcript = Array.from(event.results)
          .slice(event.resultIndex)
          .map((r) => r[0].transcript)
          .join(" ");
        answerInput.value = (answerInput.value + " " + transcript).trim();
      };
      recognition.onend = () => {
        listening = false;
        voiceBtn.textContent = "Voice Input";
      };

      voiceBtn.addEventListener("click", () => {
        if (listening) {
          recognition.stop();
        } else {
          listening = true;
          voiceBtn.textContent = "Stop Listening";
          recognition.start();
        }
      });
    }
  }
}

function initAptitudeArena() {
  const form = document.getElementById("aptitude-form");
  const filterSelect = document.getElementById("aptitude-category-filter");
  const listEl = document.getElementById("aptitude-questions-list");
  const resultBox = document.getElementById("aptitude-result-box");
  if (!form || !listEl || !window.INITIAL_APTITUDE_QUESTIONS) return;

  let currentQuestions = window.INITIAL_APTITUDE_QUESTIONS;

  function renderAptitude(items) {
    listEl.innerHTML = items
      .map(
        (q, idx) => `
      <div class="card" style="margin-bottom: 1rem; background: var(--bg-elevated);">
        <div class="card-header">
          <strong>Q${idx + 1}. ${escapeHtml(q.question)}</strong>
          <span class="badge">${escapeHtml(q.category)} · ${escapeHtml(q.difficulty)}</span>
        </div>
        <div>
          ${q.options
            .map(
              (opt, optIdx) => `
            <label class="option-label">
              <input type="radio" name="apt_${escapeHtml(q.id)}" value="${optIdx}" />
              <span>${escapeHtml(opt)}</span>
            </label>
          `
            )
            .join("")}
        </div>
      </div>
    `
      )
      .join("");
  }

  renderAptitude(currentQuestions);

  filterSelect?.addEventListener("change", async () => {
    const cat = filterSelect.value;
    const resp = await fetch(`/api/aptitude/questions?category=${encodeURIComponent(cat)}`);
    const data = await resp.json();
    currentQuestions = data.questions || [];
    resultBox.innerHTML = "";
    renderAptitude(currentQuestions);
  });

  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    const answers = {};
    currentQuestions.forEach((q) => {
      const checked = form.querySelector(`input[name="apt_${q.id}"]:checked`);
      if (checked) answers[q.id] = parseInt(checked.value, 10);
    });

    if (!Object.keys(answers).length) {
      resultBox.innerHTML = `<div class="alert alert-warning">Please answer at least one question before submitting.</div>`;
      return;
    }

    const resp = await fetch("/api/aptitude/submit", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ answers, category: filterSelect?.value || "all" }),
    });
    const data = await resp.json();
    if (!resp.ok) {
      resultBox.innerHTML = `<div class="alert alert-danger">${escapeHtml(data.error)}</div>`;
      return;
    }

    resultBox.innerHTML = `
      <div class="card" style="margin-top: 1.25rem; background: var(--bg-elevated);">
        <div class="card-header">
          <h3 class="card-title">Aptitude Score: ${data.score}%</h3>
          <span class="badge badge-success">${data.correct_count} / ${data.total_count} Correct</span>
        </div>
        ${data.results
          .map(
            (r, i) => `
          <div style="padding: 0.7rem 0; border-bottom: 1px solid var(--border);">
            <div style="display:flex; justify-content:space-between; gap:0.5rem;">
              <strong>Q${i + 1}. ${escapeHtml(r.question)}</strong>
              <span class="badge ${r.is_correct ? "badge-success" : "badge-danger"}">${r.is_correct ? "Correct" : "Incorrect"}</span>
            </div>
            <p class="muted" style="margin: 0.3rem 0;">
              Your answer: <strong>${escapeHtml(r.selected_text)}</strong> · Correct: <strong>${escapeHtml(r.correct_text)}</strong>
            </p>
            <p class="muted" style="margin: 0; font-size: 0.86rem;">${escapeHtml(r.explanation)}</p>
          </div>
        `
          )
          .join("")}
      </div>
    `;
  });
}

function initCodingArena() {
  const selectEl = document.getElementById("coding-challenge-select");
  const titleEl = document.getElementById("coding-title");
  const metaEl = document.getElementById("coding-meta");
  const descEl = document.getElementById("coding-description");
  const examplesEl = document.getElementById("coding-examples");
  const editorEl = document.getElementById("coding-editor");
  const runBtn = document.getElementById("run-code-btn");
  const resetBtn = document.getElementById("reset-code-btn");
  const outputEl = document.getElementById("coding-output-box");

  if (!selectEl || !window.INITIAL_CODING_CHALLENGES) return;
  const challenges = window.INITIAL_CODING_CHALLENGES;

  function loadChallenge(challengeId) {
    const c = challenges.find((item) => item.id === challengeId) || challenges[0];
    if (!c) return;
    titleEl.textContent = c.title;
    metaEl.innerHTML = `<span class="badge">${escapeHtml(c.topic)}</span> <span class="badge badge-warning">${escapeHtml(c.difficulty)}</span>`;
    descEl.textContent = c.description;
    examplesEl.innerHTML = (c.examples || []).map((ex) => `<li><code>${escapeHtml(ex)}</code></li>`).join("");
    editorEl.value = c.starter_code;
    outputEl.innerHTML = "";
  }

  loadChallenge(selectEl.value);
  selectEl.addEventListener("change", () => loadChallenge(selectEl.value));
  resetBtn?.addEventListener("click", () => loadChallenge(selectEl.value));

  runBtn?.addEventListener("click", async () => {
    runBtn.disabled = true;
    runBtn.textContent = "Running Tests...";
    try {
      const resp = await fetch("/api/coding/run", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          challenge_id: selectEl.value,
          code: editorEl.value,
        }),
      });
      const data = await resp.json();
      if (!resp.ok) {
        outputEl.innerHTML = `<div class="alert alert-danger">${escapeHtml(data.error)}</div>`;
        return;
      }

      const statusClass =
        data.status === "Accepted" ? "badge-success" : data.status === "Partial" ? "badge-warning" : "badge-danger";

      outputEl.innerHTML = `
        <div class="card" style="margin-top: 1rem; background: var(--bg-elevated);">
          <div class="card-header">
            <h3 class="card-title">Result: ${escapeHtml(data.status)}</h3>
            <div>
              <span class="badge ${statusClass}">${data.passed_count} / ${data.total_count} Passed (${data.score}%)</span>
              <span class="badge">${data.execution_ms} ms</span>
            </div>
          </div>
          ${data.error ? `<pre class="alert alert-danger" style="white-space:pre-wrap;">${escapeHtml(data.error)}</pre>` : ""}
          ${(data.test_results || [])
            .map(
              (tc) => `
            <div style="padding: 0.55rem 0; border-bottom: 1px solid var(--border); display:flex; justify-content:space-between; align-items:center; gap:0.5rem; flex-wrap:wrap;">
              <div>
                <strong>Test #${tc.index}</strong> ${tc.visible ? "" : "(Hidden)"}
                ${tc.visible ? `<span class="muted">Input: <code>${escapeHtml(JSON.stringify(tc.input))}</code> · Expected: <code>${escapeHtml(JSON.stringify(tc.expected))}</code> · Got: <code>${escapeHtml(JSON.stringify(tc.actual))}</code></span>` : ""}
                ${tc.error ? `<div style="color:#fca5a5; font-size:0.85rem;">${escapeHtml(tc.error)}</div>` : ""}
              </div>
              <span class="badge ${tc.passed ? "badge-success" : "badge-danger"}">${tc.passed ? "PASS" : "FAIL"}</span>
            </div>
          `
            )
            .join("")}
        </div>
      `;
    } finally {
      runBtn.disabled = false;
      runBtn.textContent = "Run & Evaluate";
    }
  });
}
