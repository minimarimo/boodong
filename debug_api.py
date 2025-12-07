import requests
import yaml
from urllib.parse import unquote
import os

# 1. 설정 로드
try:
    with open('ETC/api-key.yml', 'r', encoding='utf-8') as f:
        keys = yaml.safe_load(f)
    with open('ETC/config.yml', 'r', encoding='utf-8') as f:
        config = yaml.safe_load(f)
except Exception as e:
    print(f"설정 파일 읽기 실패: {e}")
    exit()

service_key = keys.get('gov_data')
if not service_key:
    print("API Key가 없습니다.")
    exit()

# 2. 요청 준비 (분당구 정자동, 2024년 11월)
url = "http://apis.data.go.kr/1613000/RTMSDataSvcAptTradeDev/getRTMSDataSvcAptTradeDev"
params = {
    'serviceKey': unquote(service_key), # 디코딩 처리
    'pageNo': '1',
    'numOfRows': '5',    # 5개만 조회
    'LAWD_CD': '41135',  # 성남시 분당구
    'DEAL_YMD': '202411' # 2024년 11월
}

print(f"--- [REQUEST] URL: {url} ---")
print(f"--- [REQUEST] Key(Decoded): {params['serviceKey'][:10]}... ---")

try:
    response = requests.get(url, params=params, timeout=10)
    print(f"--- [RESPONSE] Status: {response.status_code} ---")

    # 3. 결과 출력 (앞부분 1000자만)
    print("\n[Raw XML Output Start]")
    print(response.text[:1000])
    print("[Raw XML Output End]\n")

except Exception as e:
    print(f"요청 실패: {e}")
