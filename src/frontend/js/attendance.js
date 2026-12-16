// ===== 출결 현황 (메인 화면 아래쪽) =====
// (api.js 가 먼저 로드되어 있어야 함)
// GET /lectures/{id}/attendance → 학생 8명의 출석·결석
// GET /lectures/{id}/shots      → 얼굴에 박스를 친 촬영 사진. 가장 최근 한 장만 보여 준다
// GET /lectures/{id}/unmatched  → 그 사진에서 수강생과 매칭되지 않은 얼굴 크롭

const lectureInfo = document.getElementById('lectureInfo');
const studentList = document.getElementById('studentList');
const shotSection = document.getElementById('shotSection');
const shotLink = document.getElementById('shotLink');
const shotImg = document.getElementById('shotImg');
const unmatchedCnt = document.getElementById('unmatchedCnt');
const unmatchedList = document.getElementById('unmatchedList');

const STATUS_LABEL = { present: '출석', late: '지각', absent: '결석' };

function setSummary(s) {
  document.getElementById('total').textContent = s.total;
  document.getElementById('presentCnt').textContent = s.present;
  document.getElementById('absentCnt').textContent = s.absent;
}

function showNoLecture(msg, isError = false) {
  lectureInfo.textContent = msg;
  lectureInfo.classList.toggle('error', isError);
  studentList.innerHTML = '<tr><td colspan="4" class="empty-row">아직 출석부가 없어요.</td></tr>';
  setSummary({ total: 0, present: 0, absent: 0 });
  shotSection.hidden = true;
}

// 인식되지 않은 얼굴: 개수 대신 있음/없음 (있으면 빨간 표시, 없으면 회색)
function renderUnmatched(faces) {
  unmatchedCnt.textContent = faces.length ? '있음' : '없음';
  unmatchedCnt.classList.toggle('none', !faces.length);
  unmatchedList.innerHTML = faces.length
    ? `<div class="face-grid">${faces.map(f => `
        <a href="${escapeHtml(apiUrl(f.url))}" target="_blank" rel="noopener">
          <img src="${escapeHtml(apiUrl(f.url))}" alt="인식되지 않은 얼굴">
        </a>`).join('')}</div>`
    : '<p class="sub">이 사진에는 인식되지 않은 얼굴이 없어요.</p>';
}

// 출석부와 최근 촬영 사진을 다시 그린다. 반환: 지금까지 찍은 사진 수
async function refreshAttendance(lectureId) {
  const [data, shots, unmatched] = await Promise.all([
    api(`/lectures/${lectureId}/attendance`),
    api(`/lectures/${lectureId}/shots`),
    api(`/lectures/${lectureId}/unmatched`),
  ]);
  lectureInfo.textContent = lectureLine(data.lecture);
  lectureInfo.classList.remove('error');
  setSummary(data.summary);
  studentList.innerHTML = data.students.map((s, i) => `
    <tr>
      <td>${i + 1}</td>
      <td>${escapeHtml(s.student_id)}</td>
      <td>${escapeHtml(s.name)}</td>
      <td class="status">
        <span class="badge ${escapeHtml(s.status)}">${escapeHtml(STATUS_LABEL[s.status] || s.status)}</span>
      </td>
    </tr>`).join('');

  const last = shots.shots[shots.shots.length - 1];   // 촬영 순이라 마지막이 최근
  shotSection.hidden = !last;
  if (last) {
    shotLink.href = apiUrl(last.url);
    shotImg.src = apiUrl(last.url);
    // 이전 사진의 얼굴이 섞이지 않게, 지금 보여 주는 사진의 것만
    const shot = unmatched.shots.find(s => s.taken_at === last.taken_at);
    renderUnmatched(shot ? shot.faces : []);
  } else {
    shotLink.removeAttribute('href');
    shotImg.removeAttribute('src');
  }
  return shots.count;
}
