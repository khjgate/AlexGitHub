#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
2차 명부 파일(CSV/XLSX) 포맷 정정 스크립트
바이너리/손상된 포맷의 파일을 올바른 UTF-8 CSV 및 XLSX 형식으로 변환한다.
"""

import os
import re
import csv
import sys
from typing import List, Tuple, Set
from pathlib import Path

# openpyxl이 없으면 설치 안내
try:
    import openpyxl
    from openpyxl import Workbook
except ImportError:
    print("[ERROR] openpyxl이 필요합니다. 'pip install openpyxl' 실행해주세요.")
    sys.exit(1)

DATA_DIR = str(__import__('pathlib').Path(__file__).resolve().parent.parent / "data")

def detect_file_format(file_path: str) -> str:
    """파일의 포맷을 감지한다."""
    if not os.path.exists(file_path):
        return "not_found"
    
    try:
        with open(file_path, "rb") as f:
            first_bytes = f.read(512)
        
        # XLSX는 ZIP 형식이므로 PK 시그니처 확인
        if first_bytes.startswith(b"PK\x03\x04"):
            return "valid_xlsx"
        
        # PDF 시그니처
        if first_bytes.startswith(b"%PDF"):
            return "pdf"
        
        # 바이너리 감지 (null bytes)
        null_count = first_bytes.count(b"\x00")
        if null_count > 5:
            return "binary_format"
        
        # UTF-16 BOM
        if first_bytes.startswith(b"\xff\xfe") or first_bytes.startswith(b"\xfe\xff"):
            return "utf16_text"
        
        # 일반 텍스트 시도
        try:
            first_bytes.decode("utf-8")
            return "utf8_text"
        except:
            try:
                first_bytes.decode("cp949")
                return "cp949_text"
            except:
                return "unknown_binary"
    
    except Exception as e:
        return f"error: {e}"


def try_read_csv(file_path: str) -> Tuple[List[str], List[List[str]]]:
    """
    CSV 파일 읽기 시도 - 다양한 인코딩과 구분자 시도
    반환: (헤더, 행 목록)
    """
    encodings = ["utf-8", "utf-8-sig", "cp949", "euc-kr", "latin1", "utf-16"]
    delimiters = [",", "\t", ";", "|"]
    
    for encoding in encodings:
        for delimiter in delimiters:
            try:
                with open(file_path, "r", encoding=encoding) as f:
                    reader = csv.reader(f, delimiter=delimiter)
                    rows = list(reader)
                    if not rows:
                        continue
                    
                    # 첫 행을 헤더로 간주
                    headers = rows[0]
                    data_rows = rows[1:]
                    
                    # 유효성 검증 (열 개수 일정)
                    if data_rows:
                        col_count = len(headers)
                        valid_rows = [r for r in data_rows if len(r) == col_count]
                        if len(valid_rows) > 0:
                            print(f"  ✓ 성공: 인코딩={encoding}, 구분자='{delimiter}'")
                            print(f"    헤더: {headers}")
                            print(f"    데이터 행: {len(valid_rows)}/{len(data_rows)}")
                            return headers, valid_rows
            except Exception as e:
                continue
    
    return [], []


def try_read_xlsx(file_path: str) -> Tuple[List[str], List[List[str]]]:
    """XLSX 파일 읽기 시도"""
    try:
        wb = openpyxl.load_workbook(file_path)
        ws = wb.active
        
        rows = []
        for row in ws.iter_rows(values_only=True):
            if row:
                rows.append([str(v) if v is not None else "" for v in row])
        
        if not rows:
            return [], []
        
        headers = rows[0]
        data_rows = rows[1:]
        print(f"  ✓ XLSX 읽기 성공")
        print(f"    헤더: {headers}")
        print(f"    데이터 행: {len(data_rows)}")
        return headers, data_rows
    
    except Exception as e:
        print(f"  ✗ XLSX 읽기 실패: {e}")
        return [], []


def normalize_golf_names(headers: List[str], rows: List[List[str]]) -> List[str]:
    """
    골프장명 컬럼 찾기 및 정규화
    """
    # 가능한 골프장명 컬럼명들 (순서대로 우선)
    possible_names = [
        "name", "golf_name", "골프장명", "업소명", "시설명", "명칭", "코스명",
        "golfname", "course_name", "course", "facility_name"
    ]
    
    # 헤더에서 골프장명 컬럼 찾기
    golf_name_idx = None
    for col_name in possible_names:
        for i, header in enumerate(headers):
            if header.lower() == col_name.lower():
                golf_name_idx = i
                break
        if golf_name_idx is not None:
            break
    
    if golf_name_idx is None:
        # 부분 일치 기반 탐지 (예: 업소명, 코스명, 시설명칭 등)
        fuzzy_keywords = ["골프", "코스", "시설", "업소", "name", "course"]
        for i, header in enumerate(headers):
            lower_header = header.lower()
            if any(keyword in lower_header for keyword in fuzzy_keywords):
                golf_name_idx = i
                print(f"  [INFO] 부분 일치 컬럼 감지: {header} (인덱스 {i})")
                break

    if golf_name_idx is None:
        print(f"  [WARN] 골프장명 컬럼을 찾을 수 없습니다. 첫 번째 컬럼 사용")
        golf_name_idx = 0
    
    print(f"  사용 컬럼: {headers[golf_name_idx]} (인덱스 {golf_name_idx})")
    
    names = set()
    for row in rows:
        if golf_name_idx < len(row):
            name = str(row[golf_name_idx]).strip()
            if name and name.lower() not in ["n/a", "none", ""]:
                names.add(name)
    
    return sorted(list(names))


def save_as_utf8_csv(file_path: str, headers: List[str], rows: List[List[str]]) -> str:
    """UTF-8 CSV로 저장"""
    base, ext = os.path.splitext(file_path)
    if base.endswith("_fixed"):
        output_path = f"{base}{ext if ext.lower() == '.csv' else '.csv'}"
    else:
        output_path = f"{base}_fixed.csv"
    
    try:
        with open(output_path, "w", encoding="utf-8", newline="") as f:
            writer = csv.writer(f)
            writer.writerow(headers)
            writer.writerows(rows)
        
        print(f"  ✓ UTF-8 CSV 저장: {os.path.basename(output_path)}")
        return output_path
    except Exception as e:
        print(f"  ✗ CSV 저장 실패: {e}")
        return None


def save_as_xlsx(file_path: str, headers: List[str], rows: List[List[str]]) -> str:
    """XLSX로 저장"""
    base, ext = os.path.splitext(file_path)
    if base.endswith("_fixed"):
        output_path = f"{base}.xlsx"
    else:
        output_path = f"{base}_fixed.xlsx"
    
    try:
        wb = Workbook()
        ws = wb.active
        
        # 헤더 저장
        ws.append(headers)
        
        # 데이터 저장
        for row in rows:
            ws.append(row)
        
        # 자동 열 너비 조정
        for col in ws.columns:
            max_length = 0
            col_letter = col[0].column_letter
            for cell in col:
                try:
                    if len(str(cell.value)) > max_length:
                        max_length = len(str(cell.value))
                except:
                    pass
            ws.column_dimensions[col_letter].width = min(max_length + 2, 50)
        
        wb.save(output_path)
        print(f"  ✓ XLSX 저장: {os.path.basename(output_path)}")
        return output_path
    except Exception as e:
        print(f"  ✗ XLSX 저장 실패: {e}")
        return None


def fix_secondary_registry_files():
    """2차 명부 파일들 정정"""
    if not os.path.isdir(DATA_DIR):
        print(f"[ERROR] {DATA_DIR} 디렉토리가 없습니다.")
        return
    
    csv_files = []
    xlsx_files = []
    
    # 파일 탐색
    for name in os.listdir(DATA_DIR):
        lower = name.lower()
        if not lower.startswith("vworld_golf_"):
            continue

        # 이미 정정된 결과물은 입력 대상으로 재처리하지 않는다.
        if "_fixed" in lower:
            continue
        
        full_path = os.path.join(DATA_DIR, name)
        if lower.endswith(".csv"):
            csv_files.append(full_path)
        elif lower.endswith(".xlsx"):
            xlsx_files.append(full_path)
    
    if not csv_files and not xlsx_files:
        print("[WARN] 2차 명부 파일이 없습니다.")
        return
    
    all_golf_names: Set[str] = set()
    
    # CSV 파일 처리
    print("\n=== CSV 파일 처리 ===")
    for csv_file in sorted(csv_files):
        print(f"\n📄 {os.path.basename(csv_file)}")
        fmt = detect_file_format(csv_file)
        print(f"  포맷 감지: {fmt}")
        
        headers, rows = try_read_csv(csv_file)
        if headers and rows:
            golf_names = normalize_golf_names(headers, rows)
            all_golf_names.update(golf_names)
            print(f"  추출된 골프장명: {len(golf_names)}개")
            
            # UTF-8 CSV로 저장
            save_as_utf8_csv(csv_file, headers, rows)
            
            # XLSX로도 저장
            save_as_xlsx(csv_file, headers, rows)
        else:
            print(f"  ✗ 파일 읽기 실패")
    
    # XLSX 파일 처리
    print("\n=== XLSX 파일 처리 ===")
    for xlsx_file in sorted(xlsx_files):
        print(f"\n📊 {os.path.basename(xlsx_file)}")
        fmt = detect_file_format(xlsx_file)
        print(f"  포맷 감지: {fmt}")
        
        headers, rows = try_read_xlsx(xlsx_file)
        if headers and rows:
            golf_names = normalize_golf_names(headers, rows)
            all_golf_names.update(golf_names)
            print(f"  추출된 골프장명: {len(golf_names)}개")
            
            # UTF-8 CSV로 저장
            save_as_utf8_csv(xlsx_file, headers, rows)
            
            # XLSX로도 다시 저장
            save_as_xlsx(xlsx_file, headers, rows)
        else:
            print(f"  ✗ 파일 읽기 실패")
    
    # 최종 요약
    print("\n=== 최종 요약 ===")
    print(f"총 추출된 고유 골프장명: {len(all_golf_names)}개")
    print(f"\n추가된 파일:")
    print(f"  • *_fixed.csv (UTF-8 CSV 형식)")
    print(f"  • *_fixed.xlsx (올바른 XLSX 형식)")
    print(f"\n다음 단계:")
    print(f"  1. 생성된 파일들이 올바른 형식인지 확인")
    print(f"  2. 원본 파일을 백업 후 _fixed 파일로 교체 (또는 파일명 변경)")
    print(f"  3. 'python refresh_all_data.py'를 다시 실행하여 데이터 재로드")


if __name__ == "__main__":
    print("=" * 60)
    print("2차 명부 파일 정정 도구")
    print("=" * 60)
    fix_secondary_registry_files()
