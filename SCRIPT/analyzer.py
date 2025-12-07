import os
import logging
import pandas as pd
from anthropic import Anthropic
import requests

class RealEstateAnalyzer:
    def __init__(self, config, api_keys):
        self.config = config
        self.logger = logging.getLogger("Manager.Analyzer")

        raw_key = api_keys.get('anthropic', '')
        if not raw_key or "sk-" not in raw_key:
            self.anthropic = None
        else:
            self.anthropic = Anthropic(api_key=raw_key)

        self.model_name = config['analysis'].get('model', "claude-3-5-sonnet-latest")
        self.pplx_key = api_keys.get('perplexity')

        self.user_prefs = config.get('user_preferences', {})
        self.max_budget = int(self.user_prefs.get('max_budget', 2000000))
        self.min_area = self.user_prefs.get('min_area', 0)
        self.strategy = self.user_prefs.get('strategy', 'real')

    def calculate_quant_score(self, df):
        """
        [점수 산정 로직 수정]
        평균가가 아니라 '최소 진입 가능 가격'을 기준으로 필터링합니다.
        """
        if df.empty: return 0
        try:
            # 1. 진입 가능성 체크 (Availability)
            # 해당 지역에서 가장 싼 거래가 내 예산의 110% 이내라면 "도전 가능"으로 간주
            min_price = df['거래금액'].min()
            entry_barrier = self.max_budget * 1.1

            if min_price > entry_barrier:
                # 이 지역은 가장 싼 것도 내 예산보다 10% 이상 비쌈 -> 과감히 포기
                return 0

            # 2. 시장 점수 (Market Score)
            # 진입 가능하다면, 거래량과 모멘텀으로 점수 매김
            tx_count = len(df)
            liquidity_score = min(tx_count / 2, 60) # 거래량 비중 상향 (유동성 중요)

            # 모멘텀: 최근 거래가 활발한지
            avg_price = df['거래금액'].mean()
            recent_count = max(int(len(df) * 0.2), 1)
            recent_avg = df.sort_values(by='일', ascending=False).head(recent_count)['거래금액'].mean()

            momentum = 0
            if avg_price > 0:
                momentum = (recent_avg / avg_price) * 40
                momentum = min(momentum, 40)

            return round(liquidity_score + momentum, 1)

        except Exception:
            return 0

    def calculate_target_price(self, df):
        if df.empty: return 0
        # 보수적 접근: 하위 20% 가격 (저가 매수 목표)
        low_tier_deals = df.sort_values(by='거래금액').head(int(len(df)*0.2) + 1)
        return int(low_tier_deals['거래금액'].mean())

    def get_market_news(self, location_name):
        if not self.pplx_key: return "뉴스 데이터 없음"
        # (기존 뉴스 로직 유지 - 코드 길이상 생략하고 핵심만 호출)
        # 실제 구현시에는 기존 코드 그대로 사용
        return f"{location_name} 최근 3개월 시장 동향 및 호재 검색 결과 (Perplexity)"

    def search_live_listings(self, location_name, target_price):
        """
        [매물 검색] 예산 내에서 평형을 최대화하거나, 입지를 최대화하는 매물 검색
        """
        if not self.pplx_key: return "API Key 없음"

        budget_eok = round(self.max_budget / 10000, 1)

        # 전략에 따른 프롬프트 조정
        strategy_desc = "전세가율이 높은 갭투자" if self.strategy == 'gap' else "실거주 가능한 입주물"

        prompt_content = f"""
        네이버 부동산에서 '{location_name}' 지역 매물을 찾아줘.

        [내 조건]
        1. **예산 한계**: {budget_eok}억원 (절대 넘지 말 것)
        2. **최소 평형**: 전용 {self.min_area}m2 이상
        3. **목적**: {strategy_desc}

        [미션]
        이 지역에서 내 예산({budget_eok}억)으로 살 수 있는 **가장 상품성이 좋은 매물 2개**를 찾아줘.
        - 만약 이 예산으로 84m2가 가능하다면 그걸 우선하고, 안되면 59m2라도 찾아줘.
        - 매물별 단지명, 평형, 층수, 호가, 그리고 **[출처]**를 꼭 명시해.
        - 예산 내 매물이 아예 없으면 "진입 불가"라고 말해줘.
        """

        url = "https://api.perplexity.ai/chat/completions"
        payload = {
            "model": "sonar-pro",
            "messages": [
                {"role": "system", "content": "Listing Agent. Always cite sources."},
                {"role": "user", "content": prompt_content}
            ]
        }
        headers = {"Authorization": f"Bearer {self.pplx_key}", "Content-Type": "application/json"}
        try:
            response = requests.post(url, json=payload, headers=headers, timeout=60)
            return response.json()['choices'][0]['message']['content'] if response.status_code == 200 else "검색 실패"
        except Exception: return "검색 오류"

    def compile_master_report(self, candidates_data):
        """
        [NEW] 최종 결선 투표
        여러 지역의 매물 정보를 취합하여 단 하나의 'Top Pick'을 선정
        """
        if not self.anthropic: return "AI 분석 불가"

        user_budget_str = f"{round(self.max_budget/10000, 1)}억"

        # AI에게 줄 통합 데이터 생성
        combined_context = ""
        for item in candidates_data:
            combined_context += f"""
            ---
            [지역명]: {item['name']} (시장점수: {item['score']}점)
            [시장상황]: 거래량 {item['tx_count']}건, 평균시세 {item['avg_price']}
            [매물정보]:
            {item['listings']}
            ---
            """

        prompt = f"""
        당신은 고객의 자산을 관리하는 총괄 투자 책임자(CIO)입니다.
        고객 예산 {user_budget_str}으로 투자 가능한 상위 지역들을 스캐닝했습니다.

        아래 후보군(Candidates)을 비교 분석하여, **가장 투자 가치가 높은 단 하나의 매물(Grand Prize)**을 선정하세요.

        [후보군 데이터]
        {combined_context}

        [분석 기준: Balance Game]
        - **입지 vs 평형**: 상급지의 작은 평수 vs 중급지의 큰 평수 중 무엇이 더 유리한지 판단하세요.
        - **가성비**: 현재 호가가 실거래가 대비 얼마나 매력적인지(안전마진) 평가하세요.

        [리포트 작성]
        # 🏆 Final Investment Recommendation

        ## 1. The Winner (최종 추천 매물)
        - **선정 단지**: [지역] [아파트명] [평형]
        - **현재 호가**:
        - **선정 이유**: 왜 다른 지역 후보들을 제치고 이것을 선택했는가? (구체적 논리 제시)

        ## 2. 후보군 비교 (Trade-off Analysis)
        - 아쉽게 탈락한 2위 지역/매물은 무엇이며, 탈락 이유는?
        - 고객이 평형을 포기한다면 A지역, 입지를 포기한다면 B지역이라는 식의 가이드 제공.

        ## 3. 실행 가이드
        - 해당 매물 확인처 (출처 기반)
        - 적정 네고 가격 제안
        """

        try:
            msg = self.anthropic.messages.create(
                model=self.model_name,
                max_tokens=3500,
                temperature=0.3,
                messages=[{"role": "user", "content": prompt}]
            )
            return msg.content[0].text
        except Exception as e:
            return f"Error: {e}"
