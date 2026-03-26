#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import csv
import os

DATA_DIR = str(__import__('pathlib').Path(__file__).resolve().parent.parent / "data")
csv_file = os.path.join(DATA_DIR, "vworld_golf_20221231.csv")

print("=== CSV 파일 내용 검사 ===\n")

with open(csv_file, "r", encoding="cp949") as f:
    reader = csv.reader(f)
    headers = next(reader)
    
    print("헤더:")
    for i, h in enumerate(headers):
        print(f"  {i}: {h}")
    
    print("\n처음 3개 행:")
    for row_idx, row in enumerate(reader):
        if row_idx >= 3:
            break
        print(f"\n행 {row_idx+1}:")
        for col_idx, cell in enumerate(row):
            print(f"  [{col_idx}] {headers[col_idx]}: {cell[:60]}")

# 골프장명 컬럼 추출 후 저장
print("\n\n=== 골프장명 추출 ===")
golf_names = []
with open(csv_file, "r", encoding="cp949") as f:
    reader = csv.reader(f)
    headers = next(reader)
    
    # "업소명" 컬럼 찾기
    golf_name_idx = None
    for i, h in enumerate(headers):
        if h.strip() in ["업소명", "이름", "golf_name"]:
            golf_name_idx = i
            break
    
    if golf_name_idx is None:
        golf_name_idx = 1  # 두 번째 컬럼 기본값
    
    print(f"사용 컬럼: {headers[golf_name_idx]} (인덱스 {golf_name_idx})")
    
    for row in reader:
        if golf_name_idx < len(row):
            name = row[golf_name_idx].strip()
            if name:
                golf_names.append(name)
    
    print(f"추출된 골프장명: {len(golf_names)}개")
    print("\n처음 20개:")
    for name in golf_names[:20]:
        print(f"  - {name}")
