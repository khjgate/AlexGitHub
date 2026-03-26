import os
import re
import sqlite3
from datetime import date, datetime
from math import radians, sin, cos, sqrt, atan2
from flask import Flask, jsonify, render_template, request, g

from env_loader import get_env_value, load_project_env, warn_placeholder_env, setup_ssl_verification
from operating_filter import is_actually_operating

load_project_env()
setup_ssl_verification()
warn_placeholder_env(["NAVER_MAP_CLIENT_ID"])

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DB_PATH = os.path.join(BASE_DIR, "golfspot.db")

# 서울 한화장교빌딩(청계천로 86) 기준 좌표
CENTER_LAT = 37.56777
CENTER_LNG = 126.98317

app = Flask(__name__, template_folder="templates", static_folder="static")

COURSE_TYPE_ORDER = [
    "미확인",
    "정식 골프장(18홀)",
    "퍼블릭",
    "파3",
    "인도우 연습장",
    "스크린골프 연습장",
]

HIDDEN_COURSE_TYPES = {
    "미확인",
    "인도우 연습장",
    "스크린골프 연습장",
}

COURSE_TYPE_BY_NAME = {
    "한양CC": "정식 골프장(18홀)",
    "레이크사이드CC": "정식 골프장(18홀)",
    "잭니클라우스GC": "정식 골프장(18홀)",
    "세이지우드 홍천": "정식 골프장(18홀)",
    "아시아나CC": "정식 골프장(18홀)",
    "우정힐스CC": "정식 골프장(18홀)",
    "해운대CC": "퍼블릭",
    "가야CC": "퍼블릭",
    "파인비치GC": "퍼블릭",
    "골프존카운티 선운": "퍼블릭",
    "잠실 파3 골프클럽": "파3",
    "동래 인도우 연습장": "인도우 연습장",
    "강남 스크린골프 연습장": "스크린골프 연습장",
}

SAMPLE_SOURCE = {
    "data_source": "sample_seed",
    "source_name": "내장 샘플 데이터",
    "source_url": "",
    "source_note": "데모용 기본 데이터",
}


def now_iso() -> str:
    """현재 시각을 ISO 형식 문자열로 반환한다."""
    return datetime.now().isoformat(timespec="seconds")


def get_db():
    """요청 스코프에서 SQLite 연결을 재사용한다."""
    if "db" not in g:
        g.db = sqlite3.connect(DB_PATH)
        g.db.execute("PRAGMA foreign_keys = ON")
        g.db.row_factory = sqlite3.Row
    return g.db


@app.teardown_appcontext
def close_db(_error):
    """요청 종료 시 DB 연결을 닫는다."""
    db = g.pop("db", None)
    if db is not None:
        db.close()


def haversine_km(lat1, lng1, lat2, lng2):
    """두 좌표 간 거리를 km 단위로 계산한다."""
    r = 6371.0
    d_lat = radians(lat2 - lat1)
    d_lng = radians(lng2 - lng1)
    a = sin(d_lat / 2) ** 2 + cos(radians(lat1)) * cos(radians(lat2)) * sin(d_lng / 2) ** 2
    c = 2 * atan2(sqrt(a), sqrt(1 - a))
    return r * c


def parse_optional_int(value, field_name):
    """선택 입력 정수를 안전하게 변환한다."""
    if value in (None, ""):
        return None
    try:
        return int(value)
    except (TypeError, ValueError):
        raise ValueError(f"{field_name}는 정수여야 합니다.")


def validate_visited_payload(payload):
    """방문 기록 저장 요청을 검증하고 정규화한다."""
    if not isinstance(payload, dict):
        raise ValueError("JSON 객체 형식의 요청 본문이 필요합니다.")

    user_name = str(payload.get("user_name", "나") or "나").strip()
    memo = str(payload.get("memo", "") or "").strip()
    companion = str(payload.get("companion", "") or "").strip()
    visited_date = str(payload.get("visited_date", "") or "").strip()
    course_id = parse_optional_int(payload.get("course_id"), "course_id")
    score = parse_optional_int(payload.get("score"), "score")

    if not user_name:
        user_name = "나"
    if len(user_name) > 50:
        raise ValueError("user_name은 50자 이하여야 합니다.")
    if len(memo) > 1000:
        raise ValueError("memo는 1000자 이하여야 합니다.")
    if course_id is None or course_id <= 0:
        raise ValueError("course_id는 1 이상의 정수여야 합니다.")
    if not visited_date:
        raise ValueError("visited_date는 필수입니다.")

    try:
        datetime.strptime(visited_date, "%Y-%m-%d")
    except ValueError as exc:
        raise ValueError("visited_date는 YYYY-MM-DD 형식이어야 합니다.") from exc

    if score is not None and (score < 0 or score > 300):
        raise ValueError("score는 0 이상 300 이하여야 합니다.")

    if len(companion) > 200:
        raise ValueError("companion은 200자 이하여야 합니다.")

    return {
        "user_name": user_name,
        "course_id": course_id,
        "visited_date": visited_date,
        "score": score,
        "memo": memo,
        "companion": companion,
    }


def normalize_name_key(name: str) -> str:
    """출처 우선순위 병합용 이름 키를 만든다."""
    value = str(name or "").casefold().strip()
    value = re.sub(r"\([^)]*\)", "", value)
    value = re.sub(r"\[[^\]]*\]", "", value)
    value = value.replace("컨트리클럽", "cc")
    value = value.replace("country club", "cc")
    value = value.replace("countryclub", "cc")
    value = value.replace("골프클럽", "gc")
    value = value.replace("golf club", "gc")
    value = re.sub(r"[^0-9a-z가-힣]", "", value)
    return value


def source_priority(item: dict) -> int:
    """데이터 출처 우선순위를 점수로 반환한다. 점수가 높을수록 우선한다."""
    data_source = str(item.get("data_source", "")).strip().lower()
    source_name = str(item.get("source_name", "")).strip().lower()
    source_note = str(item.get("source_note", "")).strip().lower()

    if data_source == "naver_local_api":
        return 3
    if "naver" in source_name or "naver" in source_note:
        return 2
    if data_source == "osm_overpass":
        return 1
    return 0


def init_db():
    """테이블을 만들고 샘플 데이터를 초기화한다."""
    db = sqlite3.connect(DB_PATH)
    cur = db.cursor()

    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS golf_course (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            course_type TEXT NOT NULL DEFAULT '미확인',
            is_operating INTEGER NOT NULL DEFAULT 1,
            region_group TEXT NOT NULL,
            region TEXT NOT NULL,
            city TEXT NOT NULL,
            address TEXT NOT NULL,
            lat REAL NOT NULL,
            lng REAL NOT NULL,
            rating REAL NOT NULL,
            review_count INTEGER NOT NULL,
            website TEXT,
            phone TEXT,
            data_source TEXT NOT NULL DEFAULT 'sample_seed',
            source_name TEXT,
            source_url TEXT,
            source_note TEXT,
            source_updated_at TEXT,
            operator_name TEXT,
            total_area_sqm TEXT,
            hole_count INTEGER,
            detail_type TEXT
        )
        """
    )

    # 기존 DB에 course_type 컬럼이 없으면 마이그레이션으로 추가한다.
    table_info = cur.execute("PRAGMA table_info(golf_course)").fetchall()
    columns = {row[1] for row in table_info}
    if "course_type" not in columns:
        cur.execute("ALTER TABLE golf_course ADD COLUMN course_type TEXT")
    if "is_operating" not in columns:
        cur.execute("ALTER TABLE golf_course ADD COLUMN is_operating INTEGER")
    if "data_source" not in columns:
        cur.execute("ALTER TABLE golf_course ADD COLUMN data_source TEXT")
    if "source_name" not in columns:
        cur.execute("ALTER TABLE golf_course ADD COLUMN source_name TEXT")
    if "source_url" not in columns:
        cur.execute("ALTER TABLE golf_course ADD COLUMN source_url TEXT")
    if "source_note" not in columns:
        cur.execute("ALTER TABLE golf_course ADD COLUMN source_note TEXT")
    if "source_updated_at" not in columns:
        cur.execute("ALTER TABLE golf_course ADD COLUMN source_updated_at TEXT")
    if "operator_name" not in columns:
        cur.execute("ALTER TABLE golf_course ADD COLUMN operator_name TEXT")
    if "total_area_sqm" not in columns:
        cur.execute("ALTER TABLE golf_course ADD COLUMN total_area_sqm TEXT")
    if "hole_count" not in columns:
        cur.execute("ALTER TABLE golf_course ADD COLUMN hole_count INTEGER")
    if "detail_type" not in columns:
        cur.execute("ALTER TABLE golf_course ADD COLUMN detail_type TEXT")

    # course_type 값이 비어있는 기존 데이터를 기본값으로 채운다.
    cur.execute(
        """
        UPDATE golf_course
        SET is_operating = 1
        WHERE is_operating IS NULL
        """
    )
    cur.execute(
        """
        UPDATE golf_course
        SET course_type = '미확인'
        WHERE course_type IS NULL OR TRIM(course_type) = ''
        """
    )
    cur.execute(
        """
        UPDATE golf_course
        SET data_source = 'sample_seed'
        WHERE data_source IS NULL OR TRIM(data_source) = ''
        """
    )
    cur.execute(
        """
        UPDATE golf_course
        SET source_name = '내장 샘플 데이터'
        WHERE source_name IS NULL OR TRIM(source_name) = ''
        """
    )
    cur.execute(
        """
        UPDATE golf_course
        SET source_note = '데모용 기본 데이터'
        WHERE source_note IS NULL OR TRIM(source_note) = ''
        """
    )
    cur.execute(
        """
        UPDATE golf_course
        SET source_updated_at = ?
        WHERE source_updated_at IS NULL OR TRIM(source_updated_at) = ''
        """,
        (now_iso(),),
    )

    cur.execute(
        """
        UPDATE golf_course
        SET is_operating = 0
        WHERE 1=0
        """
    )

    rows_for_operating = cur.execute(
        "SELECT id, name, address, source_note FROM golf_course"
    ).fetchall()
    for row_id, name, address, source_note in rows_for_operating:
        is_operating = 1 if is_actually_operating(name, address=address, source_note=source_note) else 0
        cur.execute("UPDATE golf_course SET is_operating = ? WHERE id = ?", (is_operating, row_id))

    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS monthly_price (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            course_id INTEGER NOT NULL,
            year_month TEXT NOT NULL,
            weekday_price INTEGER NOT NULL,
            weekend_price INTEGER NOT NULL,
            FOREIGN KEY(course_id) REFERENCES golf_course(id)
        )
        """
    )

    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS visited_record (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_name TEXT NOT NULL,
            course_id INTEGER NOT NULL,
            visited_date TEXT NOT NULL,
            score INTEGER,
            memo TEXT,
            created_at TEXT NOT NULL,
            FOREIGN KEY(course_id) REFERENCES golf_course(id)
        )
        """
    )

    # visited_record 컬럼 마이그레이션 (동반자 필드 추가)
    vr_info = cur.execute("PRAGMA table_info(visited_record)").fetchall()
    vr_cols = {row[1] for row in vr_info}
    if "companion" not in vr_cols:
        cur.execute("ALTER TABLE visited_record ADD COLUMN companion TEXT")

    # 가본곳/Good/Bad 마크 저장 테이블
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS course_mark (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            course_id INTEGER NOT NULL,
            mark_type TEXT NOT NULL,
            created_at TEXT NOT NULL,
            UNIQUE(course_id, mark_type),
            FOREIGN KEY(course_id) REFERENCES golf_course(id)
        )
        """
    )

    # 기존 데이터가 없을 때만 시드 데이터를 넣는다
    count = cur.execute("SELECT COUNT(*) FROM golf_course").fetchone()[0]
    if count == 0:
        seeded_at = now_iso()
        courses = [
            ("한양CC", "정식 골프장(18홀)", "수도권", "서울/경기", "고양", "경기 고양시 덕양구 고양대로 1643", 37.6551, 126.8621, 4.4, 1280, "", "031-960-1000", SAMPLE_SOURCE["data_source"], SAMPLE_SOURCE["source_name"], SAMPLE_SOURCE["source_url"], SAMPLE_SOURCE["source_note"], seeded_at),
            ("레이크사이드CC", "정식 골프장(18홀)", "수도권", "서울/경기", "용인", "경기 용인시 처인구 모현읍 능원로 181", 37.3343, 127.2291, 4.5, 2150, "", "031-334-2111", SAMPLE_SOURCE["data_source"], SAMPLE_SOURCE["source_name"], SAMPLE_SOURCE["source_url"], SAMPLE_SOURCE["source_note"], seeded_at),
            ("잭니클라우스GC", "정식 골프장(18홀)", "수도권", "인천", "송도", "인천 연수구 아카데미로 209", 37.3805, 126.6369, 4.8, 950, "", "032-850-8000", SAMPLE_SOURCE["data_source"], SAMPLE_SOURCE["source_name"], SAMPLE_SOURCE["source_url"], SAMPLE_SOURCE["source_note"], seeded_at),
            ("세이지우드 홍천", "정식 골프장(18홀)", "강원권", "강원", "홍천", "강원 홍천군 두촌면 광석로 898-160", 37.7338, 127.9894, 4.7, 740, "", "033-439-3000", SAMPLE_SOURCE["data_source"], SAMPLE_SOURCE["source_name"], SAMPLE_SOURCE["source_url"], SAMPLE_SOURCE["source_note"], seeded_at),
            ("아시아나CC", "정식 골프장(18홀)", "충청권", "충북", "진천", "충북 진천군 백곡면 배티로 818-105", 36.9499, 127.5140, 4.3, 610, "", "043-539-8888", SAMPLE_SOURCE["data_source"], SAMPLE_SOURCE["source_name"], SAMPLE_SOURCE["source_url"], SAMPLE_SOURCE["source_note"], seeded_at),
            ("우정힐스CC", "정식 골프장(18홀)", "충청권", "충남", "천안", "충남 천안시 동남구 목천읍 충절로 1048", 36.7810, 127.1793, 4.6, 820, "", "041-560-9114", SAMPLE_SOURCE["data_source"], SAMPLE_SOURCE["source_name"], SAMPLE_SOURCE["source_url"], SAMPLE_SOURCE["source_note"], seeded_at),
            ("해운대CC", "퍼블릭", "영남권", "부산", "기장", "부산 기장군 정관읍 병산로 57", 35.3277, 129.2147, 4.4, 760, "", "051-720-6000", SAMPLE_SOURCE["data_source"], SAMPLE_SOURCE["source_name"], SAMPLE_SOURCE["source_url"], SAMPLE_SOURCE["source_note"], seeded_at),
            ("가야CC", "퍼블릭", "영남권", "경남", "김해", "경남 김해시 인제로 502", 35.2671, 128.8718, 4.2, 680, "", "055-340-9000", SAMPLE_SOURCE["data_source"], SAMPLE_SOURCE["source_name"], SAMPLE_SOURCE["source_url"], SAMPLE_SOURCE["source_note"], seeded_at),
            ("파인비치GC", "퍼블릭", "호남권", "전남", "해남", "전남 해남군 화원면 시아로 224", 34.5759, 126.4370, 4.7, 530, "", "061-530-1100", SAMPLE_SOURCE["data_source"], SAMPLE_SOURCE["source_name"], SAMPLE_SOURCE["source_url"], SAMPLE_SOURCE["source_note"], seeded_at),
            ("골프존카운티 선운", "퍼블릭", "호남권", "전북", "고창", "전북 고창군 아산면 운곡로 418", 35.5130, 126.6161, 4.3, 490, "", "063-560-3000", SAMPLE_SOURCE["data_source"], SAMPLE_SOURCE["source_name"], SAMPLE_SOURCE["source_url"], SAMPLE_SOURCE["source_note"], seeded_at),
            ("잠실 파3 골프클럽", "파3", "수도권", "서울", "송파", "서울 송파구 올림픽로 424", 37.5208, 127.1210, 4.1, 220, "", "02-420-9999", SAMPLE_SOURCE["data_source"], SAMPLE_SOURCE["source_name"], SAMPLE_SOURCE["source_url"], SAMPLE_SOURCE["source_note"], seeded_at),
            ("동래 인도우 연습장", "인도우 연습장", "영남권", "부산", "동래", "부산 동래구 명륜로 112", 35.2044, 129.0789, 4.0, 185, "", "051-558-7000", SAMPLE_SOURCE["data_source"], SAMPLE_SOURCE["source_name"], SAMPLE_SOURCE["source_url"], SAMPLE_SOURCE["source_note"], seeded_at),
            ("강남 스크린골프 연습장", "스크린골프 연습장", "수도권", "서울", "강남", "서울 강남구 테헤란로 152", 37.5013, 127.0396, 4.2, 340, "", "02-552-8000", SAMPLE_SOURCE["data_source"], SAMPLE_SOURCE["source_name"], SAMPLE_SOURCE["source_url"], SAMPLE_SOURCE["source_note"], seeded_at),
        ]
        cur.executemany(
            """
            INSERT INTO golf_course
            (name, course_type, is_operating, region_group, region, city, address, lat, lng, rating, review_count, website, phone, data_source, source_name, source_url, source_note, source_updated_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            [(row[0], row[1], 1, *row[2:]) for row in courses],
        )

    # 기존 데이터에 대해 이름 기반 유형 분류를 동기화한다.
    for name, course_type in COURSE_TYPE_BY_NAME.items():
        cur.execute(
            "UPDATE golf_course SET course_type = ? WHERE name = ?",
            (course_type, name),
        )

        # 2025-01 ~ 2026-12 월별 가격 샘플을 생성한다
        course_ids = [row[0] for row in cur.execute("SELECT id FROM golf_course ORDER BY id").fetchall()]
        for cid in course_ids:
            base = 140000 + (cid * 7000)
            for year in [2025, 2026]:
                for month in range(1, 13):
                    ym = f"{year}-{month:02d}"
                    seasonal = 25000 if month in [4, 5, 9, 10] else (10000 if month in [6, 7, 8] else -5000)
                    weekday = base + seasonal
                    weekend = weekday + 50000
                    cur.execute(
                        "INSERT OR IGNORE INTO monthly_price (course_id, year_month, weekday_price, weekend_price) VALUES (?, ?, ?, ?)",
                        (cid, ym, weekday, weekend),
                    )

    db.commit()
    db.close()


@app.route("/")
def home():
    """메인 검색 페이지를 렌더링한다."""
    client_id = get_env_value("NAVER_MAP_CLIENT_ID")
    return render_template(
        "index.html",
        naver_map_client_id=client_id,
        naver_map_enabled=bool(client_id),
    )


@app.route("/mypage")
def my_page():
    """개인 비서 My Page를 렌더링한다."""
    return render_template("mypage.html")


@app.route("/favicon.ico")
def favicon():
    """브라우저 favicon 요청에 대해 204를 반환한다."""
    return ("", 204)


@app.route("/api/regions")
def get_regions():
    """권역/지역/시 목록을 반환한다."""
    db = get_db()
    placeholders = ",".join(["?"] * len(HIDDEN_COURSE_TYPES))
    rows = db.execute(
        f"SELECT DISTINCT region_group, region, city FROM golf_course WHERE is_operating = 1 AND course_type NOT IN ({placeholders}) ORDER BY region_group, region, city",
        tuple(HIDDEN_COURSE_TYPES),
    ).fetchall()

    result = {}
    for row in rows:
        gname = row["region_group"]
        rname = row["region"]
        cname = row["city"]
        if gname not in result:
            result[gname] = {}
        if rname not in result[gname]:
            result[gname][rname] = []
        result[gname][rname].append(cname)

    return jsonify(result)


@app.route("/api/courses")
def get_courses():
    """필터와 정렬 조건에 맞는 골프장 목록을 반환한다."""
    region_group = request.args.get("region_group", "")    # 권역 그룹 필터 (예: 수도권, 영남권)
    region = request.args.get("region", "")                # 지역 필터 (예: 서울/경기, 부산)
    city = request.args.get("city", "")                    # 시 필터 (예: 고양, 기장)
    course_type = request.args.get("course_type", "")      # 골프장 유형 필터 (예: 정식 골프장(18홀), 퍼블릭, 파3)
    year_month = request.args.get("year_month", date.today().strftime("%Y-%m")) # 가격 조회 연월 (미지정 시 현재 연월)
    sort_by = request.args.get("sort_by", "distance")      # distance, price, rating
    order = request.args.get("order", "asc")               # asc, desc

    db = get_db()

    placeholders = ",".join(["?"] * len(HIDDEN_COURSE_TYPES))
    query = f"""
                SELECT c.*, p.weekday_price, p.weekend_price
        FROM golf_course c
                LEFT JOIN monthly_price p ON c.id = p.course_id AND p.year_month = ?
                WHERE c.is_operating = 1
                    AND c.course_type NOT IN ({placeholders})
    """
    params = [year_month, *tuple(HIDDEN_COURSE_TYPES)]

    if region_group:
        query += " AND c.region_group = ?"
        params.append(region_group)
    if region:
        query += " AND c.region = ?"
        params.append(region)
    if city:
        query += " AND c.city = ?"
        params.append(city)
    if course_type:
        query += " AND c.course_type = ?"
        params.append(course_type)

    rows = db.execute(query, params).fetchall()

    items = []
    for row in rows:
        distance = haversine_km(CENTER_LAT, CENTER_LNG, row["lat"], row["lng"])
        items.append(
            {
                "id": row["id"],    # DB 고유 ID를 그대로 반환한다 (병합 키로도 활용)
                "name": row["name"], #  골프장 이름
                "course_type": row["course_type"],  # 골프장 유형 (정식 골프장(18홀), 퍼블릭, 파3 등)
                "is_operating": bool(row["is_operating"]), # 실제 운영 여부 (1 또는 0이 아닌 True/False로 반환)
                "region_group": row["region_group"], # 권역 그룹 (수도권, 영남권 등)
                "region": row["region"], # 지역 (서울/경기, 부산 등)
                "city": row["city"], # 시 (고양, 기장 등)
                "address": row["address"], # 주소 (도로명 주소)
                "lat": row["lat"], # 위도
                "lng": row["lng"], # 경도
                "rating": row["rating"], # 평점 (0.0 ~ 5.0)
                "review_count": row["review_count"], # 리뷰 수
                "weekday_price": row["weekday_price"] if row["weekday_price"] is not None else 0, # 평일 가격
                "weekend_price": row["weekend_price"] if row["weekend_price"] is not None else 0, # 주말 가격
                "price_year_month": year_month, # 가격 기준 연월 (monthly_price.year_month)
                "distance_km": round(distance, 2), # 중심지로부터의 거리 (km)
                "phone": row["phone"],     # 전화번호
                "website": row["website"], # 웹사이트
                "data_source": row["data_source"], # 데이터 출처
                "source_name": row["source_name"], # 출처 이름
                "source_url": row["source_url"],   # 출처 URL
                "source_note": row["source_note"], # 출처 비고
                "source_updated_at": row["source_updated_at"], # 출처 최종 업데이트 시각
                "operator_name": row["operator_name"] if "operator_name" in row.keys() else "", # 운영자 이름
                "total_area_sqm": row["total_area_sqm"] if "total_area_sqm" in row.keys() else "", # 총 면적 (제곱미터)
                "hole_count": row["hole_count"] if "hole_count" in row.keys() else None, # 홀 수
                "detail_type": row["detail_type"] if "detail_type" in row.keys() else "", # 상세 유형
            }
        )

    # 동일 시설이 여러 출처에 존재하면 네이버 우선 > OSM 후순위로 병합한다.
    # 이름이 없는 경우에는 ID 기반 키로 병합한다 (예: 네이버에 이름이 없고 OSM에 이름이 있는 경우 OSM 데이터를 우선한다).
    # 이름과 주소가 모두 없는 경우에는 출처 우선순위만으로 병합한다 (예: 네이버와 OSM 모두 이름과 주소가 없는 경우 네이버 데이터를 우선한다).
    # 이름이 같지만 주소가 다른 경우에는 출처 우선순위 > 주소 존재 여부 > 리뷰 수 순으로 병합한다 (예: 네이버와 OSM 모두 이름이 같은데 네이버는 주소가 있고 OSM은 주소가 없는 경우 네이버 데이터를 우선한다).
    merged = {}
    for item in items:
        key = normalize_name_key(item["name"])
        if not key:
            key = f"id:{item['id']}"

        existing = merged.get(key)
        if not existing:
            merged[key] = item
            continue

        candidate_score = (
            source_priority(item),
            1 if item.get("address") and item.get("address") != "주소 정보 없음" else 0,
            int(item.get("review_count") or 0),
        )
        existing_score = (
            source_priority(existing),
            1 if existing.get("address") and existing.get("address") != "주소 정보 없음" else 0,
            int(existing.get("review_count") or 0),
        )

        if candidate_score > existing_score:
            merged[key] = item


# 병합된 결과를 정렬 조건에 따라 정렬한다 (기본값: 거리 오름차순). 가격은 낮은 순으로, 평점은 높은 순으로 정렬한다.
# 예: sort_by=price&order=asc -> 가격 낮은 순, sort_by=rating&order=desc -> 평점 높은 순
# 거리 정렬은 가까운 순이 기본이므로 order=asc가 가까운 순, order=desc가 먼 순이 된다. 가격과 평점은 일반적인 기대와 일치하도록 order=asc가 낮은 순/높은 순이 되도록 구현한다.

    items = list(merged.values())

    reverse = order == "desc"
    if sort_by == "rating":
        items.sort(key=lambda x: x["rating"], reverse=not reverse)
    elif sort_by == "price":
        items.sort(key=lambda x: x["weekday_price"], reverse=reverse)
    else:
        items.sort(key=lambda x: x["distance_km"], reverse=reverse)

    return jsonify(
        {
            "center": {"name": "한화장교빌딩", "lat": CENTER_LAT, "lng": CENTER_LNG},
            "year_month": year_month,
            "count": len(items),
            "course_types": [t for t in COURSE_TYPE_ORDER if t not in HIDDEN_COURSE_TYPES],
            "items": items,
        }
    )


@app.route("/api/visited", methods=["GET"])
def get_visited_records():
    """My Page의 방문 기록 목록을 반환한다."""
    db = get_db()
    rows = db.execute(
        """
        SELECT v.id, v.user_name, v.visited_date, v.score, v.memo, v.companion,
               c.name AS course_name, c.city, c.region
        FROM visited_record v
        JOIN golf_course c ON v.course_id = c.id
        ORDER BY v.visited_date DESC, v.id DESC
        """
    ).fetchall()

    return jsonify([dict(row) for row in rows])


@app.route("/api/visited", methods=["POST"])
def create_visited_record():
    """My Page에 방문 기록을 저장한다."""
    payload = request.get_json(silent=True)

    try:
        normalized = validate_visited_payload(payload)
    except ValueError as exc:
        return jsonify({"message": str(exc)}), 400

    db = get_db()
    course_exists = db.execute(
        "SELECT 1 FROM golf_course WHERE id = ?",
        (normalized["course_id"],),
    ).fetchone()
    if not course_exists:
        return jsonify({"message": "존재하지 않는 course_id입니다."}), 400

    try:
        db.execute(
            """
            INSERT INTO visited_record (user_name, course_id, visited_date, score, memo, companion, created_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                normalized["user_name"],    # 사용자 이름은 필수 입력이지만 빈 문자열도 허용한다 (validate_visited_payload에서 보장된다)
                normalized["course_id"],    # course_id는 필수 입력이므로 검증에서 보장된다
                normalized["visited_date"], # 방문 날짜는 필수 입력이므로 검증에서 보장된다
                normalized["score"],        # 점수는 선택 입력이므로 None도 허용한다
                normalized["memo"],         # 메모는 선택 입력이므로 빈 문자열도 허용한다
                normalized["companion"],    # 동반자 정보도 함께 저장한다
                now_iso(),
            ),
        )
    except sqlite3.IntegrityError:
        return jsonify({"message": "방문 기록 저장 중 무결성 오류가 발생했습니다."}), 400
    db.commit()

    return jsonify({"message": "방문 기록이 저장되었습니다."})


@app.route("/api/visited/<int:visit_id>", methods=["PUT"])
def update_visited_record(visit_id):
    """기존 방문 기록을 수정한다."""
    payload = request.get_json(silent=True)

    try:
        normalized = validate_visited_payload(payload)
    except ValueError as exc:
        return jsonify({"message": str(exc)}), 400

    db = get_db()
    existing = db.execute(
        "SELECT id, course_id FROM visited_record WHERE id = ?",
        (visit_id,),
    ).fetchone()
    if not existing:
        return jsonify({"message": "수정할 방문 기록이 없습니다."}), 404

    # 레코드 이동 방지: 방문 기록은 기존 골프장(course_id)을 유지한다.
    if int(existing["course_id"]) != int(normalized["course_id"]):
        return jsonify({"message": "course_id는 변경할 수 없습니다."}), 400

    db.execute(
        """
        UPDATE visited_record
        SET user_name = ?,
            visited_date = ?,
            score = ?,
            memo = ?,
            companion = ?
        WHERE id = ?
        """,
        (
            normalized["user_name"],
            normalized["visited_date"],
            normalized["score"],
            normalized["memo"],
            normalized["companion"],
            visit_id,
        ),
    )
    db.commit()

    return jsonify({"message": "방문 기록이 수정되었습니다."})


@app.route("/api/visited/<int:visit_id>", methods=["DELETE"])
def delete_visited_record(visit_id):
    """기존 방문 기록을 삭제한다."""
    db = get_db()
    existing = db.execute(
        "SELECT id FROM visited_record WHERE id = ?",
        (visit_id,),
    ).fetchone()
    if not existing:
        return jsonify({"message": "삭제할 방문 기록이 없습니다."}), 404

    db.execute("DELETE FROM visited_record WHERE id = ?", (visit_id,))
    db.commit()

    return jsonify({"message": "방문 기록이 삭제되었습니다."})


@app.route("/api/course-options")
def get_course_options():
    """선택 박스용 골프장 목록을 반환한다."""
    db = get_db()
    placeholders = ",".join(["?"] * len(HIDDEN_COURSE_TYPES))
    rows = db.execute(
        f"SELECT id, name, city FROM golf_course WHERE is_operating = 1 AND course_type NOT IN ({placeholders}) ORDER BY name",
        tuple(HIDDEN_COURSE_TYPES),
    ).fetchall()
    return jsonify([dict(row) for row in rows])


@app.route("/api/marks", methods=["GET"])
def get_marks():
    """전체 마크 목록을 반환한다 (visited / good / bad)."""
    db = get_db()
    rows = db.execute("SELECT course_id, mark_type FROM course_mark").fetchall()
    return jsonify([{"course_id": r["course_id"], "mark_type": r["mark_type"]} for r in rows])


@app.route("/api/marks", methods=["POST"])
def toggle_mark():
    """마크를 토글한다. 이미 있으면 삭제(OFF), 없으면 추가(ON)."""
    payload = request.get_json(silent=True) or {}
    course_id = payload.get("course_id")
    mark_type = payload.get("mark_type")

    # 입력값 검증
    if not isinstance(course_id, int) or course_id <= 0:
        return jsonify({"error": "course_id는 1 이상의 정수여야 합니다."}), 400
    if mark_type not in ("visited", "good", "bad"):
        return jsonify({"error": "mark_type은 visited/good/bad 중 하나여야 합니다."}), 400

    db = get_db()
    existing = db.execute(
        "SELECT id FROM course_mark WHERE course_id = ? AND mark_type = ?",
        (course_id, mark_type),
    ).fetchone()

    # good/bad는 상호 배타적으로만 선택 가능하다.
    if mark_type in ("good", "bad"):
        opposite_type = "bad" if mark_type == "good" else "good"
        opposite_exists = db.execute(
            "SELECT id FROM course_mark WHERE course_id = ? AND mark_type = ?",
            (course_id, opposite_type),
        ).fetchone()
        if opposite_exists and not existing:
            return jsonify({
                "error": "Good/BAD는 동시에 선택할 수 없습니다.",
                "blocked_by": opposite_type,
            }), 409

    if existing:
        # 이미 존재하면 삭제 (토글 OFF)
        db.execute(
            "DELETE FROM course_mark WHERE course_id = ? AND mark_type = ?",
            (course_id, mark_type),
        )
        db.commit()
        return jsonify({"active": False})

    # 없으면 삽입 (토글 ON)
    db.execute(
        "INSERT INTO course_mark (course_id, mark_type, created_at) VALUES (?, ?, ?)",
        (course_id, mark_type, now_iso()),
    )
    db.commit()
    return jsonify({"active": True})


@app.route("/api/marks/detail")
def get_marks_detail():
    """My Page 즐겨찾기 섹션용 마크 + 골프장 상세를 반환한다."""
    db = get_db()
    rows = db.execute(
        """
        SELECT m.course_id, m.mark_type, m.created_at,
               c.name AS course_name, c.region, c.city, c.course_type
        FROM course_mark m
        JOIN golf_course c ON m.course_id = c.id
        ORDER BY m.created_at DESC
        """
    ).fetchall()
    return jsonify([dict(r) for r in rows])


@app.route("/api/visited-courses")
def get_visited_courses():
    """visited 마크된 골프장 상세 + 전체 마크 상태 + 방문기록을 반환한다."""
    db = get_db()
    # 기준 월: 쿼리 파라미터 없으면 오늘 날짜 기준
    ym = request.args.get("year_month", date.today().strftime("%Y-%m"))

    # visited 마크된 골프장 목록 조회 (월별 가격 LEFT JOIN)
    courses = db.execute(
        """
        SELECT c.*, p.weekday_price, p.weekend_price
        FROM course_mark m
        JOIN golf_course c ON m.course_id = c.id
        LEFT JOIN monthly_price p ON c.id = p.course_id AND p.year_month = ?
        WHERE m.mark_type = 'visited'
        ORDER BY m.created_at DESC
        """,
        (ym,),
    ).fetchall()

    result = []
    for course in courses:
        cid = course["id"]
        # 서버에서 거리 계산
        distance = haversine_km(CENTER_LAT, CENTER_LNG, course["lat"], course["lng"])

        # 이 골프장의 전체 마크 상태 조회
        mark_rows = db.execute(
            "SELECT mark_type FROM course_mark WHERE course_id = ?", (cid,)
        ).fetchall()
        marks = {r["mark_type"]: True for r in mark_rows}

        # 이 골프장의 방문기록 조회 (최신순)
        visit_rows = db.execute(
            """
            SELECT id, visited_date, score, memo, companion, user_name
            FROM visited_record
            WHERE course_id = ?
            ORDER BY visited_date DESC
            """,
            (cid,),
        ).fetchall()

        result.append({
            "id": cid,
            "name": course["name"],
            "course_type": course["course_type"] or "",
            "region": course["region"] or "",
            "city": course["city"] or "",
            "address": course["address"] or "",
            "rating": course["rating"],
            "distance_km": round(distance, 2),
            "weekday_price": course["weekday_price"] if course["weekday_price"] is not None else 0,
            "price_year_month": ym,
            "total_area_sqm": course["total_area_sqm"] or "",
            "hole_count": course["hole_count"],
            "detail_type": course["detail_type"] or "",
            "marks": marks,
            "visits": [dict(v) for v in visit_rows],
        })

    return jsonify(result)


@app.route("/api/visited-courses", methods=["DELETE"])
def delete_visited_courses():
    """선택한 골프장의 방문 기록 묶음을 삭제한다(visited 마크 + 방문기록)."""
    payload = request.get_json(silent=True) or {}
    course_ids = payload.get("course_ids")

    if not isinstance(course_ids, list) or len(course_ids) == 0:
        return jsonify({"error": "course_ids는 1개 이상의 정수 배열이어야 합니다."}), 400

    normalized_ids = []
    for cid in course_ids:
        if not isinstance(cid, int) or cid <= 0:
            return jsonify({"error": "course_ids에는 1 이상의 정수만 포함되어야 합니다."}), 400
        if cid not in normalized_ids:
            normalized_ids.append(cid)

    db = get_db()
    placeholders = ",".join(["?"] * len(normalized_ids))

    db.execute(
        f"DELETE FROM visited_record WHERE course_id IN ({placeholders})",
        tuple(normalized_ids),
    )
    deleted_marks = db.execute(
        f"DELETE FROM course_mark WHERE mark_type = 'visited' AND course_id IN ({placeholders})",
        tuple(normalized_ids),
    ).rowcount
    db.commit()

    return jsonify({"message": "선택한 방문 기록이 삭제되었습니다.", "deleted_count": deleted_marks})


if __name__ == "__main__":
    # Windows에서 Werkzeug 재로더 관련 환경변수가 남아 있을 때 발생하는 실행 오류를 방지한다
    os.environ.pop("WERKZEUG_RUN_MAIN", None)
    os.environ.pop("WERKZEUG_SERVER_FD", None)

    init_db()
    print("GolfSpotKorea 서버 시작: http://127.0.0.1:5100")
    app.run(host="0.0.0.0", port=5100, debug=False, use_reloader=False, threaded=True)
