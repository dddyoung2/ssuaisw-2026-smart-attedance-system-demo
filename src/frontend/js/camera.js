// ===== 카메라: 미리보기 + 촬영 =====
// (api.js, attendance.js, tools.js 가 먼저 로드되어 있어야 함)
//
// [촬영] 한 번 = 사진 한 장. 누른 순간의 화면을 원본 해상도로 잡아 두고
//   1) POST /demo/embeddings        학생 8명의 증명사진 임베딩 계산 (원본에서는 터미널 명령)
//   2) POST /lectures/{id}/photos   검출 → 정렬 → 인식 → 1:1 매칭 → 출결 기록 (원본과 같은 API)
//   3) 출석부와 박스 친 사진을 다시 그린다
// 한 번이라도 인식되면 출석이고, 다시 찍어도 결석으로 내려가지 않는다.
// 미리보기: 카메라가 켜져 있는 동안 프레임을 줄여 POST /preview → 탐지된 얼굴 박스를 영상 위에 그린다
//          (검출만, 출결 기록 없음. 촬영 사진을 처리하는 동안은 멈춘다)

/* ---------- 설정 ---------- */
const JPEG_QUALITY = 0.92;   // 얼굴 인식을 위해 높은 화질 (원본 해상도 유지)

// 카메라가 지원하는 가장 높은 해상도로 열기.
// ideal 은 "가능하면 이 값"이라는 뜻이라, 카메라가 지원하는 범위 안에서 가장 가까운 해상도가 선택된다
// (4K 를 지원하지 않는 카메라도 오류 없이 그 카메라의 최대 해상도로 열린다).
const VIDEO_CONSTRAINTS = {
  width: { ideal: 4096 },
  height: { ideal: 2160 },
};

// 실시간 얼굴 탐지 미리보기.
// 원본 해상도 검출은 CPU 에서 한 장에 약 20초라, 긴 변 960px 로 줄인 프레임으로 검출만 한다(약 0.5~1초).
// 줄인 화면이라 작은(먼) 얼굴은 박스가 안 나올 수 있다. 출석 판정은 capture() 가 원본 해상도로 따로 한다.
const PREVIEW_MAX_SIDE = 960;      // 서버 services/preview.py 와 같은 값
const PREVIEW_JPEG_QUALITY = 0.7;
const PREVIEW_GAP_MS = 100;        // 응답을 받고 다음 프레임을 보내기 전 쉬는 시간
const PREVIEW_IDLE_MS = 500;       // 카메라 준비 전·탭 숨김·출석 확인 중일 때 다시 확인하는 간격
const PREVIEW_RETRY_MS = 3000;     // 탐지 요청이 실패하면 이만큼 쉬고 다시 시도
const BOX_COLOR = '#4ADE80';

/* ---------- 요소 ---------- */
const video = document.getElementById('video');
const cameraMsg = document.getElementById('cameraMsg');
const shootBtn = document.getElementById('shootBtn');
const shootInfo = document.getElementById('shootInfo');
const canvas = document.getElementById('canvas');
const flash = document.getElementById('flash');
const overlay = document.getElementById('overlay');
const faceBadge = document.getElementById('faceBadge');
const previewCanvas = document.createElement('canvas');   // 미리보기용 축소 프레임 (화면에 안 붙임)

let previewGen = 0;       // 촬영할 때마다 +1. 그 전에 보낸 미리보기 응답은 버린다
let previewResult = null; // 마지막 미리보기 결과 {width, height, boxes}

/* ---------- 카메라 연결 ---------- */
async function startCamera() {
  cameraMsg.style.display = 'flex';
  cameraMsg.textContent = '카메라 연결 중…';
  try {
    if (video.srcObject) {
      video.srcObject.getTracks().forEach(t => t.stop());
    }
    const stream = await navigator.mediaDevices.getUserMedia({ video: VIDEO_CONSTRAINTS, audio: false });
    video.srcObject = stream;
    cameraMsg.style.display = 'none';
  } catch (err) {
    cameraMsg.textContent = '카메라를 연결할 수 없어요. 브라우저의 카메라 권한을 확인해 주세요.';
  }
}

/* ---------- 촬영 ---------- */
// 지금 화면을 카메라가 보내는 프레임 크기 그대로 잡는다 (축소하지 않음)
function captureFrame() {
  canvas.width = video.videoWidth;
  canvas.height = video.videoHeight;
  canvas.getContext('2d').drawImage(video, 0, 0, canvas.width, canvas.height);

  // 찰칵 효과
  flash.classList.remove('go');
  void flash.offsetWidth;
  flash.classList.add('go');
  return new Promise(resolve => canvas.toBlob(resolve, 'image/jpeg', JPEG_QUALITY));
}

// '2026-12-16 19:49 14' (년-월-일 시:분 초)
function dateTimeText(d) {
  const p = n => String(n).padStart(2, '0');
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())} ${p(d.getHours())}:${p(d.getMinutes())} ${p(d.getSeconds())}`;
}

async function shoot() {
  if (busy || lectureId === null) return;
  if (!video.videoWidth) {
    setMsg(shootInfo, '카메라가 준비되면 촬영할 수 있어요.');
    return;
  }
  setBusy(true);        // 처리하는 동안 미리보기를 멈춰 CPU 를 출결 판정에 쓴다
  previewGen++;
  clearPreview();
  try {
    const blob = await captureFrame();
    if (!blob) throw new Error('사진을 찍지 못했어요.');

    setMsg(shootInfo, '촬영 완료 · 임베딩 계산 중…');
    setMsg(embedMsg, '계산하는 중…');
    let embedding;
    try {
      embedding = await api('/demo/embeddings', { method: 'POST' });
    } catch (e) {
      setMsg(embedMsg, e.message, 'error');
      throw e;
    }
    showEmbedding(embedding);

    setMsg(shootInfo, '촬영 완료 · 얼굴 검출·인식 중…');
    const form = new FormData();
    form.append('photo', blob, 'capture.jpg');   // 파일명(확장자) 필수: 서버가 jpg/png 만 허용
    form.append('start_shot', 'true');           // 미인식 얼굴 크롭은 이 표시가 있는 사진에서만 저장된다
    const r = await api(`/lectures/${lectureId}/photos`, { method: 'POST', form });
    shotCount = await refreshAttendance(lectureId);
    setMsg(shootInfo, `얼굴 ${r.face_count}명 중 ${r.matched_count}명 인식` +
      (r.unmatched_count ? ` (미인식 ${r.unmatched_count}명)` : '') + ' · ' +
      `출석 ${r.summary.present} · 결석 ${r.summary.absent}` +
      (embedding.ok ? '' : ' · 앵커 사진을 올리면 인식할 수 있어요') +
      `\n완료 시각: ${dateTimeText(new Date())}`);   // 출석부까지 다시 그린 시점
  } catch (e) {
    setMsg(shootInfo, `실패: ${e.message}`);
  } finally {
    setBusy(false);
  }
}

shootBtn.addEventListener('click', shoot);

/* ---------- 실시간 얼굴 탐지 미리보기 ---------- */
const sleep = ms => new Promise(resolve => setTimeout(resolve, ms));

function clearPreview() {
  previewResult = null;
  faceBadge.textContent = '';
  drawBoxes();
}

// 박스 그리기. 영상은 object-fit: cover 로 화면을 꽉 채우며 잘려 보이므로 같은 변환을 적용한다.
function drawBoxes() {
  const dpr = window.devicePixelRatio || 1;
  const cw = overlay.clientWidth;
  const ch = overlay.clientHeight;
  const pw = Math.round(cw * dpr);
  const ph = Math.round(ch * dpr);
  if (overlay.width !== pw || overlay.height !== ph) {
    overlay.width = pw;
    overlay.height = ph;
  }
  const ctx = overlay.getContext('2d');
  ctx.setTransform(1, 0, 0, 1, 0, 0);
  ctx.clearRect(0, 0, pw, ph);

  const r = previewResult;
  const vw = video.videoWidth;
  const vh = video.videoHeight;
  if (!r || !vw || !r.width) return;
  const s = Math.max(cw / vw, ch / vh);   // 원본 프레임 → 화면 (cover)
  const ox = (cw - vw * s) / 2;
  const oy = (ch - vh * s) / 2;
  const k = (vw / r.width) * s;           // 미리보기 이미지 → 화면 (가로세로 비율은 원본과 같음)
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
  ctx.strokeStyle = BOX_COLOR;
  ctx.lineWidth = 2;
  for (const b of r.boxes) ctx.strokeRect(ox + b.x * k, oy + b.y * k, b.w * k, b.h * k);
}

// 현재 프레임을 긴 변 PREVIEW_MAX_SIDE 이하로 줄여 JPEG 로
function previewFrame() {
  const vw = video.videoWidth;
  const vh = video.videoHeight;
  const scale = Math.min(1, PREVIEW_MAX_SIDE / Math.max(vw, vh));
  const w = Math.round(vw * scale);
  const h = Math.round(vh * scale);
  if (previewCanvas.width !== w || previewCanvas.height !== h) {
    previewCanvas.width = w;
    previewCanvas.height = h;
  }
  previewCanvas.getContext('2d').drawImage(video, 0, 0, w, h);
  return new Promise(resolve => previewCanvas.toBlob(resolve, 'image/jpeg', PREVIEW_JPEG_QUALITY));
}

// 요청은 한 번에 하나만: 응답이 오면 다음 프레임을 보낸다 (갱신 간격 ≈ 서버 탐지 시간)
async function previewLoop() {
  for (;;) {
    if (!video.videoWidth || document.hidden || busy) {
      await sleep(PREVIEW_IDLE_MS);
      continue;
    }
    const gen = previewGen;
    let wait = PREVIEW_GAP_MS;
    try {
      const blob = await previewFrame();
      if (!blob) throw new Error('프레임 캡처 실패');
      const form = new FormData();
      form.append('photo', blob, 'frame.jpg');
      const r = await api('/preview', { method: 'POST', form });
      if (gen === previewGen && !busy) {   // 그사이 출석 사진을 찍었으면 버림
        previewResult = r;
        faceBadge.textContent = `탐지된 얼굴 ${r.boxes.length}개`;
        drawBoxes();
      }
    } catch (e) {
      if (gen === previewGen && !busy) {
        clearPreview();
        faceBadge.textContent = '얼굴 탐지 실패';
      }
      wait = PREVIEW_RETRY_MS;
    }
    await sleep(wait);
  }
}

window.addEventListener('resize', drawBoxes);

/* ---------- 시작 ---------- */
setMsg(embedMsg, EMBED_IDLE);
startCamera();
refreshAll().catch(e => showNoLecture(e.message, true));
previewLoop();
