import os
import sys
import yaml
import logging
from datetime import datetime
from tabulate import tabulate

# 경로 설정
CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_ROOT = os.path.dirname(CURRENT_DIR)
ETC_DIR = os.path.join(PROJECT_ROOT, 'ETC')
LOG_DIR = os.path.join(PROJECT_ROOT, 'LOG')

from fetcher import RealEstateFetcher
from analyzer import RealEstateAnalyzer

# (TARGET_CANDIDATES 리스트는 기존과 동일하게 유지 - 코드 길이상 생략)
# 실제 파일에는 전체 리스트를 포함해야 합니다.
TARGET_CANDIDATES = [
    {"name": "강남_대치", "lawd_cd": "11680", "dong": "대치동"},
    {"name": "서초_반포", "lawd_cd": "11650", "dong": "반포동"},
    {"name": "송파_잠실", "lawd_cd": "11710", "dong": "잠실동"},
    {"name": "용산_한남", "lawd_cd": "11170", "dong": "한남동"},
    {"name": "성동_성수", "lawd_cd": "11200", "dong": "성수동1가"},
    {"name": "마포_아현", "lawd_cd": "11440", "dong": "아현동"},
    {"name": "경기_분당", "lawd_cd": "41135", "dong": "정자동"},
    {"name": "경기_판교", "lawd_cd": "41135", "dong": "백현동"},
    {"name": "경기_과천", "lawd_cd": "41290", "dong": ""},
    {"name": "경기_하남", "lawd_cd": "41450", "dong": "학암동"},
    {"name": "경기_광명", "lawd_cd": "41210", "dong": "철산동"},
    {"name": "수원_광교", "lawd_cd": "41117", "dong": "이의동"},
    {"name": "화성_동탄", "lawd_cd": "41590", "dong": "청계동"},
    {"name": "노원_중계", "lawd_cd": "11350", "dong": "중계동"},
    {"name": "양천_목동", "lawd_cd": "11470", "dong": "목동"}
]

def setup_logger():
    if not os.path.exists(LOG_DIR): os.makedirs(LOG_DIR)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    logging.basicConfig(
        level=logging.INFO,
        format='[%(levelname)s] %(message)s',
        handlers=[logging.StreamHandler(sys.stdout)]
    )
    return logging.getLogger("Manager")

logger = setup_logger()

def load_config():
    try:
        with open(os.path.join(ETC_DIR, 'api-key.yml'), 'r') as f: keys = yaml.safe_load(f)
        with open(os.path.join(ETC_DIR, 'config.yml'), 'r') as f: config = yaml.safe_load(f)
        return keys, config
    except Exception as e:
        logger.error(f"Config Load Error: {e}")
        sys.exit(1)

def save_report(content):
    report_dir = os.path.join(PROJECT_ROOT, 'REPORT', 'MD')
    os.makedirs(report_dir, exist_ok=True)
    filename = f"FINAL_RECOMMENDATION_{datetime.now().strftime('%Y%m%d_%H%M')}.md"
    path = os.path.join(report_dir, filename)
    with open(path, 'w', encoding='utf-8') as f: f.write(content)
    return path

def main():
    logger.info("🚀 [AUTO-SCAN] 예산 기반 최적 매물 찾기 시작...")
    keys, config = load_config()
    fetcher = RealEstateFetcher(config, keys)
    analyzer = RealEstateAnalyzer(config, keys)

    target_ym = "202411"
    scored_regions = []

    logger.info(f"📊 {len(TARGET_CANDIDATES)}개 지역 스캐닝 (예산: {config['user_preferences']['max_budget']}만원)...")

    # 1. Scanning
    for target in TARGET_CANDIDATES:
        name = target['name']
        lawd_cd = target['lawd_cd']
        specific_dong = target['dong']

        df = fetcher.get_apt_transaction_data(lawd_cd, target_ym)
        if df is None or df.empty: continue
        if specific_dong: df = df[df['법정동'].str.contains(specific_dong, na=False)]
        if df.empty: continue

        # Score calculation (with Budget Filter)
        score = analyzer.calculate_quant_score(df)

        if score > 0:
            avg_price_str = f"{round(df['거래금액'].mean()/10000, 1)}억"
            min_price_str = f"{round(df['거래금액'].min()/10000, 1)}억"
            logger.info(f"   ✅ 진입가능: {name} (Min: {min_price_str}, Score: {score})")

            scored_regions.append({
                "name": name,
                "score": score,
                "tx_count": len(df),
                "avg_price": avg_price_str,
                "df": df
            })
        else:
            # logger.info(f"   ⛔ 진입불가: {name}") # 로그 너무 많으면 주석 처리
            pass

    # 2. Ranking & Selection
    if not scored_regions:
        logger.warning("❌ 예산 범위 내 진입 가능한 지역이 하나도 없습니다. 예산을 늘리거나 평형을 줄이세요.")
        return

    scored_regions.sort(key=lambda x: x['score'], reverse=True)

    # 상위 3개 지역 선정 (Top 3 Candidates)
    top_candidates = scored_regions[:3]

    rank_table = [[i+1, r['name'], r['score'], r['avg_price']] for i, r in enumerate(top_candidates)]
    logger.info("\n🏆 [Top 3 Candidates Selected]")
    print(tabulate(rank_table, headers=["Rank", "Region", "Score", "Avg Price"], tablefmt="grid"))

    # 3. Deep Search (Listings)
    candidates_data_for_ai = []

    logger.info("\n🕵️‍♂️ [SCOUTING] 후보 지역 매물 정밀 탐색 중...")
    for region in top_candidates:
        name = region['name']
        logger.info(f"   >> Searching Listings in {name}...")

        target_price = analyzer.calculate_target_price(region['df'])
        listings = analyzer.search_live_listings(name, target_price)

        candidates_data_for_ai.append({
            "name": name,
            "score": region['score'],
            "tx_count": region['tx_count'],
            "avg_price": region['avg_price'],
            "listings": listings
        })

    # 4. Final Compilation
    logger.info("\n🧠 [DECISION] 최종 비교 분석 및 추천 매물 선정 중...")
    final_report = analyzer.compile_master_report(candidates_data_for_ai)

    saved_path = save_report(final_report)
    logger.info(f"✨ 최종 추천 리포트 생성 완료: {saved_path}")
    print("\n" + "="*50)
    print("       FINAL RECOMMENDATION       ")
    print("="*50)
    # 리포트 앞부분 출력
    print(final_report[:500] + "\n...\n(See file for full details)")

if __name__ == "__main__":
    main()
