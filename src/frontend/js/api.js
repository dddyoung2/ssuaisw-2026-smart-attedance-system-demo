// ===== 공용: 백엔드 API 호출 =====

// 백엔드 주소
//  - 백엔드가 직접 서빙(/app/...)하면 → 같은 서버 (포트 상관없음)
//  - Live Server(5500) 등으로 열면    → 같은 호스트(127.0.0.1/localhost)의 8000번 포트
const API_BASE = location.pathname.startsWith('/app/')
  ? location.origin
  : `${location.protocol}//${location.hostname}:8000`;

// API 경로(/lectures/1/attendance 등)를 절대주소로
function apiUrl(path) {
  return API_BASE + path;
}

// fetch 래퍼: 실패하면 서버의 detail 메시지로 Error 를 던진다.
async function api(path, { method = 'GET', form } = {}) {
  const opts = { method };
  if (form) {
    opts.body = form;               // Content-Type 은 브라우저가 boundary 포함해 자동 설정
  }

  let res;
  try {
    res = await fetch(apiUrl(path), opts);
  } catch (e) {
    throw new Error('백엔드 서버에 연결할 수 없어요. 서버가 켜져 있는지 확인해 주세요.');
  }
  if (res.status === 204) return null;
  const data = await res.json().catch(() => null);
  if (!res.ok) {
    const detail = data && data.detail;
    const msg = typeof detail === 'string' ? detail
      : Array.isArray(detail) ? detail.map(d => d.msg).join(', ')
      : `요청 실패 (${res.status})`;
    throw new Error(msg);
  }
  return data;
}

// 서버 데이터를 innerHTML 에 넣을 때 사용
function escapeHtml(s) {
  return String(s ?? '').replace(/[&<>"']/g, c => ({
    '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;'
  }[c]));
}

// ===== 날짜·회차 표시 =====
const WEEKDAYS = ['일', '월', '화', '수', '목', '금', '토'];

// 'YYYY-MM-DD' → 로컬 날짜 (new Date('YYYY-MM-DD')는 UTC 로 해석돼 하루 밀릴 수 있음)
function parseISODate(s) {
  const [y, m, d] = s.split('-').map(Number);
  return new Date(y, m - 1, d);
}

// '2026-09-15' → '9/15 (화)'
function formatDate(iso) {
  const d = parseISODate(iso);
  return `${d.getMonth() + 1}/${d.getDate()} (${WEEKDAYS[d.getDay()]})`;
}

// 주차-차수, 예: 3-1
function weekLabel(l) {
  return `${l.week}-${l.session_no}`;
}

// 수업 정보 한 줄: '알고리즘 (2150163303) · 3-1 · 9/15 (화) · 21304'
function lectureLine(l) {
  return `${l.course_name} (${l.course_code}) · ${weekLabel(l)} · ${formatDate(l.date)} · ${l.room_no}`;
}
