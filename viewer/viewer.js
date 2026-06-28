// Viewer experience: loads share metadata, starts a tracked session, plays
// the video, and shows the post-video knowledge-check overlay.

const API_BASE = window.location.origin;

function qs(name) {
  return new URLSearchParams(window.location.search).get(name);
}

const els = {
  stage: document.getElementById("stage"),
  title: document.getElementById("title"),
  video: document.getElementById("video"),
  gate: document.getElementById("gate"),
  gateForm: document.getElementById("gate-form"),
  gateEmail: document.getElementById("gate-email"),
  quiz: document.getElementById("quiz"),
  quizBody: document.getElementById("quiz-body"),
  quizResult: document.getElementById("quiz-result"),
  error: document.getElementById("error"),
};

let state = { share: null, session: null, tracker: null };

async function getShare(token) {
  const res = await fetch(`${API_BASE}/v1/share/${token}`);
  if (!res.ok) throw new Error("Share link not found");
  return res.json();
}

async function begin(email) {
  const token = state.share.share_token;
  state.session = await window.SimiTracker.startSession({
    apiBase: API_BASE,
    shareToken: token,
    email,
  });

  els.gate.classList.add("hidden");
  els.title.textContent = state.share.title;
  els.video.src = state.share.video_url || "";
  els.video.classList.remove("hidden");

  const tracker = new window.SimiTracker({
    apiBase: API_BASE,
    video: els.video,
    sessionToken: state.session.session_token,
    enabled: state.session.tracking_enabled,
  });
  tracker.onComplete = onVideoComplete;
  tracker.attach();
  state.tracker = tracker;
  els.video.play().catch(() => {});
}

async function onVideoComplete() {
  if (!state.session.quiz_enabled) return;
  try {
    const res = await fetch(`${API_BASE}/v1/share/${state.share.share_token}/quiz`);
    if (!res.ok) return; // No published quiz; nothing to show.
    const quiz = await res.json();
    renderQuiz(quiz);
  } catch (e) {
    /* quiz is optional */
  }
}

function renderQuiz(quiz) {
  els.quizBody.innerHTML = "";
  els.quizResult.classList.add("hidden");
  quiz.questions.forEach((q, i) => {
    const card = document.createElement("div");
    card.className = "q-card";
    card.innerHTML = `<p class="q-prompt"><span>${i + 1}.</span> ${q.prompt}</p>`;
    const opts = document.createElement("div");
    opts.className = "q-options";
    q.options.forEach((opt, idx) => {
      const id = `${q.id}_${idx}`;
      const label = document.createElement("label");
      label.className = "q-option";
      label.innerHTML = `<input type="radio" name="${q.id}" value="${idx}" id="${id}"><span>${opt}</span>`;
      opts.appendChild(label);
    });
    card.appendChild(opts);
    els.quizBody.appendChild(card);
  });

  const submit = document.createElement("button");
  submit.className = "btn-primary";
  submit.textContent = "Submit answers";
  submit.onclick = () => submitQuiz(quiz);
  els.quizBody.appendChild(submit);

  els.quiz.classList.remove("hidden");
}

async function submitQuiz(quiz) {
  const answers = {};
  quiz.questions.forEach((q) => {
    const checked = document.querySelector(`input[name="${q.id}"]:checked`);
    if (checked) answers[q.id] = parseInt(checked.value, 10);
  });

  const res = await fetch(
    `${API_BASE}/v1/insights/sessions/${state.session.session_token}/quiz`,
    {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ answers }),
    }
  );
  const result = await res.json();

  // Mark correct/incorrect inline.
  quiz.questions.forEach((q) => {
    const correctIdx = result.correct[q.id];
    document
      .querySelectorAll(`input[name="${q.id}"]`)
      .forEach((input) => {
        const label = input.closest(".q-option");
        const idx = parseInt(input.value, 10);
        if (idx === correctIdx) label.classList.add("correct");
        else if (input.checked) label.classList.add("incorrect");
        input.disabled = true;
      });
  });

  const pct = Math.round(result.score * 100);
  els.quizResult.innerHTML = result.passed
    ? `<strong>You passed.</strong> Score: ${pct}%`
    : `<strong>Score: ${pct}%</strong> — review the highlighted answers above.`;
  els.quizResult.className = result.passed ? "result pass" : "result fail";
  els.quizResult.classList.remove("hidden");
}

async function main() {
  const token = qs("t");
  if (!token) {
    els.error.textContent = "Missing share token (?t=...)";
    els.error.classList.remove("hidden");
    return;
  }
  try {
    state.share = await getShare(token);
  } catch (e) {
    els.error.textContent = e.message;
    els.error.classList.remove("hidden");
    return;
  }

  els.title.textContent = state.share.title;
  if (state.share.email_gate) {
    els.gate.classList.remove("hidden");
    els.gateForm.addEventListener("submit", (e) => {
      e.preventDefault();
      begin(els.gateEmail.value.trim());
    });
  } else {
    begin(null);
  }
}

main();
