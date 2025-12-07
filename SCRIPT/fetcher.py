import os
import requests
import pandas as pd
import xml.etree.ElementTree as ET
import logging
from urllib.parse import unquote

class RealEstateFetcher:
    def __init__(self, config, api_keys):
        self.config = config
        self.api_keys = api_keys
        self.logger = logging.getLogger("Manager.Fetcher")
        self.mode = config['project'].get('mode', 'dev')

    def get_apt_transaction_data(self, lawd_cd, deal_ym):
        if self.mode == 'prod':
            return self._fetch_from_api(lawd_cd, deal_ym)
        else:
            self.logger.info(f"[DEV] Returning MOCK data for {lawd_cd}")
            return self._generate_mock_data()

    def _fetch_from_api(self, lawd_cd, deal_ym):
        service_key = self.api_keys.get('gov_data')
        base_url = self.config['api']['molit_url']

        if not service_key or "decoding-key" in service_key:
            self.logger.error("Invalid Public Data API Key.")
            return None

        decoded_key = unquote(service_key)

        params = {
            'serviceKey': decoded_key,
            'pageNo': '1',
            'numOfRows': '200',
            'LAWD_CD': lawd_cd,
            'DEAL_YMD': deal_ym
        }

        headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36'
        }

        try:
            self.logger.info(f"[API] Requesting Data: {lawd_cd} / {deal_ym}")
            response = requests.get(base_url, params=params, headers=headers, timeout=30)

            if response.status_code != 200:
                self.logger.error(f"[API] Connection Failed: {response.status_code}")
                return None

            return self._parse_xml_response(response.content)

        except Exception as e:
            self.logger.error(f"[API] Critical Error: {e}")
            return None

    def _parse_xml_response(self, xml_bytes):
        """XML 응답을 Pandas DataFrame으로 변환 (English Tag Version)"""
        try:
            root = ET.fromstring(xml_bytes)

            # 결과 코드 확인
            result_code = root.findtext('.//resultCode')
            result_msg = root.findtext('.//resultMsg')

            if result_code and result_code not in ['00', '000']:
                self.logger.error(f"[API Error] Code: {result_code}, Msg: {result_msg}")
                return pd.DataFrame()

            items = root.findall('.//item')
            if not items:
                self.logger.warning(f"[API] No <item> tags found. (Code: {result_code})")
                return pd.DataFrame()

            data = []

            for item in items:
                try:
                    # [수정됨] 영어 태그 이름 사용 (aptNm, dealAmount 등)
                    amount_raw = item.findtext('dealAmount') # 거래금액
                    if not amount_raw: continue

                    amount_str = amount_raw.strip().replace(',', '')

                    # 날짜 조합 (년/월/일)
                    year = item.findtext('dealYear')
                    month = item.findtext('dealMonth')
                    day = item.findtext('dealDay')
                    date_str = f"{year}-{month.zfill(2)}-{day.zfill(2)}"

                    row = {
                        '아파트': item.findtext('aptNm', 'Unknown'),         # aptNm
                        '거래금액': int(amount_str),                          # dealAmount
                        '전용면적': float(item.findtext('excluUseAr', '0')),  # excluUseAr
                        '층': int(item.findtext('floor', '0')),               # floor
                        '건축년도': int(item.findtext('buildYear', '0')),      # buildYear
                        '법정동': item.findtext('umdNm', '').strip(),          # umdNm
                        '일': date_str                                        # Date Combined
                    }
                    data.append(row)

                except Exception:
                    continue

            df = pd.DataFrame(data)
            return df

        except Exception as e:
            self.logger.error(f"[Parser] XML Parsing Error: {e}")
            return pd.DataFrame()

    def _generate_mock_data(self):
        data = {
            '아파트': ['파크뷰', '아이파크'],
            '거래금액': [150000, 125000],
            '전용면적': [84.9, 84.5],
            '층': [15, 7],
            '건축년도': [2004, 2003],
            '법정동': ['정자동'] * 2,
            '일': ['2024-12-01', '2024-12-05']
        }
        return pd.DataFrame(data)
