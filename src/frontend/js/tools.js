// ===== 왼쪽 편의성 기능 =====
// (api.js, attendance.js 가 먼저 로드되어 있어야 함)
// 1. 시드 초기화   : POST /demo/seed    (원본: python -m backend.scripts.seed_usaint)
// 2. 앵커 업로드   : POST /demo/anchors (원본: 파일 이름을 바꿔 photos/students/ 에 덮어쓰기)
// 임베딩 결과 표시 : POST /demo/embeddings 를 촬영할 때 camera.js 가 부르고, 결과 문구를 여기서 보여 준다
//                    (원본: python -m backend.scripts.compute_embeddings)

const seedBtn = document.getElementById('seedBtn');
const seedMsg = document.getElementById('seedMsg');
const anchorFile = document.getElementById('anchorFile');
const anchorStudent = document.getElementById('anchorStudent');
const anchorBtn = document.getElementById('anchorBtn');
const anchorMsg = document.getElementById('anchorMsg');
const embedMsg = document.getElementById('embedMsg');
const resetBtn = document.getElementById('resetBtn');

const EMBED_IDLE = '아직 계산하지 않았어요.';

/* ---------- 화면 전체 상태 ---------- */
let lectureId = null;    // 데모 회차. 시드 초기화 전에는 null
let shotCount = 0;       // 이 회차에서 찍은 사진 수
let busy = false;        // 촬영·초기화·업로드 중. 동시에 하나만 한다

function setMsg(el, text, kind = '') {
  el.textContent = text;
  el.classList.toggle('ok', kind === 'ok');
  el.classList.toggle('error', kind === 'error');
}

function updateButtons() {
  const ready = lectureId !== null && !busy;
  seedBtn.disabled = busy;
  anchorFile.disabled = !ready;
  anchorStudent.disabled = !ready;
  anchorBtn.disabled = !ready || !anchorFile.files.length || !anchorStudent.value;
  document.getElementById('shootBtn').disabled = !ready;
  resetBtn.hidden = !shotCount;            // 원본처럼 촬영한 뒤에만 보인다
  resetBtn.disabled = busy;
}

function setBusy(value) {
  busy = value;
  updateButtons();
}

// GET /demo → 회차·학생 목록, 이어서 출석부까지 다시 읽는다
async function refreshAll() {
  const demo = await api('/demo');
  lectureId = demo.lecture_id;
  anchorStudent.innerHTML = '<option value="">학생을 선택해 주세요</option>';
  for (const s of demo.students) {
    anchorStudent.add(new Option(`${s.name} (${s.student_id})${s.anchor ? ' · 사진 등록됨' : ''}`, s.student_id));
  }
  if (lectureId === null) {
    shotCount = 0;
    showNoLecture('왼쪽의 [시드 초기화]를 먼저 눌러 주세요.');
  } else {
    shotCount = await refreshAttendance(lectureId);
  }
  updateButtons();
}

/* ---------- 1. 시드 초기화 ---------- */
seedBtn.addEventListener('click', async () => {
  if (busy) return;
  if (lectureId !== null && !confirm(
    '시드를 초기화할까요?\n학생 8명의 사진이 모두 노이즈로 돌아가고, 올린 앵커 사진과 출결 기록·촬영 사진이 지워져요. 되돌릴 수 없어요.'
  )) return;
  setBusy(true);
  setMsg(seedMsg, '초기화하는 중…');
  try {
    const r = await api('/demo/seed', { method: 'POST' });
    setMsg(seedMsg, `시드 초기화가 완료되었습니다.\n강의실 ${r.rooms} · 과목 ${r.courses} · 학생 ${r.students} · 회차 ${r.lectures}`, 'ok');
    anchorFile.value = '';
    setMsg(anchorMsg, '');
    setMsg(embedMsg, EMBED_IDLE);
    await refreshAll();
    setMsg(shootInfo, '');
  } catch (e) {
    setMsg(seedMsg, e.message, 'error');
  } finally {
    setBusy(false);
  }
});

/* ---------- 2. 앵커 사진 업로드 ---------- */
anchorFile.addEventListener('change', () => { setMsg(anchorMsg, ''); updateButtons(); });
anchorStudent.addEventListener('change', () => { setMsg(anchorMsg, ''); updateButtons(); });

anchorBtn.addEventListener('click', async () => {
  if (busy || !anchorFile.files.length || !anchorStudent.value) return;
  const form = new FormData();
  form.append('student_id', anchorStudent.value);
  form.append('photo', anchorFile.files[0]);
  setBusy(true);
  setMsg(anchorMsg, '적용하는 중…');
  try {
    await api('/demo/anchors', { method: 'POST', form });
    setMsg(anchorMsg, '정상적으로 사진이 업로드 및 적용되었습니다.', 'ok');
    anchorFile.value = '';
    setMsg(embedMsg, EMBED_IDLE);       // 이전 결과는 바꾸기 전 사진의 것
    await refreshAll();
  } catch (e) {
    setMsg(anchorMsg, e.message, 'error');
  } finally {
    setBusy(false);
  }
});

/* ---------- 임베딩 결과 ---------- */
// 원본 명령의 출력과 같은 문구. 노이즈 학생의 실패는 정상이라 한 줄로만 알린다.
function showEmbedding(r) {
  const noise = r.failed.filter(f => f.noise).length;
  const bad = r.failed.filter(f => !f.noise);
  const lines = [`엔진: ${r.engine} (${r.dim}차원)`, `성공 ${r.ok} / 실패 ${r.failed.length}`];
  if (noise) lines.push(`실패 중 ${noise}명은 노이즈 사진이라 정상이에요.`);
  for (const f of bad) lines.push(`- ${f.student_id} ${f.name}: ${f.reason} → 앵커 사진 확인 필요`);
  setMsg(embedMsg, lines.join('\n'), bad.length ? 'error' : r.ok ? 'ok' : '');
}

/* ---------- 출결 초기화 (앵커 사진은 그대로) ---------- */
resetBtn.addEventListener('click', async () => {
  if (busy || !shotCount) return;
  if (!confirm('출결을 초기화할까요?\n모든 학생이 결석으로 돌아가고 촬영한 사진이 지워져요. 올린 앵커 사진은 그대로 남아요.')) return;
  setBusy(true);
  try {
    await api(`/lectures/${lectureId}/reset`, { method: 'POST' });
    await refreshAll();
    setMsg(shootInfo, '출결을 초기화했어요. 다시 촬영할 수 있어요.');
  } catch (e) {
    setMsg(shootInfo, `출결을 초기화할 수 없어요. ${e.message}`);
  } finally {
    setBusy(false);
  }
});
