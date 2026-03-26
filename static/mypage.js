// ============================================================
// My Page - 전체 스크립트 (v3: 아코디언 테이블 + 동반자)
// ============================================================

// ---- 공통 유틸 ----

async function fetchJson(url, options = {}) {
  // API 호출 공통 함수
  const response = await fetch(url, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  if (!response.ok) {
    const text = await response.text();
    throw new Error(text || "요청 실패");
  }
  return response.json();
}

function escHtml(value) {
  // XSS 방지를 위해 HTML 특수문자를 이스케이프한다.
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;");
}

function appendCell(row, value) {
  // 테이블 셀 추가 헬퍼
  const td = document.createElement("td");
  td.textContent = value == null || value === "" ? "-" : String(value);
  row.appendChild(td);
}

// ---- 마크 아이콘 SVG 상수 ----
const MARK_ICONS = {
  visited: {
    active:   `<svg width="16" height="16" viewBox="0 0 24 24" fill="#eab308"><path d="M12 2l3.09 6.26L22 9.27l-5 4.87 1.18 6.88L12 17.77l-6.18 3.25L7 14.14 2 9.27l6.91-1.01L12 2z"/></svg>`,
    inactive: `<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="#eab308" stroke-width="2"><path d="M12 2l3.09 6.26L22 9.27l-5 4.87 1.18 6.88L12 17.77l-6.18 3.25L7 14.14 2 9.27l6.91-1.01L12 2z"/></svg>`,
    label: "⭐ 가본곳",
  },
  good: {
    active:   `<svg width="16" height="16" viewBox="0 0 24 24" fill="#ef4444"><path d="M20.84 4.61a5.5 5.5 0 0 0-7.78 0L12 5.67l-1.06-1.06a5.5 5.5 0 0 0-7.78 7.78l1.06 1.06L12 21.23l7.78-7.78 1.06-1.06a5.5 5.5 0 0 0 0-7.78z"/></svg>`,
    inactive: `<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="#ef4444" stroke-width="2"><path d="M20.84 4.61a5.5 5.5 0 0 0-7.78 0L12 5.67l-1.06-1.06a5.5 5.5 0 0 0-7.78 7.78l1.06 1.06L12 21.23l7.78-7.78 1.06-1.06a5.5 5.5 0 0 0 0-7.78z"/></svg>`,
    label: "❤️ Good",
  },
  bad: {
    active:   `<svg width="16" height="16" viewBox="0 0 24 24" fill="#3b82f6" stroke="#3b82f6" stroke-width="1"><path d="M20.84 4.61a5.5 5.5 0 0 0-7.78 0L12 5.67l-1.06-1.06a5.5 5.5 0 0 0-7.78 7.78l1.06 1.06L12 21.23l7.78-7.78 1.06-1.06a5.5 5.5 0 0 0 0-7.78z"/><polyline points="12,7 10,13 14,13 12,18" stroke="white" stroke-width="1.5" fill="none" stroke-linejoin="round"/></svg>`,
    inactive: `<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="#3b82f6" stroke-width="2"><path d="M20.84 4.61a5.5 5.5 0 0 0-7.78 0L12 5.67l-1.06-1.06a5.5 5.5 0 0 0-7.78 7.78l1.06 1.06L12 21.23l7.78-7.78 1.06-1.06a5.5 5.5 0 0 0 0-7.78z"/><polyline points="12,7 10,13 14,13 12,18" stroke="#3b82f6" stroke-width="1.5" fill="none" stroke-linejoin="round"/></svg>`,
    label: "💙 Bad",
  },
};

// 플로팅 툴팁 (body에 직접 추가하여 overflow 제한 회피)
const mpTooltip = document.createElement("div");
mpTooltip.className = "mark-tooltip-floating";
document.body.appendChild(mpTooltip);

function attachMarkTooltip(btn) {
  // 마우스 오버 시 플로팅 툴팁을 표시한다.
  const text = MARK_ICONS[btn.dataset.type]?.label || "";
  btn.addEventListener("mouseenter", () => {
    mpTooltip.textContent = text;
    const r = btn.getBoundingClientRect();
    mpTooltip.style.left = `${r.left + r.width / 2}px`;
    mpTooltip.style.top  = `${r.top - 32}px`;
    mpTooltip.classList.add("visible");
  });
  btn.addEventListener("mouseleave", () => mpTooltip.classList.remove("visible"));
}

function applyGoodBadExclusiveState(marks, buttonWrap) {
  // good/bad 버튼은 동시에 선택할 수 없도록 비활성 상태를 갱신한다.
  if (!buttonWrap) return;
  const goodBtn = buttonWrap.querySelector('.mark-btn[data-type="good"]');
  const badBtn = buttonWrap.querySelector('.mark-btn[data-type="bad"]');
  if (!goodBtn || !badBtn) return;

  const goodActive = !!marks.good;
  const badActive = !!marks.bad;

  goodBtn.disabled = badActive && !goodActive;
  badBtn.disabled = goodActive && !badActive;
}

// ============================================================
// ① 내 방문 기록 아코디언 테이블 (visited 마크 기준)
// ============================================================

const visitedCoursesTableBody = document.getElementById("visitedCoursesTableBody");
const visitedCoursesEmpty     = document.getElementById("visitedCoursesEmpty");
const visitedSelectAll        = document.getElementById("visitedSelectAll");
const deleteSelectedVisitedBtn = document.getElementById("deleteSelectedVisitedBtn");

let visitedCoursesData = [];
const selectedVisitedCourseIds = new Set();
const COLS = 12; // 테이블 총 컬럼 수 (colspan용)

function updateVisitedToolbarState() {
  // 선택된 행 수에 따라 전체선택/버튼 상태를 갱신한다.
  if (!visitedSelectAll || !deleteSelectedVisitedBtn) return;
  const total = visitedCoursesData.length;
  const selected = selectedVisitedCourseIds.size;
  visitedSelectAll.checked = total > 0 && selected === total;
  visitedSelectAll.indeterminate = selected > 0 && selected < total;
  deleteSelectedVisitedBtn.disabled = selected === 0;
  deleteSelectedVisitedBtn.textContent = selected > 0 ? `선택 삭제 (${selected})` : "선택 삭제";
}

async function loadVisitedCourses() {
  // visited 마크된 골프장 목록 및 방문기록을 불러온다.
  visitedCoursesData = await fetchJson("/api/visited-courses");
  renderVisitedCoursesTable();
}

function renderVisitedCoursesTable() {
  // 전체 테이블을 다시 렌더링한다.
  visitedCoursesTableBody.replaceChildren();
  const validCourseIds = new Set(visitedCoursesData.map((c) => c.id));
  [...selectedVisitedCourseIds].forEach((id) => {
    if (!validCourseIds.has(id)) selectedVisitedCourseIds.delete(id);
  });

  if (visitedCoursesData.length === 0) {
    visitedCoursesEmpty.style.display = "";
    updateVisitedToolbarState();
    return;
  }
  visitedCoursesEmpty.style.display = "none";

  visitedCoursesData.forEach((course) => {
    const mainTr   = buildCourseMainRow(course);
    const detailTr = buildCourseDetailRow(course);
    visitedCoursesTableBody.appendChild(mainTr);
    visitedCoursesTableBody.appendChild(detailTr);

    // 메인 행 클릭 시 상세 행 아코디언 토글
    mainTr.addEventListener("click", () => {
      const isOpen = !detailTr.classList.contains("vc-detail-hidden");

      // 모든 상세 행 닫기
      visitedCoursesTableBody.querySelectorAll(".vc-detail-row").forEach((el) => {
        el.classList.add("vc-detail-hidden");
      });
      visitedCoursesTableBody.querySelectorAll(".vc-main-row.expanded").forEach((el) => {
        el.classList.remove("expanded");
      });

      // 이미 열려 있었으면 닫힌 상태 유지, 닫혀 있었으면 열기
      if (!isOpen) {
        detailTr.classList.remove("vc-detail-hidden");
        mainTr.classList.add("expanded");
      }
    });
  });

  updateVisitedToolbarState();
}

async function deleteVisitedCoursesByIds(courseIds) {
  // 선택된 골프장들의 visited 마크와 방문기록을 일괄 삭제한다.
  if (!Array.isArray(courseIds) || courseIds.length === 0) return;
  await fetchJson("/api/visited-courses", {
    method: "DELETE",
    body: JSON.stringify({ course_ids: courseIds }),
  });
}

function buildCourseMainRow(course) {
  // 골프장 정보 메인 행 DOM을 생성한다.
  const tr = document.createElement("tr");
  tr.className = "vc-main-row";
  tr.dataset.courseId = String(course.id);

  // 컬럼 1: 선택 체크박스 (가장 왼쪽 고정)
  const checked = selectedVisitedCourseIds.has(course.id);
  const tdSelect = document.createElement("td");
  tdSelect.className = "vc-td-select";
  const checkbox = document.createElement("input");
  checkbox.type = "checkbox";
  checkbox.className = "vc-course-select";
  checkbox.dataset.courseId = course.id;
  checkbox.checked = checked;
  tdSelect.appendChild(checkbox);
  const rowCheck = checkbox;
  rowCheck?.addEventListener("click", (e) => {
    e.stopPropagation();
  });
  rowCheck?.addEventListener("change", (e) => {
    e.stopPropagation();
    if (rowCheck.checked) {
      selectedVisitedCourseIds.add(course.id);
    } else {
      selectedVisitedCourseIds.delete(course.id);
    }
    updateVisitedToolbarState();
  });

  tr.appendChild(tdSelect);

  // 컬럼 2: 골프장명 + 펼치기 아이콘
  const tdName = document.createElement("td");
  tdName.className = "vc-td-name";
  tdName.innerHTML = `<span class="vc-expand-icon">&#9654;</span> ${escHtml(course.name)}`;
  tr.appendChild(tdName);

  // 컬럼 2: 마크 버튼 3개 (⭐ ❤️ 💙) — mark-btns div로 감싸 가로 flex 나열
  const tdMark = document.createElement("td");
  tdMark.className = "vc-td-mark";
  const markWrap = document.createElement("div");
  markWrap.className = "mark-btns"; // flex row gap 스타일 적용
  const marks = course.marks || {};
  ["visited", "good", "bad"].forEach((type) => {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = `mark-btn${marks[type] ? " active" : ""}`;
    btn.dataset.type = type;
    btn.innerHTML = marks[type] ? MARK_ICONS[type].active : MARK_ICONS[type].inactive;
    attachMarkTooltip(btn);
    btn.addEventListener("click", async (e) => {
      e.stopPropagation(); // 행 클릭 이벤트 전파 차단
      if (btn.disabled) return;
      mpTooltip.classList.remove("visible");
      try {
        const response = await fetch("/api/marks", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ course_id: course.id, mark_type: type }),
        });
        const res = await response.json().catch(() => ({}));
        if (!response.ok) {
          alert(res.error || "마크 저장에 실패했습니다.");
          return;
        }

        marks[type] = res.active;
        btn.innerHTML = res.active ? MARK_ICONS[type].active : MARK_ICONS[type].inactive;
        btn.classList.toggle("active", res.active);
        applyGoodBadExclusiveState(marks, markWrap);

        // ⭐ 별표 해제 시: 행을 테이블에서 제거
        if (type === "visited" && !res.active) {
          const detailTr = tr.nextElementSibling;
          tr.remove();
          if (detailTr?.classList.contains("vc-detail-row")) detailTr.remove();
          visitedCoursesData = visitedCoursesData.filter((c) => c.id !== course.id);
          if (visitedCoursesData.length === 0) visitedCoursesEmpty.style.display = "";
        }
        loadMarks(); // 즐겨찾기 테이블 갱신
      } catch (err) {
        console.error("마크 저장 실패:", err);
      }
    });
    markWrap.appendChild(btn);
  });
  applyGoodBadExclusiveState(marks, markWrap);
  tdMark.appendChild(markWrap);
  tr.appendChild(tdMark);

  // 컬럼 3~10: 골프장 상세 정보
  const weekdayPriceMonth = course.price_year_month ? ` (기준 ${course.price_year_month})` : "";
  const weekdayPrice = course.weekday_price
    ? `${Number(course.weekday_price).toLocaleString()}원${weekdayPriceMonth}`
    : "-";
  const area = course.total_area_sqm
    ? `${Number(String(course.total_area_sqm).replace(/,/g, "")).toLocaleString()}㎡`
    : "-";

  [
    course.rating ?? "-",
    `${course.distance_km}km`,
    course.course_type || "-",
    course.hole_count ?? "-",
    course.detail_type || "-",
    weekdayPrice,
    course.address || "-",
    area,
  ].forEach((val) => {
    const td = document.createElement("td");
    td.textContent = String(val);
    tr.appendChild(td);
  });

  const tdDelete = document.createElement("td");
  const rowDeleteBtn = document.createElement("button");
  rowDeleteBtn.type = "button";
  rowDeleteBtn.className = "btn vc-row-delete-btn";
  rowDeleteBtn.textContent = "삭제";
  rowDeleteBtn.addEventListener("click", async (e) => {
    e.stopPropagation();
    if (!confirm("이 골프장의 방문 기록을 삭제할까요?")) return;
    try {
      await deleteVisitedCoursesByIds([course.id]);
      selectedVisitedCourseIds.delete(course.id);
      visitedCoursesData = visitedCoursesData.filter((c) => c.id !== course.id);
      renderVisitedCoursesTable();
      if (marksTableBody) await loadMarks();
    } catch (err) {
      alert(`삭제 실패: ${err.message}`);
    }
  });
  tdDelete.appendChild(rowDeleteBtn);
  tr.appendChild(tdDelete);

  return tr;
}

function buildCourseDetailRow(course) {
  // 클릭 시 펼쳐지는 상세 행 DOM을 생성한다.
  const tr = document.createElement("tr");
  tr.className = "vc-detail-row vc-detail-hidden";

  const td = document.createElement("td");
  td.colSpan = COLS;
  td.className = "vc-detail-td";

  // 방문기록 목록 테이블
  const visitWrap = buildVisitTable(course);
  td.appendChild(visitWrap);

  // 섹션 구분선
  const sectionDivider = document.createElement("div");
  sectionDivider.className = "vc-section-divider";
  td.appendChild(sectionDivider);

  // 방문기록 추가 폼
  const addForm = buildAddForm(course, visitWrap);
  td.appendChild(addForm);

  tr.appendChild(td);
  return tr;
}

function buildVisitTable(course) {
  // 기존 방문기록 목록 테이블을 생성한다.
  const wrap = document.createElement("div");
  wrap.className = "vc-visit-wrap";

  const label = document.createElement("div");
  label.className = "vc-detail-label";
  label.textContent = "방문 기록";
  wrap.appendChild(label);

  const tbl = document.createElement("table");
  tbl.className = "vc-visit-table";
  tbl.innerHTML = `
    <thead>
      <tr>
        <th>방문일</th>
        <th>스코어</th>
        <th>동반자</th>
        <th>메모</th>
        <th>작업</th>
      </tr>
    </thead>
  `;

  const tbody = document.createElement("tbody");
  tbody.className = "vc-visit-tbody";
  renderVisitRows(tbody, course.visits || [], course.id);
  tbl.appendChild(tbody);
  wrap.appendChild(tbl);
  return wrap;
}

function renderVisitRows(tbody, visits, courseId) {
  // 방문기록 행 목록을 tbody에 렌더링한다.
  tbody.replaceChildren();
  if (visits.length === 0) {
    const tr = document.createElement("tr");
    const td = document.createElement("td");
    td.colSpan = 5;
    td.textContent = "방문 기록 없음";
    td.style.cssText = "color:#94a3b8;text-align:center;font-style:italic;padding:8px;";
    tr.appendChild(td);
    tbody.appendChild(tr);
    return;
  }
  visits.forEach((v) => {
    const tr = document.createElement("tr");
    // 조회 + 수정을 동시에 하기 위해 행을 항상 입력폼 형태로 렌더링한다.
    const original = {
      visited_date: v.visited_date || "",
      score: v.score == null ? "" : String(v.score),
      companion: v.companion || "",
      memo: v.memo || "",
    };

    const dateInput = mkInput("date", "vc-input", "", { value: original.visited_date });
    const scoreInput = mkInput("number", "vc-input", "스코어", {
      min: "0",
      max: "300",
      value: original.score,
    });
    const companionInput = mkInput("text", "vc-input vc-input-w", "동반자 (선택)", {
      value: original.companion,
    });
    const memoInput = mkInput("text", "vc-input vc-input-w", "메모 (선택)", {
      value: original.memo,
    });

    const tdDate = document.createElement("td");
    tdDate.appendChild(dateInput);
    const tdScore = document.createElement("td");
    tdScore.appendChild(scoreInput);
    const tdCompanion = document.createElement("td");
    tdCompanion.appendChild(companionInput);
    const tdMemo = document.createElement("td");
    tdMemo.appendChild(memoInput);

    const tdAction = document.createElement("td");
    tdAction.className = "vc-visit-actions";

    const saveBtn = document.createElement("button");
    saveBtn.type = "button";
    saveBtn.className = "btn vc-add-btn";
    saveBtn.textContent = "저장";
    saveBtn.style.cssText = "padding:2px 8px;font-size:12px;min-width:0;";

    const deleteBtn = document.createElement("button");
    deleteBtn.type = "button";
    deleteBtn.className = "mark-btn vc-visit-delete-btn";
    deleteBtn.textContent = "삭제";

    saveBtn.addEventListener("click", async (e) => {
      e.stopPropagation();
      if (!dateInput.value) {
        alert("방문일을 입력해주세요.");
        return;
      }

      try {
        await fetchJson(`/api/visited/${v.id}`, {
          method: "PUT",
          body: JSON.stringify({
            user_name: v.user_name || "나",
            course_id: courseId,
            visited_date: dateInput.value,
            score: scoreInput.value ? Number(scoreInput.value) : null,
            companion: companionInput.value || "",
            memo: memoInput.value || "",
          }),
        });

        // 저장 성공 시 로컬 원본값/행 데이터 갱신
        original.visited_date = dateInput.value;
        original.score = scoreInput.value ? String(Number(scoreInput.value)) : "";
        original.companion = companionInput.value || "";
        original.memo = memoInput.value || "";

        v.visited_date = original.visited_date;
        v.score = original.score ? Number(original.score) : null;
        v.companion = original.companion;
        v.memo = original.memo;
      } catch (err) {
        alert(`수정 실패: ${err.message}`);
      }
    });

    deleteBtn.addEventListener("click", async (e) => {
      e.stopPropagation();
      if (!confirm("이 방문 기록을 삭제할까요?")) return;
      try {
        await fetchJson(`/api/visited/${v.id}`, {
          method: "DELETE",
        });

        // 로컬 목록에서도 제거 후 테이블 갱신
        const idx = visits.findIndex((row) => row.id === v.id);
        if (idx >= 0) visits.splice(idx, 1);
        renderVisitRows(tbody, visits, courseId);
      } catch (err) {
        alert(`삭제 실패: ${err.message}`);
      }
    });

    tdAction.appendChild(saveBtn);
    tdAction.appendChild(deleteBtn);

    tr.appendChild(tdDate);
    tr.appendChild(tdScore);
    tr.appendChild(tdCompanion);
    tr.appendChild(tdMemo);
    tr.appendChild(tdAction);
    tbody.appendChild(tr);
  });
}

function buildAddForm(course, visitWrap) {
  // 방문기록 인라인 추가 폼을 생성한다.
  const wrap = document.createElement("div");
  wrap.className = "vc-add-wrap";

  const label = document.createElement("div");
  label.className = "vc-detail-label";
  label.textContent = "방문 기록 추가";
  wrap.appendChild(label);

  const form = document.createElement("div");
  form.className = "vc-add-form";

  // 날짜 (필수), 스코어·동반자·메모 (선택 — null 허용)
  const dateInput      = mkInput("date",   "vc-input",            "",              { value: new Date().toISOString().slice(0, 10) });
  const scoreInput     = mkInput("number", "vc-input",            "스코어",         { min: "50", max: "200" });
  const companionInput = mkInput("text",   "vc-input vc-input-w", "동반자 (선택)");
  const memoInput      = mkInput("text",   "vc-input vc-input-w", "메모 (선택)");

  const addBtn = document.createElement("button");
  addBtn.type = "button";
  addBtn.className = "btn vc-add-btn";
  addBtn.textContent = "추가";

  addBtn.addEventListener("click", async () => {
    if (!dateInput.value) { alert("방문일을 입력해주세요."); return; }
    try {
      await fetchJson("/api/visited", {
        method: "POST",
        body: JSON.stringify({
          user_name:    "나",
          course_id:    course.id,
          visited_date: dateInput.value,
          score:        scoreInput.value ? Number(scoreInput.value) : null,
          companion:    companionInput.value || "",
          memo:         memoInput.value || "",
        }),
      });

      // 해당 골프장 방문기록만 서버에서 새로고침
      const fresh = await fetchJson("/api/visited-courses");
      const freshCourse = fresh.find((c) => c.id === course.id);
      if (freshCourse) {
        course.visits = freshCourse.visits;
        const tbody = visitWrap.querySelector(".vc-visit-tbody");
        if (tbody) renderVisitRows(tbody, course.visits, course.id);
      }

      // 입력 초기화
      scoreInput.value     = "";
      companionInput.value = "";
      memoInput.value      = "";
    } catch (err) {
      alert(`저장 실패: ${err.message}`);
    }
  });

  [dateInput, scoreInput, companionInput, memoInput, addBtn].forEach((el) => form.appendChild(el));
  wrap.appendChild(form);
  return wrap;
}

function mkInput(type, className, placeholder, attrs = {}) {
  // input 엘리먼트 생성 헬퍼
  const input = document.createElement("input");
  input.type = type;
  input.className = className;
  if (placeholder) input.placeholder = placeholder;
  Object.entries(attrs).forEach(([k, v]) => { input[k] = v; });
  return input;
}

// ============================================================
// ② 즐겨찾기 테이블 (전체 마크 목록 필터 테이블)
// ============================================================

const marksTableBody  = document.getElementById("marksTableBody");
let allMarks          = [];
let currentMarkFilter = "all";

const MARK_LABELS = {
  visited: "⭐ 가본곳",
  good:    "❤️ Good",
  bad:     "💙 Bad",
};

async function loadMarks() {
  // 전체 마크 목록을 불러와 즐겨찾기 테이블을 갱신한다.
  if (!marksTableBody) return;
  allMarks = await fetchJson("/api/marks/detail");
  renderMarksTable(currentMarkFilter);
}

function renderMarksTable(filter) {
  // 골프장 Key로 그룹핑하여 골프장명 먼저, 마크 아이콘만 가로 나열한다.
  if (!marksTableBody) return;
  marksTableBody.innerHTML = "";
  const filtered = filter === "all" ? allMarks : allMarks.filter((m) => m.mark_type === filter);
  if (filtered.length === 0) {
    const tr = document.createElement("tr");
    const td = document.createElement("td");
    td.colSpan = 2;
    td.textContent = "등록된 항목이 없습니다.";
    td.style.cssText = "text-align:center;color:#94a3b8;padding:16px;";
    tr.appendChild(td);
    marksTableBody.appendChild(tr);
    return;
  }

  // 동일 골프장에 여러 마크가 있을 수 있으므로 course_name 기준으로 그룹핑한다.
  const grouped = {};
  filtered.forEach((row) => {
    if (!grouped[row.course_name]) {
      grouped[row.course_name] = { course_name: row.course_name, mark_types: [] };
    }
    if (!grouped[row.course_name].mark_types.includes(row.mark_type)) {
      grouped[row.course_name].mark_types.push(row.mark_type);
    }
  });

  Object.values(grouped).forEach((group) => {
    const tr = document.createElement("tr");

    // 첫 번째 셀: 골프장명
    appendCell(tr, group.course_name);

    // 두 번째 셀: 마크 아이콘(active SVG)만 가로 나열
    const tdIcon = document.createElement("td");
    const iconWrap = document.createElement("div");
    iconWrap.className = "marks-icon-wrap";
    // visited → good → bad 순서 고정으로 나열
    ["visited", "good", "bad"].forEach((type) => {
      if (group.mark_types.includes(type)) {
        const span = document.createElement("span");
        span.innerHTML = MARK_ICONS[type].active;
        span.title = MARK_ICONS[type].label; // hover 시 텍스트 표시
        iconWrap.appendChild(span);
      }
    });
    tdIcon.appendChild(iconWrap);
    tr.appendChild(tdIcon);
    marksTableBody.appendChild(tr);
  });
}

// 즐겨찾기 필터 탭 클릭 이벤트
document.querySelectorAll(".mark-filter-tab").forEach((tab) => {
  tab.addEventListener("click", () => {
    currentMarkFilter = tab.dataset.filter;
    document.querySelectorAll(".mark-filter-tab").forEach((t) => t.classList.remove("active"));
    tab.classList.add("active");
    renderMarksTable(currentMarkFilter);
  });
});

if (visitedSelectAll) {
  visitedSelectAll.addEventListener("change", () => {
    if (visitedSelectAll.checked) {
      visitedCoursesData.forEach((c) => selectedVisitedCourseIds.add(c.id));
    } else {
      selectedVisitedCourseIds.clear();
    }
    renderVisitedCoursesTable();
  });
}

if (deleteSelectedVisitedBtn) {
  deleteSelectedVisitedBtn.addEventListener("click", async () => {
    const selectedIds = [...selectedVisitedCourseIds];
    if (selectedIds.length === 0) {
      alert("삭제할 항목을 선택해주세요.");
      return;
    }
    if (!confirm(`선택한 ${selectedIds.length}개 항목을 삭제할까요?`)) return;

    try {
      await deleteVisitedCoursesByIds(selectedIds);
      visitedCoursesData = visitedCoursesData.filter((c) => !selectedVisitedCourseIds.has(c.id));
      selectedVisitedCourseIds.clear();
      renderVisitedCoursesTable();
      if (marksTableBody) await loadMarks();
    } catch (err) {
      alert(`일괄 삭제 실패: ${err.message}`);
    }
  });
}

// ============================================================
// 초기화
// ============================================================
(async () => {
  await loadVisitedCourses(); // ① 방문 기록 아코디언 테이블
  if (marksTableBody) {
    await loadMarks(); // ② 즐겨찾기 목록 테이블(섹션이 있을 때만)
  }
})();
