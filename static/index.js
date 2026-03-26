const regionGroupSelect = document.getElementById("regionGroupSelect");
const regionSelect = document.getElementById("regionSelect");
const citySelect = document.getElementById("citySelect");
const sortBySelect = document.getElementById("sortBySelect");
const orderSelect = document.getElementById("orderSelect");
const resultTitle = document.getElementById("resultTitle");
const resultList = document.getElementById("resultList");
let pagination = document.getElementById("pagination");
const searchBtn = document.getElementById("searchBtn");
const mapTypeTabs = document.getElementById("mapTypeTabs");

const listWrap = document.querySelector(".list-wrap");

if (!pagination && listWrap) {
  pagination = document.createElement("div");
  pagination.id = "pagination";
  pagination.className = "pagination";
  pagination.setAttribute("aria-label", "검색결과 페이지 이동");
  listWrap.appendChild(pagination);
}

if (typeof window.checkNaverMapServiceCall !== "function") {
  // 로더 스크립트가 누락된 경우에도 콘솔 진단 호출이 가능하도록 폴백 함수를 제공한다.
  window.checkNaverMapServiceCall = function checkNaverMapServiceCall() {
    const fallback = window.__naverMapDiag || {
      sdkRequested: false,
      sdkLoaded: false,
      mapsNamespaceReady: !!(window.naver && window.naver.maps),
      error: "naver-map-loader.js가 로드되지 않았거나 구버전 페이지입니다.",
      currentUri: window.location.origin + window.location.pathname,
    };
    console.log("[네이버지도][진단-fallback]", fallback);
    return fallback;
  };
}

if (typeof window.checkNaverMapService !== "function") {
  window.checkNaverMapService = window.checkNaverMapServiceCall;
}

let regionTree = {};
let map;
let markers = [];
let markerEntries = [];
let allItems = [];
let currentTypeFilter = "all";
let currentYearMonth = new Date().toISOString().slice(0, 7);
let selectedCourseId = null;
let selectedInfoWindow = null;
let currentPage = 1;
let courseMarks = {}; // 코스별 마크 상태 { courseId: { visited, good, bad } }

const PAGE_SIZE = 8;
const PAGE_BLOCK_SIZE = 10;

const COURSE_TYPE_ORDER = [
  "미확인",
  "정식 골프장(18홀)",
  "퍼블릭",
  "파3",
  "인도우 연습장",
  "스크린골프 연습장",
];

const COURSE_TYPE_COLORS = {
  미확인: "#64748b",
  "정식 골프장(18홀)": "#0f766e",
  퍼블릭: "#2563eb",
  파3: "#16a34a",
  "인도우 연습장": "#d97706",
  "스크린골프 연습장": "#9333ea",
};
// 마크 버튼 아이콘 SVG (active: 색 점진 채움, inactive: 테두리만)
const MARK_ICONS = {
  visited: {
    active:   `<svg width="15" height="15" viewBox="0 0 24 24" fill="#eab308"><path d="M12 2l3.09 6.26L22 9.27l-5 4.87 1.18 6.88L12 17.77l-6.18 3.25L7 14.14 2 9.27l6.91-1.01L12 2z"/></svg>`,
    inactive: `<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="#eab308" stroke-width="2"><path d="M12 2l3.09 6.26L22 9.27l-5 4.87 1.18 6.88L12 17.77l-6.18 3.25L7 14.14 2 9.27l6.91-1.01L12 2z"/></svg>`,
    label: "가본곳",
  },
  good: {
    active:   `<svg width="15" height="15" viewBox="0 0 24 24" fill="#ef4444"><path d="M20.84 4.61a5.5 5.5 0 0 0-7.78 0L12 5.67l-1.06-1.06a5.5 5.5 0 0 0-7.78 7.78l1.06 1.06L12 21.23l7.78-7.78 1.06-1.06a5.5 5.5 0 0 0 0-7.78z"/></svg>`,
    inactive: `<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="#ef4444" stroke-width="2"><path d="M20.84 4.61a5.5 5.5 0 0 0-7.78 0L12 5.67l-1.06-1.06a5.5 5.5 0 0 0-7.78 7.78l1.06 1.06L12 21.23l7.78-7.78 1.06-1.06a5.5 5.5 0 0 0 0-7.78z"/></svg>`,
    label: "Good",
  },
  bad: {
    active:   `<svg width="15" height="15" viewBox="0 0 24 24" fill="#3b82f6" stroke="#3b82f6" stroke-width="1"><path d="M20.84 4.61a5.5 5.5 0 0 0-7.78 0L12 5.67l-1.06-1.06a5.5 5.5 0 0 0-7.78 7.78l1.06 1.06L12 21.23l7.78-7.78 1.06-1.06a5.5 5.5 0 0 0 0-7.78z"/><polyline points="12,7 10,13 14,13 12,18" stroke="white" stroke-width="1.5" fill="none" stroke-linejoin="round"/></svg>`,
    inactive: `<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="#3b82f6" stroke-width="2"><path d="M20.84 4.61a5.5 5.5 0 0 0-7.78 0L12 5.67l-1.06-1.06a5.5 5.5 0 0 0-7.78 7.78l1.06 1.06L12 21.23l7.78-7.78 1.06-1.06a5.5 5.5 0 0 0 0-7.78z"/><polyline points="12,7 10,13 14,13 12,18" stroke="#3b82f6" stroke-width="1.5" fill="none" stroke-linejoin="round"/></svg>`,
    label: "Bad",
  },
};
// 지도에 중심점을 표시하는 마커
let centerMarker;

// 마크 버튼 툴팁 레이블 (호버 시 표시할 문구)
const MARK_TOOLTIP_LABELS = {
  visited: "⭐ 가본곳",
  good: "❤️ Good",
  bad: "💙 Bad",
};

// overflow:hidden 우회를 위해 body에 직접 추가하는 플로팅 툴팁
const markTooltipEl = document.createElement("div");
markTooltipEl.className = "mark-tooltip-floating";
document.body.appendChild(markTooltipEl);

function hasNaverMapsApi() {
  // SDK 핵심 객체가 모두 준비되었는지 확인한다.
  return !!(window.naver && window.naver.maps && window.naver.maps.LatLng);
}

function escapeHtml(value) {
  // 문자열을 HTML 이스케이프하여 XSS를 방지한다.
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}

function safeText(value, fallback = "-") {
  // 화면 표시용 텍스트를 공통 포맷으로 정리한다.
  const normalized = value == null ? "" : String(value).trim();
  return normalized || fallback;
}

function renderMapError(message, detail = "") {
  const mapElement = document.getElementById("map");
  mapElement.replaceChildren();

  const wrapper = document.createElement("div");
  wrapper.style.padding = "20px";
  wrapper.style.color = "#92400e";
  wrapper.style.lineHeight = "1.6";

  const title = document.createElement("div");
  title.style.fontWeight = "700";
  title.style.marginBottom = "6px";
  title.textContent = safeText(message, "지도 오류가 발생했습니다.");
  wrapper.appendChild(title);

  if (detail) {
    const detailElement = document.createElement("div");
    detailElement.style.fontSize = "13px";
    detailElement.style.color = "#b45309";
    detailElement.textContent = safeText(detail, "상세 정보 없음");
    wrapper.appendChild(detailElement);
  }

  const guide = document.createElement("div");
  guide.style.marginTop = "8px";
  guide.style.fontSize = "12px";
  guide.style.color = "#78716c";
  guide.textContent = "콘솔에서 checkNaverMapServiceCall() 을 실행해 진단 정보를 확인하세요.";
  wrapper.appendChild(guide);

  mapElement.appendChild(wrapper);
}

async function waitForNaverMapSdk(maxWaitMs = 12000) {
  const start = Date.now();

  // 로더가 없는 경우도 방어적으로 처리한다.
  if (typeof window.__naverMapSdkStatus === "undefined") {
    return !!(window.naver && window.naver.maps);
  }

  while (Date.now() - start < maxWaitMs) {
    if (window.__naverMapSdkStatus === "ready" && window.naver?.maps) {
      return true;
    }

    if (["disabled", "error"].includes(window.__naverMapSdkStatus)) {
      return false;
    }

    await new Promise((resolve) => setTimeout(resolve, 120));
  }

  return !!(window.naver && window.naver.maps);
}

async function fetchJson(url) {
  const response = await fetch(url);
  if (!response.ok) {
    throw new Error(`요청 실패: ${response.status}`);
  }
  return response.json();
}

function setOptions(select, values, withAll = true) {
  select.innerHTML = "";
  if (withAll) {
    const all = document.createElement("option");
    all.value = "";
    all.textContent = "전체";
    select.appendChild(all);
  }
  values.forEach((v) => {
    const option = document.createElement("option");
    option.value = v;
    option.textContent = v;
    select.appendChild(option);
  });
}

function initMap() {
  if (!hasNaverMapsApi()) {
    const diag = window.__naverMapDiag || {};
    const detail = [
      diag.clientIdMasked ? `Client ID: ${diag.clientIdMasked}` : "",
      diag.currentUri ? `URI: ${diag.currentUri}` : "",
      diag.error ? `오류: ${diag.error}` : "",
    ]
      .filter(Boolean)
      .join(" | ");

    renderMapError(
      "네이버 지도 인증에 실패했거나 SDK가 로드되지 않았습니다.",
      detail
    );
    return;
  }

  try {
    map = new window.naver.maps.Map("map", {
      center: new window.naver.maps.LatLng(37.56777, 126.98317),
      zoom: 8,
    });

    centerMarker = new window.naver.maps.Marker({
      map,
      position: new window.naver.maps.LatLng(37.56777, 126.98317),
      title: "한화장교빌딩",
    });
  } catch (error) {
    renderMapError("지도 초기화에 실패했습니다. 인증 설정을 확인하세요.", error.message || "");
    map = null;
  }
}

function clearMarkers() {
  if (selectedInfoWindow) {
    selectedInfoWindow.close();
    selectedInfoWindow = null;
  }
  markerEntries.forEach((entry) => {
    entry.info.close();
    entry.marker.setMap(null);
  });
  markerEntries = [];
  markers = [];
}

function getTypeColor(courseType) {
  return COURSE_TYPE_COLORS[courseType] || "#334155";
}

function createArrowMarkerIcon(color) {
  // 유형별 화살표 색상을 지도 마커로 표시한다.
  return {
    content: `<div style="width:22px;height:22px;line-height:22px;text-align:center;color:${color};font-size:20px;font-weight:900;transform: translateY(-8px);">▲</div>`,
    anchor: new window.naver.maps.Point(11, 11),
  };
}

function createSelectedMarkerIcon() {
  // 선택된 항목은 기준점 스타일의 주황색 핀으로 강조한다.
  return {
    content: `
      <div style="width:24px;height:32px;transform: translateY(-4px);">
        <svg width="24" height="32" viewBox="0 0 24 32" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">
          <path d="M12 1.5C6.48 1.5 2 5.98 2 11.5C2 19.06 12 30.5 12 30.5C12 30.5 22 19.06 22 11.5C22 5.98 17.52 1.5 12 1.5Z" fill="#f97316" stroke="#ea580c" stroke-width="1.2"/>
          <circle cx="12" cy="11.5" r="4.2" fill="#ffffff"/>
        </svg>
      </div>
    `,
    anchor: new window.naver.maps.Point(12, 30),
  };
}

function formatSourceText(item) {
  const sourceName = item.source_name || item.data_source || "출처 정보 없음";
  const sourceDate = item.source_updated_at ? ` (${item.source_updated_at.slice(0, 10)})` : "";
  return `${sourceName}${sourceDate}`;
}

function formatAreaText(value) {
  const raw = value == null ? "" : String(value).trim();
  if (!raw) return "-";
  const n = Number(raw.replace(/,/g, ""));
  if (Number.isFinite(n)) {
    return `${n.toLocaleString()}㎡`;
  }
  return raw;
}

function getFilteredItems() {
  if (currentTypeFilter === "all") {
    return allItems;
  }
  return allItems.filter((item) => item.course_type === currentTypeFilter);
}

function getTotalPages(totalCount) {
  return Math.max(1, Math.ceil(totalCount / PAGE_SIZE));
}

function getPageItems(items, page) {
  const start = (page - 1) * PAGE_SIZE;
  return items.slice(start, start + PAGE_SIZE);
}

function renderPagination(totalCount) {
  if (!pagination) return;

  pagination.replaceChildren();

  const totalPages = Math.ceil(totalCount / PAGE_SIZE);
  if (totalPages <= 1) {
    pagination.style.display = "none";
    return;
  }

  pagination.style.display = "flex";

  const blockStart = Math.floor((currentPage - 1) / PAGE_BLOCK_SIZE) * PAGE_BLOCK_SIZE + 1;
  const blockEnd = Math.min(totalPages, blockStart + PAGE_BLOCK_SIZE - 1);

  const createPageButton = (label, onClick, className = "") => {
    const button = document.createElement("button");
    button.type = "button";
    button.className = `page-btn ${className}`.trim();
    button.textContent = label;
    button.addEventListener("click", onClick);
    return button;
  };

  const addEllipsis = (targetPage) => {
    const ellipsis = document.createElement("button");
    ellipsis.type = "button";
    ellipsis.className = "page-btn page-ellipsis";
    ellipsis.textContent = "...";
    ellipsis.addEventListener("click", () => {
      currentPage = targetPage;
      renderVisibleItems();
    });
    pagination.appendChild(ellipsis);
  };

  const addPage = (page) => {
    pagination.appendChild(
      createPageButton(
        String(page),
        () => {
          currentPage = page;
          renderVisibleItems();
        },
        page === currentPage ? "active" : ""
      )
    );
  };

  // 첫 페이지 고정 표시: 현재 블록이 1페이지를 포함하지 않을 때
  if (blockStart > 1) {
    addPage(1); // 1페이지 버튼 고정
    if (blockStart > 2) {
      // 1페이지와 현재 블록 사이에 생략된 페이지가 있을 때 ... 표시
      addEllipsis(Math.max(1, blockStart - PAGE_BLOCK_SIZE));
    }
  }

  // 현재 블록 페이지 번호 목록 표시
  for (let page = blockStart; page <= blockEnd; page += 1) {
    addPage(page);
  }

  // 마지막 페이지 고정 표시: 현재 블록이 마지막 페이지를 포함하지 않을 때
  if (blockEnd < totalPages) {
    if (blockEnd < totalPages - 1) {
      // 현재 블록과 마지막 페이지 사이에 생략된 페이지가 있을 때 ... 표시
      addEllipsis(blockEnd + 1);
    }
    addPage(totalPages); // 마지막 페이지 번호 고정 표시
  }
}

function renderTypeTabs(courseTypes) {
  if (!mapTypeTabs) return;

  const typeOrder = Array.isArray(courseTypes) && courseTypes.length > 0 ? courseTypes : COURSE_TYPE_ORDER;
  const countByType = allItems.reduce((acc, item) => {
    acc[item.course_type] = (acc[item.course_type] || 0) + 1;
    return acc;
  }, {});

  if (currentTypeFilter !== "all" && !typeOrder.includes(currentTypeFilter)) {
    currentTypeFilter = "all";
  }

  const tabItems = [{ key: "all", label: "전체" }, ...typeOrder.map((type) => ({ key: type, label: type }))];

  mapTypeTabs.replaceChildren();

  tabItems.forEach((tab) => {
    const isAll = tab.key === "all";
    const count = isAll ? allItems.length : (countByType[tab.key] || 0);
    const button = document.createElement("button");
    button.className = `map-tab ${currentTypeFilter === tab.key ? "active" : ""}`;
    button.dataset.type = tab.key;

    if (!isAll) {
      const dot = document.createElement("span");
      dot.className = "type-dot";
      dot.style.background = getTypeColor(tab.key);
      button.appendChild(dot);
    }

    button.appendChild(document.createTextNode(`${tab.label} (${count})`));
    mapTypeTabs.appendChild(button);
  });

  mapTypeTabs.querySelectorAll(".map-tab").forEach((button) => {
    button.addEventListener("click", () => {
      currentTypeFilter = button.dataset.type || "all";
      currentPage = 1;
      renderTypeTabs(typeOrder);
      renderVisibleItems();
    });
  });
}

function renderVisibleItems() {
  const filteredItems = getFilteredItems();
  const totalFilteredCount = filteredItems.length;
  const totalPages = getTotalPages(totalFilteredCount);
  if (currentPage > totalPages) {
    currentPage = totalPages;
  }
  const pagedItems = getPageItems(filteredItems, currentPage);

  renderList(pagedItems, totalFilteredCount, currentYearMonth, totalPages);
  renderPagination(totalFilteredCount);
  selectedCourseId = null;
  drawMarkers(filteredItems);
}

function buildInfoWindowContent(item) {
  const priceYearMonth = safeText(item.price_year_month || currentYearMonth || "");
  return `
    <div style="padding:10px;min-width:220px;">
      <b>${escapeHtml(safeText(item.name))}</b><br/>
      유형: ${escapeHtml(safeText(item.course_type))}<br/>
      ${escapeHtml(safeText(item.region))} ${escapeHtml(safeText(item.city))}<br/>
      평점: ${escapeHtml(safeText(item.rating))} / 거리: ${escapeHtml(safeText(item.distance_km))}km<br/>
      주중가: ${escapeHtml(Number(item.weekday_price || 0).toLocaleString())}원${priceYearMonth ? ` (기준 ${escapeHtml(priceYearMonth)})` : ""}<br/>
      소재지: ${escapeHtml(safeText(item.address))}<br/>
      총면적(제곱미터): ${escapeHtml(formatAreaText(item.total_area_sqm))}<br/>
      홀수(홀): ${escapeHtml(safeText(item.hole_count))} / 세부종류: ${escapeHtml(safeText(item.detail_type))}<br/>
      출처: ${escapeHtml(formatSourceText(item))}
    </div>
  `;
}

function setActiveListItem(courseId) {
  resultList.querySelectorAll(".result-item.active").forEach((element) => {
    element.classList.remove("active");
  });

  const selectedLi = resultList.querySelector(`.result-item[data-course-id="${String(courseId)}"]`);
  if (selectedLi) {
    selectedLi.classList.add("active");
  }
}

function findMarkerEntryByCourseId(courseId) {
  return markerEntries.find((entry) => entry.id === courseId);
}

function applyMarkerHighlight(courseId) {
  markerEntries.forEach((entry) => {
    const isSelected = entry.id === courseId;
    entry.marker.setIcon(
      isSelected
        ? createSelectedMarkerIcon()
        : createArrowMarkerIcon(getTypeColor(entry.item.course_type))
    );
  });
}

function selectCourse(item) {
  if (!item) return;

  selectedCourseId = item.id;

  // 마커 클릭 시, 해당 아이템이 있는 페이지로 이동
  const filteredItems = getFilteredItems();
  const itemIndex = filteredItems.findIndex((i) => i.id === item.id);
  
  if (itemIndex !== -1) {
    // 아이템이 있는 페이지 계산 (0-based index를 페이지로 변환)
    const targetPage = Math.floor(itemIndex / PAGE_SIZE) + 1;
    
    // 현재 페이지가 다르면 변경하고 리스트 다시 렌더링
    if (currentPage !== targetPage) {
      currentPage = targetPage;
      renderVisibleItems();
    }
  }

  // 리스트 아이템 활성화
  setActiveListItem(item.id);

  if (!map || !hasNaverMapsApi()) {
    renderMapError("네이버 지도 SDK 상태가 올바르지 않습니다.", "콘솔에서 checkNaverMapServiceCall() 결과를 확인하세요.");
    return;
  }

  const entry = findMarkerEntryByCourseId(item.id);
  if (!entry) {
    return;
  }

  applyMarkerHighlight(item.id);

  if (selectedInfoWindow) {
    selectedInfoWindow.close();
  }
  selectedInfoWindow = entry.info;

  map.setCenter(new window.naver.maps.LatLng(item.lat, item.lng));
  map.setZoom(11);
  entry.info.open(map, entry.marker);
}

function drawMarkers(items) {
  if (!map || !hasNaverMapsApi()) return;
  clearMarkers();

  items.forEach((item) => {
    const marker = new window.naver.maps.Marker({
      map,
      position: new window.naver.maps.LatLng(item.lat, item.lng),
      title: item.name,
      icon: createArrowMarkerIcon(getTypeColor(item.course_type)),
    });

    const info = new window.naver.maps.InfoWindow({ content: buildInfoWindowContent(item) });

    window.naver.maps.Event.addListener(marker, "click", () => {
      selectCourse(item);
    });

    markerEntries.push({ id: item.id, item, marker, info });
    markers.push(marker);
  });
}

async function loadMarks() {
  // 서버에서 전체 마크 목록을 불러와 courseMarks 객체를 초기화한다.
  try {
    const list = await fetchJson("/api/marks");
    courseMarks = {};
    list.forEach(({ course_id, mark_type }) => {
      if (!courseMarks[course_id]) courseMarks[course_id] = {};
      courseMarks[course_id][mark_type] = true;
    });
  } catch (err) {
    console.error("마크 로드 실패:", err);
  }
}

function applyGoodBadExclusiveState(marks, buttonWrap) {
  // good/bad가 동시에 켜지지 않도록 반대 버튼 활성화를 제어한다.
  if (!buttonWrap) return;
  const goodBtn = buttonWrap.querySelector('.mark-btn[data-type="good"]');
  const badBtn = buttonWrap.querySelector('.mark-btn[data-type="bad"]');
  if (!goodBtn || !badBtn) return;

  const goodActive = !!marks.good;
  const badActive = !!marks.bad;

  goodBtn.disabled = badActive && !goodActive;
  badBtn.disabled = goodActive && !badActive;
}

async function toggleMark(courseId, markType, btn) {
  // 마크 버튼 클릭 시 서버에 토글 요청을 보낼다.
  if (btn?.disabled) return;

  try {
    const res = await fetch("/api/marks", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ course_id: courseId, mark_type: markType }),
    });
    const data = await res.json().catch(() => ({}));

    if (!res.ok) {
      alert(data.error || "마크 저장에 실패했습니다.");
      return;
    }

    // 로컈 상태 업데이트
    if (!courseMarks[courseId]) courseMarks[courseId] = {};
    courseMarks[courseId][markType] = data.active;

    // 버튼 SVG 및 활성화 클래스 갱신
    const icon = MARK_ICONS[markType];
    btn.innerHTML = data.active ? icon.active : icon.inactive;
    btn.classList.toggle("active", data.active);

    // good/bad 상호배타 비활성 상태를 동기화한다.
    const wrap = btn.closest(".mark-btns");
    applyGoodBadExclusiveState(courseMarks[courseId], wrap);
  } catch (err) {
    console.error("마크 저장 실패:", err);
  }
}

function renderList(items, totalFilteredCount, yearMonth, totalPages) {
  const allCount = allItems.length;
  const typeText = currentTypeFilter === "all" ? "전체" : currentTypeFilter;
  resultTitle.textContent = `검색 결과 (${totalFilteredCount}/${allCount}개, ${typeText}, ${yearMonth}) · ${currentPage}/${totalPages}페이지`;
  resultList.innerHTML = "";

  items.forEach((item) => {
    const li = document.createElement("li");
    li.className = "result-item";
    li.dataset.courseId = String(item.id);

    const marks = courseMarks[item.id] || {};

    // 북마크 버튼 3개를 포함한 HTML 삽입
    li.innerHTML = `
      <div class="result-header">
        <div class="result-name"><strong>${escapeHtml(safeText(item.name))}</strong></div>
        <div class="mark-btns">
          <button type="button" class="mark-btn mark-visited${marks.visited ? " active" : ""}" data-type="visited"></button>
          <button type="button" class="mark-btn mark-good${marks.good ? " active" : ""}" data-type="good"></button>
          <button type="button" class="mark-btn mark-bad${marks.bad ? " active" : ""}" data-type="bad"></button>
        </div>
      </div>
      <div class="result-address">소재지: ${escapeHtml(safeText(item.address))}</div>
    `;

    // 아이콘 SVG 주입 (우리 자체 정적 SVG이므로 XSS 위험 없음)
    li.querySelector(".mark-visited").innerHTML = marks.visited ? MARK_ICONS.visited.active : MARK_ICONS.visited.inactive;
    li.querySelector(".mark-good").innerHTML    = marks.good    ? MARK_ICONS.good.active    : MARK_ICONS.good.inactive;
    li.querySelector(".mark-bad").innerHTML     = marks.bad     ? MARK_ICONS.bad.active     : MARK_ICONS.bad.inactive;
    applyGoodBadExclusiveState(marks, li.querySelector(".mark-btns"));

    // 마크 버튼: 특마크 토글 + 툴팁 표시
    li.querySelectorAll(".mark-btn").forEach((btn) => {
      const tooltipText = MARK_TOOLTIP_LABELS[btn.dataset.type] || "";

      // 마우스 진입 시 플로팅 툴팁 위치 설정 후 표시
      btn.addEventListener("mouseenter", () => {
        markTooltipEl.textContent = tooltipText;
        const r = btn.getBoundingClientRect();
        markTooltipEl.style.left = `${r.left + r.width / 2}px`;
        markTooltipEl.style.top  = `${r.top - 32}px`;
        markTooltipEl.classList.add("visible");
      });

      // 마우스 이탈 시 툴팁 숨김
      btn.addEventListener("mouseleave", () => markTooltipEl.classList.remove("visible"));

      // 클릭 시 마크 토글 (리스트 클릭 전파 차단)
      btn.addEventListener("click", async (e) => {
        e.stopPropagation();
        markTooltipEl.classList.remove("visible");
        await toggleMark(item.id, btn.dataset.type, btn);
      });
    });

    li.addEventListener("click", () => { selectCourse(item); });
    resultList.appendChild(li);
  });
}

async function loadRegions() {
  regionTree = await fetchJson("/api/regions");
  setOptions(regionGroupSelect, Object.keys(regionTree));
  updateRegionOptions();
}

function updateRegionOptions() {
  const group = regionGroupSelect.value;
  const regions = group ? Object.keys(regionTree[group] || {}) : [];
  setOptions(regionSelect, regions);
  updateCityOptions();
}

function updateCityOptions() {
  const group = regionGroupSelect.value;
  const region = regionSelect.value;
  const cities = group && region ? regionTree[group][region] || [] : [];
  setOptions(citySelect, cities);
}

async function searchCourses() {
  const params = new URLSearchParams({
    region_group: regionGroupSelect.value,
    region: regionSelect.value,
    city: citySelect.value,
    sort_by: sortBySelect.value,
    order: orderSelect.value,
  });

  const data = await fetchJson(`/api/courses?${params.toString()}`);
  allItems = Array.isArray(data.items) ? data.items : [];
  currentYearMonth = data.year_month || new Date().toISOString().slice(0, 7);
  currentPage = 1;
  renderTypeTabs(data.course_types || COURSE_TYPE_ORDER);
  renderVisibleItems();
}

regionGroupSelect.addEventListener("change", updateRegionOptions);
regionSelect.addEventListener("change", updateCityOptions);
searchBtn.addEventListener("click", searchCourses);

(async () => {
  try {
    const sdkReady = await waitForNaverMapSdk();
    if (!sdkReady) {
      const diag = window.__naverMapDiag || {};
      const detail = [
        diag.clientIdMasked ? `Client ID: ${diag.clientIdMasked}` : "",
        diag.currentUri ? `URI: ${diag.currentUri}` : "",
        diag.error ? `오류: ${diag.error}` : "",
      ]
        .filter(Boolean)
        .join(" | ");

      resultTitle.textContent = "네이버 지도 SDK 로드 실패";
      resultList.innerHTML = "";
      const li = document.createElement("li");
      li.textContent = detail || "콘솔에서 checkNaverMapServiceCall()을 실행해 상세 진단을 확인하세요.";
      resultList.appendChild(li);
    }

    initMap();
    await loadRegions();
    await loadMarks();
    await searchCourses();
  } catch (error) {
    resultTitle.textContent = "데이터 로드에 실패했습니다.";
    resultList.innerHTML = "";
    const li = document.createElement("li");
    li.textContent = `오류: ${error.message}`;
    resultList.appendChild(li);
  }
})();
