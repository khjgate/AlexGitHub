# 🏌️ GolfSpotKorea

> **나의 코스를 기록하고 도전한다**
>
> 한국 전역의 골프장을 검색, 비교, 관리하는 통합 플랫폼

[![Python](https://img.shields.io/badge/Python-3.9+-3776ab.svg?style=flat-square)](https://www.python.org/)
[![Flask](https://img.shields.io/badge/Flask-3.0+-000000.svg?style=flat-square)](https://flask.palletsprojects.com/)

---

## 📋 개요

**GolfSpotKorea**는 한국의 모든 골프장을 한눈에 검색하고 비교할 수 있는 웹 애플리케이션입니다.

### 주요 기능

- 🗺️ **네이버 지도 통합** - 실시간 위치 기반 골프장 검색
- 🔍 **필터링 & 정렬** - 권역, 지역, 유형별 상세 검색
- 💰 **월별 가격 비교** - 주중/주말 가격 조회 및 비교
- ⭐ **My Page** - 방문 기록 관리 및 즐겨찾기
- 📊 **상세 정보** - 평점, 리뷰, 연락처, 웹사이트 등
- 📈 **데이터 출처 표시** - 네이버 API, OSM, 샘플 데이터 구분

---

## 🛠️ 기술 스택

### Backend
- **Flask** 3.0+ - 경량 웹 프레임워크
- **SQLite3** - 골프장 및 가격 데이터 저장
- **Python 3.9+** - 백엔드 로직

### Frontend
- **HTML5 / CSS3** - 반응형 UI
- **Vanilla JavaScript** - 클라이언트 로직
- **Naver Map API** - 지도 시각화

### 데이터 소스
- Naver Local API
- OpenStreetMap (Overpass API)
- 공식 골프장 레지스트리

---

## 📦 설치 및 실행

### 사전 요구사항

```bash
# Python 3.9 이상
python --version

# pip 패키지 매니저
pip --version
```

### 설치 단계

**1. 저장소 클론**
```bash
git clone https://github.com/khjgate/AlexGitHub.git
cd GolfSpotKorea
```

**2. 가상 환경 생성**
```bash
python -m venv venv

# Windows
venv\Scripts\activate

# macOS/Linux
source venv/bin/activate
```

**3. 의존성 설치**
```bash
pip install -r requirements.txt
```

**4. 환경변수 설정**
```bash
# .env 파일 생성 (프로젝트 루트)
NAVER_MAP_CLIENT_ID=your_naver_client_id_here
```

[Naver Cloud Platform](https://www.ncloud.com)에서 Map API 클라이언트 ID를 발급받으세요.

**5. 서버 실행**
```bash
python app.py
```

브라우저에서 접속: **http://127.0.0.1:5100**

---

## 📁 프로젝트 구조

```
GolfSpotKorea/
├── app.py                      # Flask 메인 애플리케이션
├── env_loader.py              # 환경변수 로더
├── operating_filter.py         # 골프장 운영 상태 필터
├── requirements.txt            # Python 의존성
├── .gitignore                 # Git 무시 파일
├── README.md                  # 이 파일
│
├── templates/                 # HTML 템플릿
│   ├── index.html            # 메인 검색 페이지
│   └── mypage.html           # 개인 페이지
│
├── static/                    # 정적 파일
│   ├── style.css             # 스타일시트
│   ├── index.js              # 검색 페이지 로직
│   ├── mypage.js             # My Page 로직
│   ├── naver-map-loader.js   # 네이버 지도 로더
│   └── script.js             # 공통 유틸리티
│
├── data/                      # 데이터 파일
│   └── *.csv                 # 골프장 데이터
│
└── golfspot.db               # SQLite 데이터베이스 (자동 생성)
```

---

## 🗄️ 데이터베이스 스키마

### golf_course 테이블
```
- 골프장 기본 정보 (이름, 주소, 좌표)
- 골프장 유형 (정식 18홀, 퍼블릭, 파3 등)
- 평점, 리뷰 수, 연락처, 웹사이트
- 데이터 출처 정보
```

### monthly_price 테이블
```
- 월별 주중/주말 가격
- 범위: 2025-01 ~ 2026-12
```

### visited_record 테이블
```
- 사용자 방문 기록
- 방문 날짜, 스코어, 메모, 동반자
```

### course_mark 테이블
```
- ⭐ 가본곳 (visited)
- ❤️ 좋아요 (good)
- 👎 싫어요 (bad)
```

---

## 🌐 Naver Map API 설정

1. [Naver Cloud Platform](https://www.ncloud.com) 가입
2. Console → Application → 새 애플리케이션 생성
3. 서비스: **Maps** 선택
4. **Client ID** 복사 후 `.env` 파일에 저장

---

## 📝 사용 예시

### 1️⃣ 골프장 검색
- 권역, 지역, 시 선택
- 정렬 기준 (거리/가격/평점) 선택
- 조회 버튼 클릭

### 2️⃣ 방문 기록 추가
- 골프장 목록에서 ⭐ 클릭
- My Page에서 상세 기록 추가/수정

### 3️⃣ Good/Bad 평가
- ❤️ (좋아요) 또는 👎 (싫어요) 선택
- Good/Bad는 상호 배타적

---

## 🎯 향후 계획

- [ ] 사용자 인증 (회원가입/로그인)
- [ ] 클라우드 데이터베이스 마이그레이션
- [ ] 모바일 앱 개발
- [ ] 실시간 알림 기능
- [ ] 커뮤니티 게시판
- [ ] 라운드 통계 분석

---

## 👨‍💻 작성자

[@khjgate](https://github.com/khjgate)

---

**마지막 업데이트**: 2026년 3월 27일
- 실제 데이터로 전환하려면 아래 수집 스크립트 중 하나를 실행해 DB를 갱신하면 됩니다.

## 보안/TLS 설정

- 시큐어코딩 및 CP/SP/보안 표준, TLS 운영 기준은 CodeInspection 프로젝트에서 중앙 관리합니다.
	- 정책 문서: [CodeInspection README](../CodeInspection/README.md)
	- 규칙 문서: [CodeInspection 시큐어코딩 규칙](../CodeInspection/docs/SecureCodingRules.md)

## 실행

1. 의존성 설치

```bash
pip install -r requirements.txt
```

2. 네이버 지도 API 키 설정

- 환경변수 `NAVER_MAP_CLIENT_ID` 설정
- 미설정 시 지도 로드는 실패하고 안내 메시지가 표시됩니다.

3. 서버 실행

```bash
python app.py
```

### 전국 골프장 수집 파이프라인 (권장)

DB 초기화 후 `data/` 폴더의 마스터 CSV를 우선 적재합니다.

- 기본 실행: VWorld 명부 동기화 → 마스터 CSV 적재 → 요약
- 선택 실행: `RUN_NAVER_ENRICH=1` 설정 시 네이버 보강(좌표/평점 갱신) 추가

```bash
python scripts/refresh_all_data.py
```

```bash
set RUN_NAVER_ENRICH=1
python scripts/refresh_all_data.py
```

### (선택) 네이버 로컬 검색 기반 단독 수집

```bash
set NAVER_SEARCH_CLIENT_ID=발급받은_클라이언트_ID
set NAVER_SEARCH_CLIENT_SECRET=발급받은_클라이언트_SECRET
python scripts/collect_naver_local_golf_courses.py
```

- 저장 출처: `Naver Local Search API`
- 용도: 네이버 검색 결과 기반 후보지 보강

> OSM Overpass 수집은 현재 미반영입니다 (`archive/collect_osm_golf_courses.py`).

4. 접속

- 메인: http://localhost:5100
- 마이페이지: http://localhost:5100/mypage
