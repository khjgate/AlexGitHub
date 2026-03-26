with open('static/mypage.js','r',encoding='utf-8') as f:
    js = f.read()

# 1) 내 방문 기록 마크 컬럼: 버튼들을 mark-btns div로 감싸서 가로 flex 보장
old1 = (
    "  // 컬럼 2: 마크 버튼 3개 (⭐ ❤️ 💙)\n"
    "  const tdMark = document.createElement(\"td\");\n"
    "  tdMark.className = \"vc-td-mark\";\n"
    "  const marks = course.marks || {};\n"
    "  [\"visited\", \"good\", \"bad\"].forEach((type) => {\n"
    "    const btn = document.createElement(\"button\");\n"
    "    btn.type = \"button\";\n"
    "    btn.className = `mark-btn${marks[type] ? \" active\" : \"\"}`;\n"
    "    btn.dataset.type = type;\n"
    "    btn.innerHTML = marks[type] ? MARK_ICONS[type].active : MARK_ICONS[type].inactive;"
)
new1 = (
    "  // 컬럼 2: 마크 버튼 3개 (⭐ ❤️ 💙) — mark-btns div로 감싸 가로 flex 나열\n"
    "  const tdMark = document.createElement(\"td\");\n"
    "  tdMark.className = \"vc-td-mark\";\n"
    "  const markWrap = document.createElement(\"div\");\n"
    "  markWrap.className = \"mark-btns\"; // flex row gap 스타일 적용\n"
    "  const marks = course.marks || {};\n"
    "  [\"visited\", \"good\", \"bad\"].forEach((type) => {\n"
    "    const btn = document.createElement(\"button\");\n"
    "    btn.type = \"button\";\n"
    "    btn.className = `mark-btn${marks[type] ? \" active\" : \"\"}`;\n"
    "    btn.dataset.type = type;\n"
    "    btn.innerHTML = marks[type] ? MARK_ICONS[type].active : MARK_ICONS[type].inactive;"
)
js = js.replace(old1, new1, 1)

old2 = (
    "    tdMark.appendChild(btn);\n"
    "  });\n"
    "  tr.appendChild(tdMark);"
)
new2 = (
    "    markWrap.appendChild(btn);\n"
    "  });\n"
    "  tdMark.appendChild(markWrap);\n"
    "  tr.appendChild(tdMark);"
)
js = js.replace(old2, new2, 1)

# 2) renderMarksTable: 골프장 Key로 그룹핑, 이름 먼저 + 아이콘만 표시
old3 = (
    "function renderMarksTable(filter) {\n"
    "  // 필터에 맞는 마크 목록을 테이블로 렌더링한다.\n"
    "  marksTableBody.innerHTML = \"\";\n"
    "  const filtered = filter === \"all\" ? allMarks : allMarks.filter((m) => m.mark_type === filter);\n"
    "  if (filtered.length === 0) {\n"
    "    const tr = document.createElement(\"tr\");\n"
    "    const td = document.createElement(\"td\");\n"
    "    td.colSpan = 5;\n"
    "    td.textContent = \"등록된 항목이 없습니다.\";\n"
    "    td.style.cssText = \"text-align:center;color:#94a3b8;padding:16px;\";\n"
    "    tr.appendChild(td);\n"
    "    marksTableBody.appendChild(tr);\n"
    "    return;\n"
    "  }\n"
    "  filtered.forEach((row) => {\n"
    "    const tr = document.createElement(\"tr\");\n"
    "    appendCell(tr, MARK_LABELS[row.mark_type] || row.mark_type);\n"
    "    appendCell(tr, row.course_name);\n"
    "    appendCell(tr, `${row.region || \"-\"} / ${row.city || \"-\"}`);\n"
    "    appendCell(tr, row.course_type);\n"
    "    appendCell(tr, row.created_at ? row.created_at.slice(0, 10) : \"-\");\n"
    "    marksTableBody.appendChild(tr);\n"
    "  });\n"
    "}"
)
new3 = (
    "function renderMarksTable(filter) {\n"
    "  // 골프장 Key로 그룹핑하여 골프장명 먼저, 마크 아이콘만 가로 나열한다.\n"
    "  marksTableBody.innerHTML = \"\";\n"
    "  const filtered = filter === \"all\" ? allMarks : allMarks.filter((m) => m.mark_type === filter);\n"
    "  if (filtered.length === 0) {\n"
    "    const tr = document.createElement(\"tr\");\n"
    "    const td = document.createElement(\"td\");\n"
    "    td.colSpan = 2;\n"
    "    td.textContent = \"등록된 항목이 없습니다.\";\n"
    "    td.style.cssText = \"text-align:center;color:#94a3b8;padding:16px;\";\n"
    "    tr.appendChild(td);\n"
    "    marksTableBody.appendChild(tr);\n"
    "    return;\n"
    "  }\n"
    "\n"
    "  // 동일 골프장에 여러 마크가 있을 수 있으므로 course_name 기준으로 그룹핑한다.\n"
    "  const grouped = {};\n"
    "  filtered.forEach((row) => {\n"
    "    if (!grouped[row.course_name]) {\n"
    "      grouped[row.course_name] = { course_name: row.course_name, mark_types: [] };\n"
    "    }\n"
    "    if (!grouped[row.course_name].mark_types.includes(row.mark_type)) {\n"
    "      grouped[row.course_name].mark_types.push(row.mark_type);\n"
    "    }\n"
    "  });\n"
    "\n"
    "  Object.values(grouped).forEach((group) => {\n"
    "    const tr = document.createElement(\"tr\");\n"
    "\n"
    "    // 첫 번째 셀: 골프장명\n"
    "    appendCell(tr, group.course_name);\n"
    "\n"
    "    // 두 번째 셀: 마크 아이콘(active SVG)만 가로 나열\n"
    "    const tdIcon = document.createElement(\"td\");\n"
    "    const iconWrap = document.createElement(\"div\");\n"
    "    iconWrap.className = \"marks-icon-wrap\";\n"
    "    // visited → good → bad 순서 고정으로 나열\n"
    "    [\"visited\", \"good\", \"bad\"].forEach((type) => {\n"
    "      if (group.mark_types.includes(type)) {\n"
    "        const span = document.createElement(\"span\");\n"
    "        span.innerHTML = MARK_ICONS[type].active;\n"
    "        span.title = MARK_ICONS[type].label; // hover 시 텍스트 표시\n"
    "        iconWrap.appendChild(span);\n"
    "      }\n"
    "    });\n"
    "    tdIcon.appendChild(iconWrap);\n"
    "    tr.appendChild(tdIcon);\n"
    "    marksTableBody.appendChild(tr);\n"
    "  });\n"
    "}"
)
js = js.replace(old3, new3, 1)

with open('static/mypage.js','w',encoding='utf-8') as f:
    f.write(js)
print('mypage.js OK')

# 3) mypage.html: 즐겨찾기 테이블 thead 수정 (구분|골프장|... → 골프장|마크)
with open('templates/mypage.html','r',encoding='utf-8') as f:
    html = f.read()

old_th = (
    "          <tr>\n"
    "            <th>구분</th>\n"
    "            <th>골프장</th>\n"
    "            <th>지역/시</th>\n"
    "            <th>유형</th>\n"
    "            <th>등록일</th>\n"
    "          </tr>"
)
new_th = (
    "          <tr>\n"
    "            <th>골프장</th>\n"
    "            <th>마크</th>\n"
    "          </tr>"
)
html = html.replace(old_th, new_th, 1)

with open('templates/mypage.html','w',encoding='utf-8') as f:
    f.write(html)
print('mypage.html OK')

# 4) style.css: .marks-icon-wrap flex 스타일 추가
with open('static/style.css','r',encoding='utf-8') as f:
    css = f.read()

icon_style = "\n.marks-icon-wrap { display: flex; gap: 4px; align-items: center; }\n"
if 'marks-icon-wrap' not in css:
    css += icon_style
    with open('static/style.css','w',encoding='utf-8') as f:
        f.write(css)
    print('style.css OK')
else:
    print('style.css: 이미 존재')
