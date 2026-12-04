from __future__ import annotations

from html import escape
from typing import Any

import streamlit as st

from market_pulse.data import DEFAULT_CACHE_SECONDS, get_market_snapshot
from market_pulse.products import (
    ETF_FAST_LEADER_GAIN_PCT,
    ETF_FAST_LEADER_SESSIONS,
    ETF_FAILED_BREAKOUT_SESSIONS,
    ETF_HIGH_VOLUME_RATIO,
    ETF_PROFIT_ZONE_END_PCT,
    ETF_PROFIT_ZONE_START_PCT,
    ETF_PYRAMID2_MAX_PCT,
    ETF_PYRAMID2_MIN_PCT,
    ETF_PYRAMID3_MAX_PCT,
    ETF_PYRAMID3_MIN_PCT,
    ETF_ROUND_TRIP_REMAINING_GAIN_PCT,
    ETF_ROUND_TRIP_TRIGGER_GAIN_PCT,
    ETF_RS_WEAKENING_DAYS,
    ETF_STOP_LOSS_PCT,
    build_etf_market_summary,
    build_etf_recommendations,
    fetch_kofia_els_products,
    fetch_public_els_products,
)


TAB_LABELS = {
    "overview": "개요",
    "oneil": "FTD/분산일 확인",
    "trend": "추세/모멘텀",
    "products": "상품 추천",
    "risk": "보유/매도",
}

APP_VERSION = "holding-exit-v3-label-guide"
ELS_CACHE_VERSION = "els-lookup-v4"
ELS_FRONT_COLUMNS = ["ELS 점수", "상품명", "쿠폰", "기초자산"]


@st.cache_data(ttl=DEFAULT_CACHE_SECONDS, show_spinner=False)
def get_kofia_els_products(cache_version: str) -> dict[str, Any]:
    return fetch_kofia_els_products()


@st.cache_data(ttl=60, show_spinner=False)
def get_els_products(cache_version: str) -> dict[str, Any]:
    primary = get_kofia_els_products(cache_version)
    if primary.get("unavailable"):
        get_kofia_els_products.clear(cache_version)
    return fetch_public_els_products(primary)


def format_number(value: float | int | None, digits: int = 2) -> str:
    if value is None:
        return "-"
    return f"{value:,.{digits}f}"


def format_pct(value: float | None) -> str:
    if value is None:
        return "-"
    return f"{value:+.2f}%"


def format_cache_duration(seconds: int) -> str:
    if seconds % 3600 == 0:
        return f"{seconds // 3600}시간"
    if seconds % 60 == 0:
        return f"{seconds // 60}분"
    return f"{seconds}초"


def prioritize_els_columns(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    prioritized = []
    for item in items:
        ordered = {key: item[key] for key in ELS_FRONT_COLUMNS if key in item}
        ordered.update({key: value for key, value in item.items() if key not in ordered})
        prioritized.append(ordered)
    return prioritized


def format_trading_value(value: float | None, candidate: dict[str, Any]) -> str:
    if value is None:
        return "-"
    if candidate.get("listing") == "국내상장 ETF":
        return f"{value / 100_000_000:,.1f}억원"
    return f"${value / 1_000_000:,.1f}M"


def format_ratio(value: float | None) -> str:
    if value is None:
        return "-"
    return f"{value:.2f}배"


def data_meta_text(item: dict[str, Any]) -> str:
    source = item.get("data_source", "Yahoo Finance")
    status = item.get("data_status", "마감 기준")
    return f"{item['ticker']} · {item['last_date']} · {source} · {status}"


def data_source_badge(item: dict[str, Any]) -> str:
    source = item.get("data_source", "Yahoo Finance")
    status = item.get("data_status", "마감 기준")
    if source == "한국투자증권":
        return f'<span class="source-badge kis">한국투자 · {status}</span>'
    if source == "Npay 증권":
        return f'<span class="source-badge fallback">Npay 대체 · {status}</span>'
    if status == "장중 잠정":
        return f'<span class="source-badge provisional">장중 잠정</span>'
    return '<span class="source-badge">Yahoo</span>'


def badge_style(regime: str) -> str:
    if any(word in regime for word in ["매도", "방어", "금지", "조정", "손절"]):
        return "background:#ffe8e8;color:#d92d35;"
    if "매수" in regime:
        return "background:#e8f3ff;color:#1b64da;"
    if "주의" in regime:
        return "background:#fff0f0;color:#e5484d;"
    if any(word in regime for word in ["확인", "압박", "추격"]):
        return "background:#fff4de;color:#b7791f;"
    if "중립" in regime or "관망" in regime or "관심" in regime or "대기" in regime:
        return "background:#eef4fb;color:#4d6f9d;"
    return "background:#eef4fb;color:#4d6f9d;"


def regime_tone(regime: str) -> str:
    if any(word in regime for word in ["매도", "방어", "금지", "조정", "손절"]):
        return "negative"
    if "매수" in regime:
        return "positive"
    if "중립" in regime or "관망" in regime or "관심" in regime or "대기" in regime:
        return "neutral"
    if "주의" in regime:
        return "caution"
    return "negative"


def card_explanation(item: dict[str, Any]) -> str:
    follow_through = item.get("follow_through")
    if follow_through and follow_through.get("quality") == "주의":
        count = follow_through.get("early_distribution_count", 0)
        return (
            f"팔로우쓰루데이 후 5거래일 내 분산일이 {count}회 발생해 "
            "신호를 보수적으로 봅니다."
        )
    return item["explanation"]


def ftd_display_status(item: dict[str, Any]) -> tuple[str, str] | None:
    ftd = item.get("follow_through")
    if item.get("error") or not ftd or not ftd.get("is_active"):
        return None
    provisional_session = item.get("data_status") == "장중 잠정"
    if ftd["date"] == item.get("last_date"):
        return ("장중 잠정 FTD", "provisional") if provisional_session else ("새 FTD", "new")
    if provisional_session and ftd.get("age_sessions") == 1:
        return "새 FTD", "new"
    return "FTD 유효", "active"


def ftd_badge(status: tuple[str, str] | None) -> str:
    if status is None:
        return ""
    label, tone = status
    return f'<span class="ftd-badge {tone}">{label}</span>'


def render_market_card(item: dict[str, Any]) -> None:
    if item.get("error"):
        st.subheader(item["name"])
        st.error(item["error"])
        return

    ftd_status = ftd_display_status(item)
    ftd = item.get("follow_through") if ftd_status else None
    ftd_summary = (
        f"{ftd['date']} · {ftd['day_number']}일차 · {ftd.get('quality', '기존 신호')}"
        if ftd
        else "최근 신호 없음"
    )
    st.markdown(
        f"""
        <div class="market-card">
          <div class="card-head">
            <div>
              <h3>{item["name"]}</h3>
              <p>{data_meta_text(item)}</p>
            </div>
            <div class="badge-stack">
              {data_source_badge(item)}
              {ftd_badge(ftd_status)}
              <span class="regime-badge" style="{badge_style(item["regime"])}">{item["regime"]}</span>
            </div>
          </div>
          <div class="price-row">
            <strong>{format_number(item["close"])}</strong>
            <span class="{'up' if item["change_pct"] >= 0 else 'down'}">{format_pct(item["change_pct"])}</span>
          </div>
          <p class="explain">{card_explanation(item)}</p>
          <div class="signal-row">
            <span>시장 신호</span>
            <div class="meter"><span style="width:{item["score"]}%"></span></div>
            <strong>{item["score"]}</strong>
          </div>
          <div class="stat-grid">
            <div><span>분산일</span><strong>{item['distribution_count']}회</strong></div>
            <div><span>거래량 변화</span><strong>{format_pct(item["volume_change_pct"])}</strong></div>
            <div><span>50일선</span><strong>{format_number(item["ma50"])}</strong></div>
          </div>
          <div class="ftd-line">
            <span>팔로우쓰루데이</span><strong>{ftd_summary}</strong>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    if item["distribution_clustered"]:
        st.warning("최근 11거래일에 분산 신호가 집중되어 있습니다.")

    if ftd:
        ftd_quality_reason = ftd.get(
            "quality_reason", "이전 계산 결과입니다. 다음 데이터 갱신 시 품질이 재평가됩니다."
        )
        st.caption(ftd_quality_reason)
    else:
        st.caption("팔로우쓰루데이: 최근 랠리 시도 이후 확인 안 됨")
    invalidation = item.get("last_ftd_invalidation")
    if invalidation:
        is_provisional = (
            item.get("data_status") == "장중 잠정"
            and invalidation["date"] == item.get("last_date")
        )
        label = "FTD 무효화 잠정" if is_provisional else "최근 FTD 무효화"
        with st.expander(label):
            st.write(f"발생일 {invalidation['ftd_date']} · {invalidation['reason']}")
    st.caption(
        f"거래량 기준 {item['volume_ticker']} · "
        f"{item.get('distribution_scope', '최근 25거래일')} · "
        f"최근 11거래일 분산 신호 {item['distribution_cluster_count']}회"
    )

    rally = item.get("rally")
    if rally:
        with st.expander("랠리 시도 상태"):
            st.write(
                f"시작일: {rally['start_date']} · 첫날 저가: "
                f"{format_number(rally.get('start_low'))} · "
                f"현재 {rally['days_since_start']}일차"
            )
            st.write(
                f"랠리/FTD 사이클 재시작: "
                f"{rally.get('reset_count', 0)}회"
            )
            if rally.get("last_reset_reason"):
                st.caption(rally["last_reset_reason"])

    distribution_days = item.get("distribution_days") or []
    if distribution_days:
        with st.expander("최근 분산일"):
            st.dataframe(
                [
                    {
                        "날짜": day["date"],
                        "유형": day["type"],
                        "등락률": format_pct(day["change_pct"]),
                        "종가": format_number(day["close"]),
                        "경과": f"{day['age_sessions']}거래일",
                    }
                    for day in distribution_days
                ],
                hide_index=True,
                use_container_width=True,
            )
    else:
        st.caption(f"{item.get('distribution_scope', '최근 25거래일')} 분산일 없음")

    expired = item.get("expired_distribution_days") or []
    if expired:
        with st.expander("제거된 분산 신호"):
            st.dataframe(
                [
                    {
                        "날짜": day["date"],
                        "유형": day["type"],
                        "제거 사유": day["expiry_reason"],
                    }
                    for day in expired
                ],
                hide_index=True,
                use_container_width=True,
            )


def render_consensus_card(item: dict[str, Any]) -> None:
    if item.get("error"):
        st.subheader(item["name"])
        st.error(item["error"])
        return

    consensus = item["consensus"]
    signals = item["signals"]
    st.markdown(
        f"""
        <div class="market-card">
          <div class="card-head">
            <div>
              <h3>{item["name"]}</h3>
              <p>{data_meta_text(item)}</p>
            </div>
            <div class="badge-stack">
              {data_source_badge(item)}
              {ftd_badge(ftd_display_status(item))}
              <span class="regime-badge" style="{badge_style(consensus["opinion"])}">{consensus["opinion"]}</span>
            </div>
          </div>
          <div class="price-row">
            <strong>{format_number(item["close"])}</strong>
            <span class="{'up' if item["change_pct"] >= 0 else 'down'}">{format_pct(item["change_pct"])}</span>
          </div>
          <p class="explain">{consensus["explanation"]}</p>
          <div class="signal-row">
            <span>종합 점수</span>
            <div class="meter"><span style="width:{consensus["score"]}%"></span></div>
            <strong>{consensus["score"]}</strong>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    render_signal_jump_buttons(signals, item["ticker"])


def render_signal_jump_buttons(signals: dict[str, Any], key_prefix: str) -> None:
    st.caption("시장 관점별 상태를 누르면 해당 탭으로 이동합니다.")
    for signal_key, label in [
        ("oneil", "FTD/분산일 확인"),
        ("trend", "추세/모멘텀"),
    ]:
        display_value = signal_jump_display_value(signal_key, signals[signal_key])
        if st.button(
            f"{label}  ·  {display_value}",
            key=f"jump_{key_prefix}_{signal_key}",
            use_container_width=True,
        ):
            set_active_tab(signal_key)
            st.rerun()


def signal_jump_display_value(signal_key: str, signal: dict[str, Any]) -> str:
    if signal_key == "trend":
        return signal.get("action_label") or signal.get("opinion", "-")
    return signal.get("opinion", "-")


def render_trend_signal_card(item: dict[str, Any]) -> None:
    signal = item["signals"]["trend"]
    metrics = signal.get("metrics", {})
    checks = signal.get("trend_checks", [])
    passed_checks = sum(1 for check in checks if check.get("pass"))
    checklist = "".join(
        (
            f'<li class="{"pass" if check.get("pass") else "fail"}">'
            f'{"✓" if check.get("pass") else "•"} {escape(check["label"])}</li>'
        )
        for check in checks
    )
    pivot = metrics.get("Pivot")
    buy_low = metrics.get("Buy Zone 하단")
    buy_high = metrics.get("Buy Zone 상단")
    volume_ratio = metrics.get("Volume Ratio")
    action_label = signal.get("action_label", signal["opinion"])
    status = signal.get("trading_status", "-")
    action_style = badge_style(
        "매도/방어" if status in {"EXTENDED", "RISK_WARNING"} else action_label
    )
    st.markdown(
        f"""
        <div class="market-card">
          <div class="card-head">
            <div>
              <h3>{item["name"]}</h3>
              <p>오닐식 추세/모멘텀 · {item.get("data_source", "Yahoo Finance")} · {item.get("data_status", "마감 기준")}</p>
            </div>
            <div class="badge-stack">
              <span class="regime-badge" style="{action_style}">{action_label}</span>
              <span class="source-badge">{status}</span>
            </div>
          </div>
          <p class="explain">{signal["explanation"]}</p>
          <div class="signal-row">
            <span>종합 점수</span>
            <div class="meter"><span style="width:{signal["score"]}%"></span></div>
            <strong>{signal["score"]}</strong>
          </div>
          <div class="trend-score-grid">
            <div class="trend-score-box"><span>Trend Score</span><strong>{signal.get("trend_score", 0)}</strong></div>
            <div class="trend-score-box"><span>Relative Strength</span><strong>{signal.get("relative_strength_score", 0)}</strong></div>
            <div class="trend-score-box"><span>Setup Score</span><strong>{signal.get("setup_score", 0)}</strong></div>
          </div>
          <div class="stat-grid">
            <div><span>추세 체크</span><strong>{passed_checks}/{len(checks)}</strong></div>
            <div><span>52주 위치</span><strong>{metrics.get("52주 위치", "-")}</strong></div>
            <div><span>Volume Ratio</span><strong>{format_ratio(volume_ratio)}</strong></div>
          </div>
          <div class="ftd-line">
            <span>21EMA / 50SMA / 200SMA</span>
            <strong>{format_number(metrics.get("21EMA"))} / {format_number(metrics.get("50일선"))} / {format_number(metrics.get("200일선"))}</strong>
          </div>
          <div class="ftd-line">
            <span>Pivot / Buy Zone</span>
            <strong>{format_number(pivot)} · {format_number(buy_low)} ~ {format_number(buy_high)} · 피벗 대비 {format_pct(metrics.get("Pivot 대비"))}</strong>
          </div>
          <div class="reason-block">
            <strong>O'Neil Trend Checklist</strong>
            <ul class="check-list">{checklist}</ul>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    st.caption(" · ".join(signal.get("details", [])))
    if metrics:
        st.dataframe(
            [
                {"지표": name, "값": format_trend_metric(name, value)}
                for name, value in metrics.items()
            ],
            hide_index=True,
            use_container_width=True,
        )


def format_trend_metric(name: str, value: Any) -> str:
    if value is None:
        return "-"
    if name == "Volume Ratio":
        return format_ratio(value)
    if isinstance(value, (int, float)) and any(
        keyword in name
        for keyword in ["수익률", "대비", "변화", "깊이"]
    ):
        return format_pct(value)
    if isinstance(value, (int, float)) and "거래량" in name:
        return format_number(value, 0)
    if isinstance(value, (int, float)):
        return format_number(value)
    return str(value)


def render_signal_card(item: dict[str, Any], signal_key: str) -> None:
    if item.get("error"):
        st.subheader(item["name"])
        st.error(item["error"])
        return

    if signal_key == "trend":
        render_trend_signal_card(item)
        return

    signal = item["signals"][signal_key]
    metrics = signal.get("metrics", {})
    details = signal.get("details", [])
    st.markdown(
        f"""
        <div class="market-card">
          <div class="card-head">
            <div>
              <h3>{item["name"]}</h3>
              <p>{signal["name"]} · {item.get("data_source", "Yahoo Finance")} · {item.get("data_status", "마감 기준")}</p>
            </div>
            <span class="regime-badge" style="{badge_style(signal["opinion"])}">{signal["opinion"]}</span>
          </div>
          <p class="explain">{signal["explanation"]}</p>
          <div class="signal-row">
            <span>관점 점수</span>
            <div class="meter"><span style="width:{signal["score"]}%"></span></div>
            <strong>{signal["score"]}</strong>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    st.caption(" · ".join(details))
    if metrics:
        st.dataframe(
            [
                {
                    "지표": name,
                    "값": format_pct(value)
                    if (
                        "수익률" in name
                        or "이격도" in name
                        or "대비" in name
                        or "변화" in name
                        or "연율화" in name
                    )
                    else format_number(value)
                    if isinstance(value, (int, float))
                    else value,
                }
                for name, value in metrics.items()
            ],
            hide_index=True,
            use_container_width=True,
        )


def dashboard() -> None:
    st.markdown(
        """
        <style>
        :root { color-scheme: light; }
        .stApp { background: #f3f7fd; color: #172b4d; }
        .block-container { max-width: 1120px; padding-top: 38px; padding-bottom: 72px; }
        h1, h2, h3, p { letter-spacing: 0; }
        h1 { font-size: 34px !important; line-height: 1.25 !important; margin-bottom: 8px !important; }
        [data-testid="stCaptionContainer"] { color: #8b95a1; }
        .page-kicker { color: #3182f6; font-size: 14px; font-weight: 700; margin-bottom: 8px; }
        .page-subtitle { color: #6f87a8; font-size: 16px; margin: 0 0 28px; }
        .summary-card {
            background: #3182f6;
            border: 1px solid #3182f6;
            border-radius: 8px;
            padding: 24px;
            margin: 2px 0 24px;
            box-shadow: 0 8px 24px rgba(49,130,246,.14);
        }
        .summary-label { color: #dbeaff; font-size: 13px; font-weight: 700; margin-bottom: 8px; }
        .summary-title { font-size: 26px; font-weight: 800; margin-bottom: 8px; }
        .summary-title.positive { color: #ffffff; }
        .summary-title.neutral { color: #eaf3ff; }
        .summary-title.caution, .summary-title.negative { color: #ffd2d4; }
        .summary-copy { color: #eaf3ff; font-size: 15px; margin: 0; }
        .tab-menu {
            display:flex;
            flex-wrap:wrap;
            gap:8px;
            margin: 0 0 20px;
            padding: 6px;
            width: fit-content;
            max-width: 100%;
            background:#eaf3ff;
            border:1px solid #d7e8ff;
            border-radius:999px;
        }
        .tab-menu a {
            display:inline-flex;
            align-items:center;
            justify-content:center;
            min-height:36px;
            padding: 0 16px;
            border-radius:999px;
            color:#416b9f;
            font-size:14px;
            font-weight:800;
            text-decoration:none;
            white-space:nowrap;
            transition: background .15s ease, color .15s ease, box-shadow .15s ease;
        }
        .tab-menu a:hover {
            background:#dbeaff;
            color:#1b64da;
        }
        .tab-menu a.active {
            background:#3182f6;
            color:#ffffff;
            box-shadow:0 5px 16px rgba(49,130,246,.22);
        }
        div[data-testid="stButton"] > button {
            min-height: 38px;
            border-radius: 999px;
            border: 1px solid #d7e8ff;
            font-weight: 800;
            transition: transform .12s ease, box-shadow .12s ease, border-color .12s ease;
        }
        div[data-testid="stButton"] > button:hover {
            border-color: #3182f6;
            box-shadow: 0 5px 16px rgba(49,130,246,.14);
            transform: translateY(-1px);
        }
        div[data-testid="stButton"] > button[kind="primary"] {
            background:#3182f6 !important;
            border-color:#3182f6 !important;
            color:#ffffff !important;
            box-shadow:0 5px 16px rgba(49,130,246,.18);
        }
        div[data-testid="stButton"] > button[kind="secondary"] {
            background:#ffffff !important;
            color:#416b9f !important;
        }
        .region-card {
            min-height: 142px;
            background: #ffffff;
            border: 1px solid #e2ebf7;
            border-radius: 8px;
            padding: 20px;
            margin-bottom: 22px;
            box-shadow: 0 2px 10px rgba(35,76,126,.04);
        }
        .region-top { display:flex; justify-content:space-between; gap:12px; align-items:center; }
        .region-name { color:#6f87a8; font-size:14px; font-weight:700; }
        .region-benchmark { color:#28466f; font-size:18px; font-weight:800; margin-top:9px; }
        .region-regime { color:#172b4d; font-size:22px; font-weight:800; margin:10px 0 7px; }
        .region-regime.neutral { color:#4d6f9d; }
        .region-regime.caution, .region-regime.negative { color:#d92d35; }
        .region-copy { color:#8295b1; font-size:13px; line-height:1.55; margin:0; }
        .section-title { font-size: 20px; font-weight: 800; margin: 26px 0 14px; }
        .market-card {
            border: 1px solid #e2ebf7;
            border-radius: 8px;
            padding: 22px;
            background: #ffffff;
            margin-bottom: 10px;
            box-shadow: 0 2px 10px rgba(35,76,126,.04);
        }
        .card-head, .price-row {
            display: flex;
            justify-content: space-between;
            gap: 14px;
            align-items: flex-start;
        }
        .card-head h3 { margin: 0 0 4px; font-size: 20px; color:#172b4d; }
        .card-head p { color: #8ba0bc; margin: 0; font-size:13px; }
        .explain { color:#6f87a8; margin:12px 0 0; font-size:14px; line-height:1.55; min-height:44px; }
        .regime-badge {
            border-radius: 999px;
            padding: 6px 10px;
            font-size: 13px;
            font-weight: 800;
            white-space: nowrap;
        }
        .badge-stack {
            display:flex;
            flex-direction:column;
            align-items:flex-end;
            gap:6px;
        }
        .ftd-badge {
            padding:4px 8px;
            border-radius:6px;
            background:#e7f6f2;
            color:#135a4f;
            font-size:12px;
            font-weight:750;
            white-space:nowrap;
        }
        .ftd-badge.new { background:#126458; color:#fff; font-weight:850; }
        .ftd-badge.provisional { background:#fff4de; color:#805116; }
        .ftd-monitor {
            padding:14px 16px;
            border:1px solid #c5e3dc;
            border-left:4px solid #63a99b;
            border-radius:8px;
            background:#f4fbf9;
        }
        .ftd-monitor.fresh { background:#e6f7f2; border-left-color:#126458; }
        .ftd-monitor h2 { margin:0; padding:0 0 6px; color:#134e43; font-size:18px; }
        .ftd-monitor.fresh h2 { font-size:21px; font-weight:850; }
        .ftd-monitor ul { margin:0; padding:0; list-style:none; }
        .ftd-monitor li {
            display:flex;
            align-items:baseline;
            flex-wrap:wrap;
            gap:4px 10px;
            padding:6px 0;
            color:#355c55;
            font-size:13px;
            line-height:1.55;
            overflow-wrap:anywhere;
        }
        .ftd-monitor li + li { border-top:1px solid #c5e3dc; }
        .ftd-monitor .regime-badge { padding:2px 6px; font-size:12px; }
        .ftd-monitor strong { color:#173c35; }
        .source-badge {
            border-radius:999px;
            padding:4px 8px;
            background:#f0f6ff;
            color:#6f87a8;
            font-size:11px;
            font-weight:800;
            white-space:nowrap;
        }
        .source-badge.fallback {
            background:#fff7e8;
            color:#b76b00;
        }
        .source-badge.kis {
            background:#e8f3ff;
            color:#1b64da;
        }
        .source-badge.provisional {
            background:#fff0f0;
            color:#d92d35;
        }
        .price-row { align-items: baseline; margin-top: 22px; }
        .price-row strong { font-size: 32px; line-height: 1; color:#172b4d; }
        .up { color: #3182f6; font-weight: 800; }
        .down { color: #e5484d; font-weight: 800; }
        .signal-row { display:grid; grid-template-columns:auto 1fr auto; gap:10px; align-items:center; margin-top:18px; }
        .signal-row > span { color:#8ba0bc; font-size:12px; }
        .signal-row > strong { color:#4d6f9d; font-size:12px; }
        .meter {
            height: 5px;
            background: #e8eef7;
            border-radius: 999px;
            overflow: hidden;
        }
        .meter span { display: block; height: 100%; background: #3182f6; border-radius:999px; }
        .stat-grid { display:grid; grid-template-columns:repeat(3, minmax(0,1fr)); gap:1px; background:#e5edf8; margin-top:18px; }
        .stat-grid > div { background:#fff; padding:14px 10px 10px 0; min-width:0; }
        .stat-grid span, .ftd-line span { display:block; color:#8ba0bc; font-size:12px; margin-bottom:5px; }
        .stat-grid strong { display:block; color:#28466f; font-size:16px; overflow:hidden; text-overflow:ellipsis; white-space:nowrap; }
        .ftd-line { background:#f0f6ff; border-radius:8px; padding:13px 14px; margin-top:16px; }
        .ftd-line strong { color:#416b9f; font-size:13px; font-weight:700; }
        .reason-block {
            margin-top:16px;
            padding:14px;
            border:1px solid #e2ebf7;
            border-radius:8px;
            background:#fbfdff;
            color:#416b9f;
            font-size:13px;
            line-height:1.55;
        }
        .reason-block strong {
            display:block;
            color:#172b4d;
            font-size:13px;
            margin:4px 0 6px;
        }
        .reason-block ul {
            margin:0 0 12px 17px;
            padding:0;
        }
        .reason-block ul:last-child { margin-bottom:0; }
        .reason-list {
            margin-top:16px;
            padding:13px 14px;
            border:1px solid #e2ebf7;
            border-radius:8px;
            background:#fbfdff;
        }
        .reason-list span {
            display:block;
            color:#8ba0bc;
            font-size:12px;
            margin-bottom:6px;
        }
        .reason-list ul {
            margin:0 0 0 18px;
            padding:0;
            color:#416b9f;
            font-size:12px;
            line-height:1.55;
        }
        .trend-score-grid {
            display:grid;
            grid-template-columns:repeat(3, minmax(0,1fr));
            gap:10px;
            margin-top:18px;
        }
        .trend-score-box {
            border:1px solid #e2ebf7;
            border-radius:8px;
            padding:12px;
            background:#fbfdff;
            min-width:0;
        }
        .trend-score-box span {
            display:block;
            color:#8ba0bc;
            font-size:12px;
            margin-bottom:8px;
        }
        .trend-score-box strong {
            display:block;
            color:#172b4d;
            font-size:21px;
            line-height:1;
        }
        .check-list {
            display:grid;
            grid-template-columns:repeat(2, minmax(0,1fr));
            gap:7px 12px;
            margin:10px 0 0;
            padding:0;
            list-style:none;
        }
        .check-list li {
            color:#6f87a8;
            font-size:12px;
            line-height:1.35;
        }
        .check-list li.pass { color:#1b64da; font-weight:800; }
        .check-list li.fail { color:#d92d35; }
        .opinion-list { display:grid; gap:0; margin-top:18px; }
        .opinion-list a {
            display:flex;
            justify-content:space-between;
            align-items:center;
            gap:12px;
            padding:13px 8px;
            border-top:1px solid #e5edf8;
            border-radius:8px;
            color:inherit;
            text-decoration:none;
            cursor:pointer;
            transition: background .15s ease;
        }
        .opinion-list a:hover {
            background:#f0f6ff;
        }
        .opinion-list span { color:#8ba0bc; font-size:13px; }
        .opinion-list strong { color:#172b4d; font-size:14px; }
        .opinion-list strong.positive { color:#1b64da; }
        .opinion-list strong.neutral { color:#4d6f9d; }
        .opinion-list strong.caution, .opinion-list strong.negative { color:#d92d35; }
        div[data-testid="stExpander"] { background:#fff; border-color:#e2ebf7; border-radius:8px; }
        div[data-testid="stAlert"] { border-radius:8px; }
        @media (max-width: 700px) {
            .block-container { padding: 24px 16px 56px; }
            h1 { font-size: 28px !important; }
            .summary-card { padding:20px; }
            .summary-title { font-size:23px; }
            .region-card { min-height:0; }
            .market-card { padding:18px; }
            .badge-stack { align-items:flex-start; }
            .price-row strong { font-size:29px; }
            .trend-score-grid { grid-template-columns:1fr; }
            .check-list { grid-template-columns:1fr; }
            .tab-menu { width:100%; border-radius:16px; }
            .tab-menu a { flex:1 1 45%; }
        }
        </style>
        """,
        unsafe_allow_html=True,
    )

    st.markdown('<div class="page-kicker">O’NEIL MARKET PULSE</div>', unsafe_allow_html=True)
    st.title("지수별 매수/매도 국면")
    st.markdown(
        '<p class="page-subtitle">추세와 수급 신호를 한눈에 확인하세요.</p>',
        unsafe_allow_html=True,
    )
    render_market_dashboard()


def render_market_dashboard() -> None:
    with st.spinner("시장 데이터를 가져오는 중입니다."):
        snapshot = get_market_snapshot()

    items = list(snapshot["items"].values())
    valid_items = [item for item in items if not item.get("error")]
    overview = build_overview(valid_items)
    active_tab = get_active_tab()
    render_tab_menu(active_tab)

    if active_tab == "overview":
        render_overview_tab(valid_items, overview)
    elif active_tab == "oneil":
        render_oneil_tab(snapshot)
    elif active_tab == "trend":
        render_signal_tab(items, "trend", "추세/모멘텀")
    elif active_tab == "risk":
        render_holding_sell_tab(snapshot)
    elif active_tab == "products":
        render_products_tab(snapshot)

    st.caption(f"데이터는 최대 {format_cache_duration(snapshot['cache_seconds'])} 동안 캐시됩니다.")


def get_active_tab() -> str:
    if "active_tab" not in st.session_state:
        tab = st.query_params.get("tab", "overview")
        if isinstance(tab, list):
            tab = tab[0] if tab else "overview"
        st.session_state.active_tab = tab if tab in TAB_LABELS else "overview"
    return st.session_state.active_tab


def set_active_tab(tab: str) -> None:
    if tab in TAB_LABELS:
        st.session_state.active_tab = tab


def render_tab_menu(active_tab: str) -> None:
    cols = st.columns(len(TAB_LABELS))
    for col, (key, label) in zip(cols, TAB_LABELS.items()):
        with col:
            if st.button(
                label,
                key=f"nav_{key}",
                type="primary" if key == active_tab else "secondary",
                use_container_width=True,
            ):
                set_active_tab(key)
                st.rerun()


def build_overview(items: list[dict[str, Any]]) -> dict[str, Any]:
    if not items:
        return {
            "opinion": "데이터 오류",
            "score": 0,
            "explanation": "시장 데이터를 확인할 수 없습니다.",
        }

    average = round(sum(item["consensus"]["score"] for item in items) / len(items))
    defensive_count = sum(item["consensus"]["opinion"] == "매도/방어" for item in items)
    buy_count = sum(item["consensus"]["opinion"] == "매수 우위" for item in items)

    if defensive_count >= 2 or average < 45:
        opinion = "시장 전반 방어 우선"
        explanation = "여러 지수의 종합 의견에서 방어 신호가 우세합니다."
    elif buy_count >= 3 and average >= 65:
        opinion = "시장 전반 매수 우위"
        explanation = "대부분 지수에서 매수 우위 의견이 확인됩니다."
    else:
        opinion = "시장 전반 중립/관망"
        explanation = "지수와 관점별 의견이 엇갈려 확인이 더 필요합니다."

    return {"opinion": opinion, "score": average, "explanation": explanation}


def render_overview_tab(items: list[dict[str, Any]], overview: dict[str, Any]) -> None:
    render_ftd_overview(items)
    st.markdown(
        f"""
        <div class="summary-card">
          <div class="summary-label">오늘의 종합 판단</div>
          <div class="summary-title {regime_tone(overview['opinion'])}">{overview["opinion"]}</div>
          <p class="summary-copy">{overview["explanation"]}</p>
        </div>
        """,
        unsafe_allow_html=True,
    )

    for row_start in range(0, len(items), 2):
        cols = st.columns(2)
        for col, item in zip(cols, items[row_start : row_start + 2]):
            with col:
                render_consensus_card(item)

    render_overview_guide()


def render_ftd_overview(items: list[dict[str, Any]]) -> None:
    rows = []
    has_new = False
    for item in items:
        status = ftd_display_status(item)
        if status is None:
            continue
        has_new = has_new or status[1] == "new"
        ftd = item["follow_through"]
        opinion = item["regime"]
        reason = f'<span>{escape(card_explanation(item))}</span>' if opinion != "매수 우위" else ""
        rows.append(
            f'<li><strong>{escape(item["name"])}</strong>{ftd_badge(status)}'
            f'<span>{escape(ftd["date"])} 발생</span>'
            f'<span class="regime-badge" style="{badge_style(opinion)}">{escape(opinion)}</span>'
            f'{reason}</li>'
        )
    if not rows:
        return
    title = "새 팔로우쓰루데이" if has_new else "팔로우쓰루데이"
    tone = " fresh" if has_new else ""
    st.markdown(
        f'<section class="ftd-monitor{tone}"><h2>{title}</h2><ul>{"".join(rows)}</ul></section>',
        unsafe_allow_html=True,
    )
    st.button("FTD 상세 보기", key="ftd_overview_detail", on_click=set_active_tab, args=("oneil",))


def render_overview_guide() -> None:
    st.markdown('<div class="section-title">개요 탭 판정 설명서</div>', unsafe_allow_html=True)
    with st.expander("종합 의견은 이렇게 정해집니다", expanded=False):
        st.markdown(
            """
            **개요 탭은 두 가지 시장 관점의 의견을 합산해 최종 의견을 냅니다.**

            - **FTD/분산일 확인:** 팔로우쓰루데이, 분산일, 스톨링, 랠리 실패 여부를 봅니다.
            - **추세/모멘텀:** 21EMA·50SMA·200SMA, 상대강도, Base/Pivot, Buy Zone, Volume Ratio를 봅니다.

            각 관점은 0~100점으로 계산되고, 지수별 **종합 점수**는 두 관점 점수의 평균입니다.
            **보유/매도** 탭은 지수 종합판단에 섞지 않고, 상품추천 이후 ETF 사후관리용으로 따로 봅니다.
            """
        )
        st.markdown(
            """
            **지수별 최종 의견**

            - **매수 우위:** 두 시장 관점이 모두 매수 우위이고, 종합 점수가 65점 이상일 때
            - **중립/관망:** 매수와 방어 의견이 엇갈리거나, 종합 점수가 애매한 중간 구간일 때
            - **매도/방어:** 두 시장 관점이 모두 매도/방어이거나, 종합 점수가 45점 미만일 때
            """
        )
        st.markdown(
            """
            **시장 전반 판단**

            - **시장 전반 매수 우위:** 4개 지수 중 3개 이상이 매수 우위이고, 평균 점수가 65점 이상일 때
            - **시장 전반 중립/관망:** 지수별 의견이 엇갈려 방향 확인이 더 필요할 때
            - **시장 전반 방어 우선:** 4개 지수 중 2개 이상이 매도/방어이거나, 평균 점수가 45점 미만일 때

            `중립/관망`은 매수와 매도가 반반이라는 뜻보다는, **아직 한쪽으로 강하게 결론 내리기 어렵다**는 의미입니다.
            """
        )
        st.markdown(
            """
            **데이터 출처 표시**

            - **Yahoo:** 야후 파이낸스에서 최신 종가가 정상 확인된 상태입니다.
            - **Npay 대체:** 야후의 한국 지수 데이터가 늦거나 비어 있어 Npay 증권 값을 대신 사용한 상태입니다.
            - **장중 잠정:** 당일 장중 값일 수 있어, 장마감 후 신호가 달라질 수 있습니다.
            """
        )


def render_oneil_tab(snapshot: dict[str, Any]) -> None:
    summary = snapshot["market_summary"]
    st.markdown(
        f"""
        <div class="summary-card">
          <div class="summary-label">FTD/분산일 확인</div>
          <div class="summary-title {regime_tone(summary['regime'])}">{summary["regime"]}</div>
          <p class="summary-copy">{summary["explanation"]}</p>
        </div>
        """,
        unsafe_allow_html=True,
    )
    render_region_summary(summary)
    items = list(snapshot["items"].values())
    for row_start in range(0, len(items), 2):
        section_name = "한국 시장" if row_start == 0 else "미국 시장"
        st.markdown(f'<div class="section-title">{section_name}</div>', unsafe_allow_html=True)
        cols = st.columns(2)
        for col, item in zip(cols, items[row_start : row_start + 2]):
            with col:
                render_market_card(item)

    render_oneil_rules()


def render_region_summary(summary: dict[str, Any]) -> None:
    region_cols = st.columns(2)
    for col, key in zip(region_cols, ["korea", "united_states"]):
        region = summary["regions"][key]
        with col:
            ftd_status = "FTD 확인" if region["has_valid_ftd"] else "FTD 미확인"
            st.markdown(
                f"""
                <div class="region-card">
                  <div class="region-top">
                    <span class="region-name">{region['name']} 시장</span>
                    <span class="regime-badge" style="{badge_style(region['regime'])}">{ftd_status}</span>
                  </div>
                  <div class="region-regime {regime_tone(region['regime'])}">{region['regime']}</div>
                  <p class="region-copy">{region['explanation']}</p>
                </div>
                """,
                unsafe_allow_html=True,
            )


def render_trend_tab_summary(items: list[dict[str, Any]]) -> None:
    signals = [
        item["signals"]["trend"]
        for item in items
        if not item.get("error") and "trend" in item.get("signals", {})
    ]
    statuses = [signal.get("trading_status") for signal in signals]
    buy_count = statuses.count("BUY")
    risk_count = sum(status in {"EXTENDED", "RISK_WARNING"} for status in statuses)
    wait_count = sum(status in {"WAIT", "WATCH"} for status in statuses)
    if buy_count:
        title = "정상 Buy Zone 후보 확인"
        tone = "positive"
        copy = f"{buy_count}개 지수에서 피벗 돌파와 거래량 확인이 함께 나왔습니다."
    elif risk_count:
        title = "방어 또는 추격금지 우선"
        tone = "negative"
        copy = f"{risk_count}개 지수에서 21EMA/50SMA 이탈 또는 과도한 확장 신호가 있습니다."
    else:
        title = "대기/관찰 우선"
        tone = "neutral"
        copy = f"{wait_count}개 지수가 피벗, 베이스 또는 거래량 확인을 기다리는 구간입니다."
    st.markdown(
        f"""
        <div class="summary-card">
          <div class="summary-label">오닐식 추세/모멘텀 요약</div>
          <div class="summary-title {tone}">{title}</div>
          <p class="summary-copy">{copy}</p>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_signal_tab(items: list[dict[str, Any]], signal_key: str, title: str) -> None:
    st.markdown(f'<div class="section-title">{title}</div>', unsafe_allow_html=True)
    if signal_key == "trend":
        render_trend_tab_summary(items)
        st.info(
            "오닐식 추세/모멘텀 기준: 21EMA·50SMA·200SMA, 상대강도, Base/Pivot, "
            "Buy Zone, Volume Ratio를 분리해서 현재 매수 가능한 위치인지 판단합니다."
        )
    for row_start in range(0, len(items), 2):
        cols = st.columns(2)
        for col, item in zip(cols, items[row_start : row_start + 2]):
            with col:
                render_signal_card(item, signal_key)

    if signal_key == "trend":
        with st.expander("추세/모멘텀 판정방식 해설", expanded=False):
            render_trend_scoring_guide()
    else:
        with st.expander("리스크 점검 판정 기준", expanded=False):
            render_risk_scoring_guide()


def render_holding_sell_tab(snapshot: dict[str, Any]) -> None:
    st.markdown(
        """
        <div class="summary-card">
          <div class="summary-label">ETF 사후관리</div>
          <div class="summary-title neutral">보유/매도 점검</div>
          <p class="summary-copy">
            최근 8주 안에 상품추천에서 BUY_READY 조건이 확인됐던 ETF를 현재가 기준으로 다시 점검합니다.
          </p>
        </div>
        """,
        unsafe_allow_html=True,
    )
    st.info(
        "실제 매수가를 입력받지 않으므로 BUY_READY 최초 발생일의 종가를 가정 매수가로 사용합니다. "
        "실제 보유 가격과 다르면 손절선과 수익률은 참고용으로만 보세요."
    )
    with st.spinner("최근 BUY_READY ETF의 보유/매도 상태를 계산하는 중입니다."):
        recommendations = build_etf_recommendations(snapshot)
    reviews = recommendations.get("holding_reviews", [])
    summary = recommendations.get("screen_summary", {})
    st.caption(
        f"검토 범위: 상품추천 상세 재계산 대상 {summary.get('analyzed_count', '-')}개 · "
        f"최근 {summary.get('holding_lookback_sessions', '40')}거래일 · "
        f"가격 기준: {summary.get('price_source', '-')}"
    )
    if not reviews:
        st.info(
            "최근 8주 안에 BUY_READY 조건을 복원할 수 있는 ETF가 없습니다. "
            "새 BUY_READY가 나오면 이 탭에 보유/매도 점검 카드가 표시됩니다."
        )
        render_holding_sell_guide()
        return

    status_counts: dict[str, int] = {}
    for review in reviews:
        status_counts[review["action_label"]] = status_counts.get(review["action_label"], 0) + 1
    st.caption("현재 판정: " + " · ".join(f"{label} {count}개" for label, count in status_counts.items()))
    for row_start in range(0, len(reviews), 2):
        cols = st.columns(2)
        for col, review in zip(cols, reviews[row_start : row_start + 2]):
            with col:
                render_holding_review_card(review)
    render_holding_sell_guide()


def render_holding_review_card(review: dict[str, Any]) -> None:
    action_label = review["action_label"]
    reason_items = "".join(
        f"<li>{escape(reason_code_label(reason))}</li>"
        for reason in review.get("sell_reason_codes", [])
    )
    reason_block = (
        f"<div class=\"reason-list\"><span>판정 사유</span><ul>{reason_items}</ul></div>"
        if reason_items
        else ""
    )
    st.markdown(
        f"""
        <div class="market-card">
          <div class="card-head">
            <div>
              <h3>{review["ticker"]} · {review["name"]}</h3>
              <p>{review["listing"]} · {review["etf_type_label"]} · 투자국가 {review["country"]} · {review["index"]}</p>
            </div>
            <span class="regime-badge" style="{holding_badge_style(review["holding_status"], action_label)}">{action_label}</span>
          </div>
          <div class="price-row">
            <strong>{format_number(review["last_price"])}</strong>
            <span class="{'up' if review["return_pct"] >= 0 else 'down'}">{format_pct(review["return_pct"])}</span>
          </div>
          <p class="explain">{review["explanation"]}</p>
          <div class="signal-row">
            <span>매도신호 강도</span>
            <div class="meter"><span style="width:{review["sell_signal_level"] * 25}%"></span></div>
            <strong>{sell_signal_level_label(review["sell_signal_level"])}</strong>
          </div>
          <div class="signal-row">
            <span>CAN SLIM Score</span>
            <div class="meter"><span style="width:{review["can_slim_score"]}%"></span></div>
            <strong>{review["can_slim_score"]}</strong>
          </div>
          <div class="stat-grid">
            <div><span>BUY_READY</span><strong>{review["signal_date"]}</strong></div>
            <div><span>경과</span><strong>{review["age_sessions"]}거래일</strong></div>
            <div><span>연속 신호</span><strong>{review["signal_count"]}회</strong></div>
          </div>
          <div class="stat-grid">
            <div><span>현재수익</span><strong>{format_pct(review["return_pct"])}</strong></div>
            <div><span>최고수익</span><strong>{format_pct(review["max_unrealized_gain_pct"])}</strong></div>
            <div><span>수익반납</span><strong>{format_pct(review["gain_giveback_pct"])}</strong></div>
          </div>
          <div class="ftd-line">
            <span>가정 매수가 / 손절선</span>
            <strong>{format_number(review["entry_price"])} / {format_number(review["stop_loss"])}</strong>
          </div>
          <div class="ftd-line">
            <span>Pivot / +20~25% 구간</span>
            <strong>{format_number(review["pivot"])} / {format_number(review["profit_low"])} ~ {format_number(review["profit_high"])}</strong>
          </div>
          <div class="ftd-line">
            <span>현재 방어선</span>
            <strong>{review["defense_line_label"]} · {format_number(review["defense_line"])}</strong>
          </div>
          <div class="ftd-line">
            <span>21EMA / 50SMA / Volume Ratio</span>
            <strong>{format_number(review["ma21"])} / {format_number(review["ma50"])} / {format_ratio(review["volume_ratio"])}</strong>
          </div>
          <div class="ftd-line">
            <span>RS 5일 / 약화일수</span>
            <strong>{review["rs_benchmark_ticker"]} 대비 {format_pct(review["rs_trend5_pct"])} · {review["rs_weakening_days"]}일</strong>
          </div>
          <div class="ftd-line">
            <span>분산일 / 추가매수 구간</span>
            <strong>{review["distribution_days"]}회 · {review["pyramid_plan"]["label"]}</strong>
          </div>
          <div class="ftd-line">
            <span>시장 상태 / 현재 매도 신호</span>
            <strong>{review["market_state_label"]} · {review["sell_signal"]}</strong>
          </div>
          {reason_block}
        </div>
        """,
        unsafe_allow_html=True,
    )
    if review.get("quick_20pct"):
        st.caption(f"8주 보유 예외 검토: 빠른 +20% 조건 확인 · 최소 점검일 {review.get('hold_until_date', '-')}")
    st.caption(f"데이터: {review.get('data_source', '-')} · {review.get('data_status', '-')}")


def holding_badge_style(status: str, label: str) -> str:
    if status in {"SELL_CUT_LOSS", "SELL", "FAILED_BREAKOUT_WARNING", "STRONG_SELL_WARNING"}:
        return badge_style("매도/방어")
    if status in {
        "PARTIAL_SELL",
        "ROUND_TRIP_WARNING",
        "SELL_WARNING",
        "DEFENSE",
        "RS_WEAKENING",
        "LOW_VOLUME_HIGH_WARNING",
        "PROFIT_ZONE",
        "PROFIT_ZONE_STRONG",
    }:
        return badge_style("주의")
    return badge_style("매수 우위" if "보유" in label else label)


def sell_signal_level_label(level: int | float | None) -> str:
    labels = {
        0: "NONE",
        1: "CAUTION",
        2: "PARTIAL",
        3: "STRONG",
        4: "EXIT",
    }
    return labels.get(int(level or 0), "NONE")


def reason_code_label(code: str) -> str:
    labels = {
        "HARD_STOP": "절대 손절선 이탈",
        "FAILED_BREAKOUT": "피벗 돌파 후 재이탈",
        "21EMA_HIGH_VOLUME_BREAK": "21EMA 거래량 증가 이탈",
        "21EMA_STRONG_VOLUME_BREAK": "21EMA 강한 거래량 이탈",
        "21EMA_BREAK": "21EMA 이탈",
        "50SMA_HIGH_VOLUME_BREAK": "50SMA 거래량 증가 이탈",
        "50SMA_BREAK": "50SMA 이탈",
        "MARKET_CORRECTION": "기준 시장 조정장",
        "ROUND_TRIP_RISK": "미실현 이익 반납 위험",
        "LARGEST_DOWN_DAY": "매수 후 최대 하락일",
        "MARKET_DISTRIBUTION_CLUSTER": "시장 분산일 누적",
        "RS_WEAKENING": "벤치마크 대비 상대강도 약화",
        "LOW_VOLUME_HIGH": "신고가 구간 거래량 부족",
        "EIGHT_WEEK_HOLD_CANDIDATE": "8주 보유 후보",
        "PROFIT_ZONE_STRONG": "강한 이익 보호 구간",
        "PROFIT_ZONE": "기본 이익실현 검토 구간",
        "PYRAMID_READY_2": "2차 추가매수 후보 구간",
        "PYRAMID_READY_3": "3차 추가매수 후보 구간",
    }
    return labels.get(code, code)


def render_holding_sell_guide() -> None:
    with st.expander("보유/매도 판정 방식", expanded=False):
        st.markdown(holding_sell_guide_markdown())


def holding_sell_guide_markdown() -> str:
    return f"""
    **검토 대상**

    - 상품추천 ETF 스크리너의 상세 재계산 대상 중 최근 40거래일, 약 8주 안에 `BUY_READY` 조건이 나온 ETF만 표시합니다.
    - 과거 추천 기록 DB가 따로 있는 것은 아니므로, 현재 확보한 ETF 일봉으로 과거 신호를 다시 계산합니다.
    - 실제 매수가를 모르기 때문에 `BUY_READY` 최초 발생일의 종가를 가정 매수가로 사용합니다.
    - 이 방식은 공식 CAN SLIM 규칙이 아니라 **O'Neil-inspired ETF Exit Strategy**, 즉 ETF용 변형 전략입니다.

    **판정 우선순위**

    - **매도/손절:** 가정 매수가 대비 -{ETF_STOP_LOSS_PCT:g}% 절대 손절선 이탈
    - **돌파 실패 경고:** BUY_READY 이후 {ETF_FAILED_BREAKOUT_SESSIONS}거래일 안에 피벗 아래로 재이탈. 21EMA와 거래량까지 훼손되면 조기매도 검토
    - **50SMA 이탈:** 50일선을 이탈하면 강한 경계, 거래량 {ETF_HIGH_VOLUME_RATIO:g}배 이상이면 매도 우선
    - **21EMA 이탈:** 수익권에서 21EMA를 거래량 {ETF_HIGH_VOLUME_RATIO:g}배 이상으로 이탈하면 1/3~1/2 일부매도 검토
    - **수익 반납 경고:** 최고 미실현 수익이 +{ETF_ROUND_TRIP_TRIGGER_GAIN_PCT:g}% 이상이었다가 현재 수익이 +{ETF_ROUND_TRIP_REMAINING_GAIN_PCT:g}% 안팎으로 줄어들면 방어
    - **분산일·상대강도:** 분산일이 누적되고 ETF가 21EMA 아래이며 벤치마크 대비 {ETF_RS_WEAKENING_DAYS}거래일 상대강도가 약하면 일부매도 검토
    - **섹터/테마 이익구간:** Broad Index ETF는 추세 추종을 우선하고, Sector/Theme ETF는 피벗 대비 +{ETF_PROFIT_ZONE_START_PCT:g}~{ETF_PROFIT_ZONE_END_PCT:g}%에서 이익실현 검토
    - **8주 보유 후보:** BUY_READY 이후 {ETF_FAST_LEADER_SESSIONS}거래일 안에 +{ETF_FAST_LEADER_GAIN_PCT:g}% 이상 급등하면 명확한 매도 신호 전까지 8주 보유 후보
    - **추가매수 후보:** 하락 물타기는 금지하고, 가정 매수가 대비 +{ETF_PYRAMID2_MIN_PCT:g}~{ETF_PYRAMID2_MAX_PCT:g}%는 2차, +{ETF_PYRAMID3_MIN_PCT:g}~{ETF_PYRAMID3_MAX_PCT:g}%는 3차 추가매수 후보로만 표시

    **판정 라벨 해석**

    - **매도/손절:** ETF가 가정 매수가 대비 -{ETF_STOP_LOSS_PCT:g}% 손절선을 이탈했습니다. 섹터/테마 ETF는 변동성이 커서 손실 확대 전 정리를 우선합니다.
    - **매도 / 강한 매도 경계:** 50일선이 깨졌습니다. 특히 거래량이 평균 대비 {ETF_HIGH_VOLUME_RATIO:g}배 이상이면 중기 추세 훼손으로 보고 매도를 우선 검토합니다.
    - **조기매도 검토 / 돌파 실패 경고:** `BUY_READY` 직후 피벗을 다시 밑돌았습니다. 돌파가 진짜 수요로 이어지지 못했을 가능성이 있어 며칠 더 기다리기보다 방어적으로 봅니다.
    - **일부 매도 검토:** 수익권에서 21EMA 이탈, 큰 하락일, 분산일 누적 같은 경고가 나왔습니다. 전량 매도보다는 1/3~1/2 축소처럼 수익을 지키는 대응을 뜻합니다.
    - **수익 반납 경고:** 한때 충분한 미실현 수익이 있었지만 대부분 되돌렸습니다. 큰 수익이 본전 근처로 사라지는 것을 막기 위한 방어 신호입니다.
    - **상대강도 약화:** ETF 자체가 급락하지 않아도 기준 시장보다 약하게 움직입니다. 주도 ETF에서 밀려날 조짐이므로 비중 확대는 보류합니다.
    - **신고가 거래량 부족:** 가격은 신고가 또는 신고가 근처지만 거래량이 평균보다 적습니다. 매도 신호라기보다는 기관성 수요가 강하게 확인되지 않았다는 뜻이라, 보유는 가능하되 신규 진입이나 추가매수 신뢰도는 낮게 봅니다.
    - **이익실현 검토 / 이익 보호 강화:** 섹터·테마 ETF가 피벗 대비 +{ETF_PROFIT_ZONE_START_PCT:g}~{ETF_PROFIT_ZONE_END_PCT:g}% 이상 올라 단기 과열 구간에 들어왔습니다. 일부 환매나 방어선을 끌어올리는 구간입니다.
    - **2차/3차 추가매수 후보:** 손실 물타기가 아니라 수익 중인 포지션이 정해진 구간까지 오른 경우만 추가매수 후보로 표시합니다.
    - **8주 보유 후보:** 짧은 기간에 +{ETF_FAST_LEADER_GAIN_PCT:g}% 이상 오른 강한 ETF입니다. 명확한 매도 신호가 나오기 전까지 조급하게 팔지 않는 예외 후보입니다.
    - **보유 유지:** 손절, 추세 이탈, 수익 반납, 이익실현 조건이 아직 확인되지 않은 상태입니다. 기존 방어선을 기준으로 계속 관찰합니다.

    이 탭은 새 ETF를 고르는 화면이 아니라, 이미 `BUY_READY`가 떴던 ETF를 산 것으로 가정했을 때
    지금 **보유할지, 줄일지, 팔지**를 점검하는 화면입니다.
    """


def render_products_tab(snapshot: dict[str, Any]) -> None:
    st.markdown(
        """
        <div class="summary-card">
          <div class="summary-label">규칙 기반 상품 후보</div>
          <div class="summary-title neutral">상품 추천</div>
          <p class="summary-copy">
            공개 ELS 청약 정보와 윌리엄 오닐식 ETF 매수 후보를 분리해서 확인합니다.
          </p>
        </div>
        """,
        unsafe_allow_html=True,
    )
    st.warning(
        "이 탭은 개인별 투자성향, 보유자산, 세금, 환율, 수수료를 반영하지 않은 "
        "규칙 기반 후보 화면입니다. 실제 청약이나 매수 전에는 투자설명서와 상품 위험등급을 확인해야 합니다."
    )
    render_els_products_section()
    render_etf_recommendation_section(snapshot)
    render_product_guide()


def render_els_products_section() -> None:
    st.markdown('<div class="section-title">공개 ELS 청약 모니터</div>', unsafe_allow_html=True)
    with st.spinner("공개 ELS 청약 정보를 확인하는 중입니다."):
        els = get_els_products(ELS_CACHE_VERSION)

    items = els.get("items", [])
    if els.get("coverage") == "partial":
        st.warning(f"{els['primary_status']} 현재 확인된 보조 출처의 상품만 표시합니다.")
    elif els.get("coverage") == "unavailable":
        st.warning(
            f"{els['status']} 보조 출처에서도 청약 상품을 확인하지 못했습니다. "
            "현재 청약 가능 여부는 아래 공식 공시 화면에서 확인할 수 있습니다."
        )
    if items:
        st.caption(f"{els.get('status', '공개 비교공시 기준')} · 점수 상위 {len(items)}개만 표시")
        if els.get("issuer_summary"):
            st.caption(f"후보군 증권사별: {els['issuer_summary']}")
        st.dataframe(prioritize_els_columns(items), hide_index=True, use_container_width=True)
    elif els.get("coverage") != "unavailable":
        st.info(els["status"])

    link_cols = st.columns(3)
    with link_cols[0]:
        st.link_button("공개 비교공시", els.get("source_url"), use_container_width=True)
    with link_cols[1]:
        st.link_button("금투협 전자공시", els.get("guide_url"), use_container_width=True)
    with link_cols[2]:
        st.link_button("DART 공시검색", els.get("notice_url"), use_container_width=True)


def render_etf_recommendation_section(snapshot: dict[str, Any]) -> None:
    st.markdown('<div class="section-title">CAN SLIM ETF 매수 적격성</div>', unsafe_allow_html=True)
    st.caption(f"ETF screener version: {APP_VERSION}")
    render_etf_market_status(snapshot)
    recommendations = build_etf_recommendations(snapshot)
    buy_now = recommendations.get("buy_now", [])
    watchlist = recommendations.get("watchlist", [])
    summary = recommendations.get("screen_summary", {})

    st.caption(
        "Leadership/Setup 점수와 매수 적격성을 분리합니다. BUY_READY만 현재 매수 가능 ETF에 표시합니다."
    )
    if summary:
        st.caption(
            f"검토 범위: {summary.get('universe_source', 'ETF universe')} "
            f"{summary.get('universe_count', 0):,}개 중 "
            f"한국/미국 투자국가·주식형·유동성 필터 {summary.get('screenable_count', 0):,}개, "
            f"1차 상위권 {summary.get('preliminary_count', 0):,}개, "
            f"상세 재계산 {summary.get('analyzed_count', 0):,}개 · "
            f"최종 가격 기준: {summary.get('price_source', '-')} · "
            f"거래량 기준 {summary.get('volume_threshold', 1.4):.1f}배 · "
            f"매수구간 피봇 +{summary.get('buy_zone_max_pct', 5):.0f}%"
        )

    if buy_now:
        st.markdown('<div class="section-title">현재 정식 매수 가능 ETF</div>', unsafe_allow_html=True)
        st.success(f"BUY_READY 조건을 충족한 ETF {len(buy_now)}개가 확인됐습니다.")
        render_etf_cards_grid(buy_now)
    else:
        st.info(
            "현재 정식 매수 가능 ETF 없음. BUY_READY 조건을 충족한 ETF가 없습니다. "
            "조건이 확인될 때까지 현금 보유와 관찰을 우선합니다."
        )

    st.markdown('<div class="section-title">관심 ETF TOP2</div>', unsafe_allow_html=True)
    st.caption(
        "관심 ETF는 매수 추천이 아니라 감시 우선순위입니다. 상태 라벨과 대기 사유를 먼저 확인하세요."
    )
    if watchlist:
        render_etf_cards_grid(watchlist)
    else:
        st.info("현재 관심 후보로 표시할 ETF가 없습니다. 유동성, 추세, 데이터 기준을 통과한 후보가 부족합니다.")


def render_etf_cards_grid(candidates: list[dict[str, Any]]) -> None:
    cols = st.columns(2)
    for idx, candidate in enumerate(candidates):
        with cols[idx % 2]:
            render_etf_candidate_card(candidate)


def render_etf_market_status(snapshot: dict[str, Any]) -> None:
    summaries = build_etf_market_summary(snapshot)
    cols = st.columns(2)
    for col, summary in zip(cols, summaries):
        with col:
            st.markdown(
                f"""
                <div class="region-card">
                  <div class="region-top">
                    <span class="region-name">{summary["label"]}</span>
                    <span class="regime-badge" style="{badge_style(summary["state_label"])}">{summary["state_label"]}</span>
                  </div>
                  <div class="region-benchmark">기준지수: {summary["benchmark"]}</div>
                  <div class="stat-grid">
                    <div><span>Last FTD</span><strong>{summary["ftd"]}</strong></div>
                    <div><span>분산일</span><strong>{summary["distribution_count"]}</strong></div>
                    <div><span>추세 위치</span><strong>{summary["nasdaq_position"]}</strong></div>
                  </div>
                </div>
                """,
                unsafe_allow_html=True,
            )


def etf_action_copy(candidate: dict[str, Any]) -> str:
    status = candidate.get("trading_status")
    copies = {
        "BUY_READY": "필수 필터를 통과했고 피봇~피봇+5% 구간에서 거래량 확인이 나왔습니다.",
        "VOLUME_CONFIRM": "가격은 매수구간에 있지만 돌파 거래량 확인이 부족합니다.",
        "PIVOT_APPROACH": "유효 피봇 아래에 있어 돌파와 거래량 확인을 기다립니다.",
        "NO_VALID_BASE": "상대강도는 좋아도 유효 베이스가 아직 확인되지 않았습니다.",
        "NO_VALID_PIVOT": "베이스 또는 피봇 신뢰도가 부족해 재산출을 기다립니다.",
        "EXTENDED": "피봇 대비 +5%를 넘어 신규 진입은 추격 위험이 큽니다.",
        "BELOW_50SMA": "50일선 필터를 통과하지 못해 회복 확인이 먼저입니다.",
        "MARKET_NOT_CONFIRMED": "기준 시장이 확정 상승장이 아니어서 신규 진입은 보류합니다.",
        "LIQUIDITY_FAIL": "거래량 또는 거래대금 기준이 부족해 추천 목록에서 제외합니다.",
        "DATA_INCOMPLETE": "가격, 거래량, 피봇 중 필수 데이터가 부족합니다.",
    }
    return copies.get(status, "관찰 후보입니다. 피봇과 거래량 확인이 필요합니다.")


def render_etf_candidate_card(candidate: dict[str, Any]) -> None:
    label = candidate.get("action_label", candidate.get("action", candidate.get("leader_label", "관찰")))
    positive_list = "".join(f"<li>{escape(reason)}</li>" for reason in candidate["positive_reasons"])
    risk_list = "".join(f"<li>{escape(reason)}</li>" for reason in candidate["risk_signals"])
    st.markdown(
        f"""
        <div class="market-card">
          <div class="card-head">
            <div>
              <h3>#{candidate.get("display_rank", candidate["leader_rank"])} {candidate["ticker"]} · {candidate["name"]}</h3>
              <p>{candidate["listing"]} · 투자국가 {candidate["country"]} · {candidate["index"]}</p>
            </div>
            <span class="regime-badge" style="{badge_style(label)}">{label}</span>
          </div>
          <div class="price-row">
            <strong>{format_number(candidate["last_price"])}</strong>
            <span class="{'up' if candidate["change_pct"] >= 0 else 'down'}">{format_pct(candidate["change_pct"])}</span>
          </div>
          <p class="explain">
            <strong>{etf_action_copy(candidate)}</strong><br>
            기준 시장: {candidate["market"]} · {candidate["market_state_label"]}<br>
            {candidate["note"]}
          </p>
          <div class="signal-row">
            <span>ETF CAN SLIM Score</span>
            <div class="meter"><span style="width:{candidate["can_slim_score"]}%"></span></div>
            <strong>{candidate["can_slim_score"]}</strong>
          </div>
          <div class="signal-row">
            <span>Leadership</span>
            <div class="meter"><span style="width:{candidate["leadership_score"]}%"></span></div>
            <strong>{candidate["leadership_score"]}</strong>
          </div>
          <div class="signal-row">
            <span>Setup</span>
            <div class="meter"><span style="width:{candidate["setup_score"]}%"></span></div>
            <strong>{candidate["setup_score"]}</strong>
          </div>
          <div class="stat-grid">
            <div><span>Trading Status</span><strong>{candidate["trading_status"]}</strong></div>
            <div><span>상대강도</span><strong>{candidate["leader_rank"]}위 · {candidate["leader_percentile"]}</strong></div>
            <div><span>60일 수익률</span><strong>{format_pct(candidate["return60"])}</strong></div>
          </div>
          <div class="ftd-line">
            <span>피봇</span><strong>{format_number(candidate["pivot"])} · 거리 {format_pct(candidate["pivot_distance_pct"])}</strong>
          </div>
          <div class="ftd-line">
            <span>Buy Zone</span>
            <strong>{format_number(candidate["buy_low"])} ~ {format_number(candidate["buy_high"])} · 거래량 {candidate["volume_ratio"]:.2f}배</strong>
          </div>
          <div class="ftd-line">
            <span>유동성</span>
            <strong>50일 거래량 {format_number(candidate["avg_volume50"], 0)} · 거래대금 {format_trading_value(candidate["avg_value50"], candidate)}</strong>
          </div>
          <div class="ftd-line">
            <span>21EMA / 50일선</span>
            <strong>{format_number(candidate["ma21"])} / {format_number(candidate["ma50"])}</strong>
          </div>
          <div class="ftd-line">
            <span>매도/방어</span>
            <strong>{candidate["sell_signal"]} · 손절 {format_number(candidate["stop_loss"])}</strong>
          </div>
          <div class="reason-block">
            <strong>Why Selected</strong>
            <ul>{positive_list}</ul>
            <strong>Risk Signals</strong>
            <ul>{risk_list}</ul>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )
    component_text = " · ".join(
        f"{name} {candidate['components'].get(name, 0)}점"
        for name in ["20일 상대강도", "60일 상대강도", "120일 상대강도", "추세 정렬", "신고가/리더"]
    )
    setup_text = " · ".join(
        f"{name} {candidate['components'].get(name, 0)}점"
        for name in ["유효 베이스", "피벗 품질", "피벗 거리", "거래량 확인", "리스크 구조"]
    )
    st.caption(
        f"Leadership: {component_text} · Setup: {setup_text} · "
        f"ETF 가격/거래량: {candidate['data_source']} · 지수 판단: {candidate['data_status']}"
    )


def render_product_guide() -> None:
    with st.expander("상품 추천 탭 판정 방식", expanded=False):
        st.markdown(
            """
            **1. 공개 ELS 청약 모니터**

            - 1순위로 금융투자협회 `파생결합증권등 청약정보 비교공시 > 청약중인상품` 데이터를 확인합니다.
            - 이 비교공시에는 발행사, 신용등급, 상품명, 기초자산, 만기일, 조건 충족시 연 수익률, 청약시작일, 청약종료일, 상품유형, 발행사 상세 링크가 포함됩니다.
            - 금투협 조회가 실패하면 한국투자증권 별도 ELS API 설정, 미래에셋 공개 ELS/DLS 검색, 현대차증권 공개 청약 표, 대신증권 공개 청약 표 순서로 보조 확인합니다.
            - 금투협 목록의 기초자산 요약 필드가 일부 누락된 경우에는 상품 상세 화면을 추가 확인해 기초자산을 보강합니다.
            - 상품명 또는 구조에 `ELS`, `주가연계증권`, `파생결합증권`이 있고, 기초자산이 `KOSPI`, `KOSDAQ`, `S&P`, `NASDAQ`, `EURO STOXX`, `NIKKEI`, `HSCEI` 같은 주가지수로만 구성된 상품을 순수 지수형 ELS로 분류합니다.
            - 청약 종료일이 지났거나 금투협 비고에 표시된 청약 종료 시간이 지난 상품은 목록에서 제외합니다.
            - 청약 가능한 순수 지수형 ELS 전체를 아래 100점 기준으로 점수화한 뒤 상위 5개만 보여줍니다.
            - **손실방어력 30점:** 만기상환 기준이 낮을수록, 노낙인 구조이거나 낙인 기준이 낮을수록, 조기상환 배리어 평균이 낮을수록 유리합니다. 낙인 기준은 40% 이하라면 30%와 35%를 추가로 차등하지 않고 같은 방어 구간으로 봅니다.
            - **기초자산 안정성 20점:** 기초자산 수가 적을수록, S&P 500·Euro Stoxx 50·KOSPI200·Nikkei225 같은 광범위 대표지수일수록 유리합니다.
            - **쿠폰 25점:** 쿠폰금리가 높을수록 더 유리하게 반영합니다. 특히 연 12~18% 구간은 금리 차이가 순위에 더 잘 반영되도록 연속 점수로 계산하고, 24% 초과 고쿠폰은 위험 보상 성격이 강하다고 보고 가산폭을 제한합니다.
            - **발행사 신용등급 15점:** AAA, AA+, AA, AA- 순으로 점수를 부여합니다.
            - **만기/조기상환 10점:** 통상적인 3년 만기와 3~4개월 단위 조기상환 구조를 우호적으로 봅니다.
            - TOP 5 목록은 발행사 신용위험 편중을 줄이기 위해 같은 증권사가 최대 2개까지만 들어오도록 보정합니다.
            - 판정은 80점 이상 `우선 검토`, 70점 이상 `검토 가능`, 60점 이상 `조건부 검토`, 60점 미만 `주의`로 표시합니다.

            **2. CAN SLIM ETF 매수 적격성**

            ETF는 붙임 문서의 개선 지침에 따라 **점수**, **매수 적격성**, **Trading Status**를 분리합니다.
            점수가 높다는 것은 강한 ETF일 수 있다는 뜻이지, 지금 바로 매수 가능하다는 뜻이 아닙니다.
            현재 매수 가능 ETF에는 오직 `BUY_READY` 상태만 들어갑니다. 없으면 0개를 그대로 표시합니다.

            - **ETF universe:** 한국투자증권 국내/해외 종목정보파일에서 국내상장 ETF와 미국상장 ETF를 가져옵니다. 레버리지·인버스 ETF는 제외합니다.
            - **추적 시장 필터:** `FTD/분산일 확인` 탭에서 추적하는 한국 또는 미국 주식에 투자하는 ETF만 점수화합니다. 상장지가 한국/미국이어도 콜롬비아·인도·일본 등 다른 국가 주식 ETF는 제외합니다.
            - **1차 점수화:** 추적 시장 필터를 통과한 universe에서 비주식형·저유동성·레버리지·인버스 상품을 제외한 뒤, 20일·60일·120일 수익률과 추세 위치를 일괄 계산해 상대강도 백분위를 먼저 만듭니다.
            - **상세 재계산:** 1차 상위권 ETF는 한투 일봉 API를 우선 사용해 OHLCV, 21EMA, 50일선, 200일선, 베이스, 피봇, 거래량 비율을 다시 계산합니다. 한투 일봉이 실패하면 Yahoo 가격으로 대체합니다.

            **Leadership Score**

            - 20일 상대강도 15점, 60일 상대강도 20점, 120일 상대강도 10점으로 후보군 내 상대강도를 봅니다.
            - 추세 정렬 10점은 가격이 21EMA, 50일선, 200일선 위에 있고 50일선이 상승 중인지 확인합니다.
            - 신고가·리더 순위 5점은 52주 고점 근접도와 주도 순위를 반영합니다.

            **Setup Score**

            - 유효 베이스 12점은 최소 기간, 깊이, 회복 구조를 봅니다.
            - 피벗 품질 8점은 베이스와 피벗이 신뢰할 만한지 봅니다.
            - 피벗 거리 8점은 현재가가 피벗 근처인지, 피벗~피벗+5% 매수구간 안인지 봅니다.
            - 거래량 확인 8점은 돌파일 거래량이 20일 평균 대비 1.4배 이상인지 봅니다.
            - 리스크 구조 4점은 50일선 이탈, 과도한 확장, 베이스 깊이를 감점합니다.

            **종합점수와 필수 필터**

            - `ETF CAN SLIM Score = 0.60 × Leadership Score + 0.40 × Setup Score`입니다.
            - 단, 시장 확인, 50일선, 유효 베이스, 유효 피벗, 매수구간, 거래량, 유동성은 필수 필터입니다.
            - 필수 필터를 하나라도 통과하지 못하면 점수가 높아도 `BUY_READY`가 될 수 없습니다.
            - `NO_VALID_BASE`는 Setup Score 상한을 45점, `EXTENDED`는 Setup Score 상한을 55점으로 제한합니다.

            **Trading Status**

            - **BUY_READY:** 필수 필터 통과, 피봇~피봇+5% 구간, 거래량 1.4배 이상입니다.
            - **VOLUME_CONFIRM:** 가격은 매수구간이지만 거래량 확인이 부족합니다.
            - **PIVOT_APPROACH:** 유효 피봇 아래라 돌파 확인을 기다립니다.
            - **NO_VALID_BASE:** 상대강도는 좋아도 유효 베이스가 없습니다.
            - **NO_VALID_PIVOT:** 피봇 신뢰도가 부족합니다.
            - **EXTENDED:** 피봇 대비 +5%를 넘어 추격 금지 구간입니다.
            - **BELOW_50SMA:** 50일선 필터를 통과하지 못했습니다.
            - **MARKET_NOT_CONFIRMED:** 기준 시장이 확정 상승장이 아닙니다.
            - **LIQUIDITY_FAIL:** 거래량 또는 거래대금 기준이 부족합니다.

            **화면 노출 정책**

            - 현재 매수 가능 ETF에는 `BUY_READY`만 표시합니다.
            - 관심 ETF TOP2는 매수 추천이 아니라 감시 우선순위입니다.
            - 관심 후보는 `VOLUME_CONFIRM`, `PIVOT_APPROACH`, `NO_VALID_BASE` 같은 대기 상태와 사유를 함께 보여줍니다.
            - `LIQUIDITY_FAIL`, 데이터 부족, 심각한 50일선 실패는 TOP2에서 제외합니다.

            이 탭의 목표는 매일 두 종목을 억지로 추천하는 것이 아니라, CAN SLIM 규율에 맞는 기회가 없을 때 **없음**을 정확하게 말하는 것입니다.
            """
        )


def render_trend_scoring_guide() -> None:
    st.markdown(
        """
        이 탭은 **William O'Neil / CAN SLIM의 M(시장 방향), 상대강도, 피벗 돌파, 거래량 확인**을
        지수 판단용으로 단순화한 보조 모델입니다. 핵심은 점수와 행동을 분리하는 것입니다.
        점수가 높아도 피벗·거래량·매수구간이 맞지 않으면 바로 매수 가능으로 표시하지 않습니다.

        **최종 점수 산식**

        `종합 점수 = Trend Score × 45% + Relative Strength Score × 30% + Setup Score × 25%`
        """
    )
    st.dataframe(
        [
            {
                "구분": "Trend Score",
                "조건": "가격 > 21EMA",
                "점수": "체크 1개",
                "해석": "단기 추세가 살아 있는지 봅니다.",
            },
            {
                "구분": "Trend Score",
                "조건": "가격 > 50SMA",
                "점수": "체크 1개",
                "해석": "오닐식 매수 후보에서 가장 중요한 중기 추세 필터입니다.",
            },
            {
                "구분": "Trend Score",
                "조건": "가격 > 200SMA",
                "점수": "체크 1개",
                "해석": "장기 하락 추세 안의 반등인지 아닌지 확인합니다.",
            },
            {
                "구분": "Trend Score",
                "조건": "21EMA·50SMA·200SMA가 각각 상승",
                "점수": "체크 3개",
                "해석": "가격만 위에 있는지보다 이동평균 자체의 방향을 더 중요하게 봅니다.",
            },
            {
                "구분": "Trend Score",
                "조건": "52주 고점 대비 -15% 이내",
                "점수": "체크 1개",
                "해석": "주도 지수는 보통 신고가권 근처에서 힘이 확인됩니다.",
            },
            {
                "구분": "Relative Strength",
                "조건": "20·60·120거래일 수익률",
                "점수": "최대 80점",
                "해석": "짧은 모멘텀, 중기 모멘텀, 반년 흐름을 함께 봅니다.",
            },
            {
                "구분": "Relative Strength",
                "조건": "52주 고점 근접도",
                "점수": "최대 20점",
                "해석": "고점에 가까울수록 상대적으로 강한 지수로 봅니다.",
            },
            {
                "구분": "Setup Score",
                "조건": "25거래일 Base 깊이와 위치",
                "점수": "최대 30점",
                "해석": "너무 깊지 않고 상단부에서 정리되는지 봅니다.",
            },
            {
                "구분": "Setup Score",
                "조건": "Pivot 대비 현재 위치",
                "점수": "최대 30점",
                "해석": "피벗 아래 접근, 피벗 돌파, +5% 이내 Buy Zone을 구분합니다.",
            },
            {
                "구분": "Setup Score",
                "조건": "Volume Ratio",
                "점수": "최대 25점",
                "해석": "오늘 거래량이 20일 평균 대비 얼마나 강한지 봅니다. 1.4배 이상을 강한 확인으로 봅니다.",
            },
        ],
        hide_index=True,
        use_container_width=True,
    )
    st.markdown(
        """
        **Action 판정**

        - **매수 가능:** 가격이 피벗을 돌파했고, 피벗~피벗+5% Buy Zone 안이며, Volume Ratio가 1.4배 이상입니다.
        - **거래량 확인:** 가격은 피벗을 돌파했지만 거래량 확인이 부족합니다.
        - **피벗 접근 대기:** 피벗 아래에 있어 돌파 확인을 기다립니다.
        - **베이스 관찰:** 추세는 나쁘지 않지만 유효한 Base/Pivot이 부족합니다.
        - **추격 금지:** 피벗 대비 +5%를 넘어 신규 진입에는 늦었다고 봅니다.
        - **단기 방어/회복 대기:** 21EMA 또는 50SMA 아래로 내려와 신규 매수보다 방어와 회복 확인이 먼저입니다.

        **수익률 계산**

        20·60·120·252거래일 수익률은 `현재가 / 과거가 - 1`에 100을 곱한 값입니다.
        이미 퍼센트 단위로 계산하기 때문에 화면에서 한 번 더 100을 곱하지 않습니다.

        이 탭은 FTD/분산일 확인 탭의 팔로우쓰루데이/분산일 판정을 대체하지 않고,
        **현재 지수가 매수 가능한 위치인지**를 보조적으로 확인하는 용도입니다.
        """
    )
    st.caption("앱 버전: trend-oneil-v3")


def render_risk_scoring_guide() -> None:
    st.markdown(
        """
        이 탭은 CNN Fear & Greed Index처럼 여러 위험 항목을 각각 0~100점으로 환산한 뒤 평균내는 방식에서 아이디어를 가져왔습니다.
        다만 옵션, 채권, VIX 같은 외부 심리 데이터는 쓰지 않고, 현재 앱이 안정적으로 가져오는 지수 가격·거래량 데이터만 사용합니다.

        **최종 리스크 점수 산식**

        `최종 점수 = (추세 방어력 + 52주 낙폭 + RSI 과열/침체 + 변동성 부담 + 분산일 부담) / 5`
        """
    )
    st.dataframe(
        [
            {
                "항목": "추세 방어력",
                "점수 산식": "가격이 50·200일선 위이고 200일선 상승: 100점 / 200일선 위와 200일선 보합 이상: 80점 / 200일선 위: 65점 / 50일선 위: 50점 / 그 외: 25점",
                "의미": "추세가 무너지지 않았는지 보는 방어력 점수입니다.",
            },
            {
                "항목": "52주 낙폭",
                "점수 산식": "52주 고점 대비 -5% 이내: 100점 / -10% 이내: 80점 / -15% 이내: 60점 / -20% 이내: 40점 / 그보다 깊으면 20점",
                "의미": "고점 대비 낙폭이 깊을수록 회복 부담이 크다고 봅니다.",
            },
            {
                "항목": "RSI 과열/침체",
                "점수 산식": "RSI 45~65: 100점 / 40~45 또는 65~70: 80점 / 35~40 또는 70~75: 55점 / 30~35 또는 75~80: 30점 / 30 미만 또는 80 초과: 10점",
                "의미": "과열과 침체를 모두 위험으로 봅니다.",
            },
            {
                "항목": "변동성 부담",
                "점수 산식": "20일 변동성 / 최근 1년 중앙값 <= 0.8배: 100점 / <=1.0배: 85점 / <=1.25배: 65점 / <=1.5배: 45점 / <=2.0배: 25점 / 초과: 10점",
                "의미": "평소보다 변동성이 커질수록 위험 점수를 낮춥니다.",
            },
            {
                "항목": "분산일 부담",
                "점수 산식": "활성 분산일 0~1회: 100점 / 2~3회: 75점 / 4~5회: 40점 / 6회 이상: 10점. 최근 11거래일 집중이면 최대 40점으로 제한",
                "의미": "기관성 매도 압력이 누적되거나 짧은 기간에 몰리면 위험하게 봅니다.",
            },
        ],
        hide_index=True,
        use_container_width=True,
    )
    st.markdown(
        """
        **최종 점수 계산**

        다섯 항목의 점수를 같은 비중으로 평균냅니다.

        예: 추세 방어력 80점, 52주 낙폭 60점, RSI 100점, 변동성 65점, 분산일 75점이면  
        `(80 + 60 + 100 + 65 + 75) / 5 = 76점`입니다.

        **판정 구간**

        - **매수 우위:** 65점 이상. 주요 위험 항목이 전반적으로 낮습니다.
        - **중립/관망:** 45점 이상 65점 미만. 일부 위험이 올라와 있어 추격보다 확인이 필요합니다.
        - **매도/방어:** 45점 미만. 추세 훼손, 낙폭, 과열/침체, 변동성, 분산일 부담 중 여러 항목이 악화된 상태입니다.

        이 점수는 공식 투자등급이 아니라, **현재 지수에서 방어가 필요한지 확인하는 보조 위험 점검표**입니다.
        """
    )
    st.caption("앱 버전: risk-v3-score-formula")


def render_oneil_rules() -> None:
    st.markdown('<div class="section-title">판정 기준</div>', unsafe_allow_html=True)
    with st.expander("분산일 판정 기준"):
        st.markdown(
            """
            - **분산일:** 지수가 0.2% 이상 하락하고 거래량 기준 데이터가 전일보다 증가
            - **스톨링:** 0% 이상 0.4% 미만 상승, 일중 범위 하단 절반 마감, 거래량 증가,
              직전 2일 중 하루가 0.2% 이상 상승
            - **제거:** 발생 후 25거래일 경과 또는 해당 종가 대비 지수가 5% 상승
            - **집중 경고:** 최근 11거래일 내 활성 분산 신호 4회 이상
            """
        )
    with st.expander("팔로우쓰루데이 판정 기준"):
        st.info(
            "신호 평가는 팔로우쓰루데이가 얼마나 믿을 만한지 보여줍니다. "
            "발생 시점과 발생 직후 시장 움직임을 함께 확인합니다."
        )
        st.markdown(
            """
            - **랠리 첫날:** 지수가 전일보다 상승 마감하거나 일중 범위 상단 절반에서 마감
            - **카운트 재시작:** 이후 지수가 랠리 첫날 저가를 하향 돌파
            - **팔로우쓰루데이:** 랠리 4일차 이후 지수가 기준 상승률 이상 오르고 거래량 기준 데이터가 전일보다 증가
            - **상승률 기준:** KOSPI/KOSPI 200/S&P 500은 1.25% 이상, 나스닥종합은 1.70% 이상
            - **거래량 기준:** 한국 지수의 최근 네이버 구간은 Npay 지수 거래량을 우선 사용하고, 미국 지수와 과거 보강 구간은 ETF 대체 거래량을 사용
            - **분산일 카운트:** 유효한 팔로우쓰루데이가 있으면 그 FTD 이후 발생한 활성 분산일만 현재 상승 국면의 부담으로 계산
            - **신호 유지:** 한 번 확인된 팔로우쓰루데이는 랠리 첫날 저가 하향 돌파 또는 활성 분산 신호 6회 이상 등 소멸 조건이 나오기 전까지 유지
            - **미국시장 확인:** 나스닥종합 또는 S&P 500 중 하나에서 유효 팔로우쓰루데이가 발생하면 인정
            - **신호 평가 - 양호:** 통상적인 4~7일차에 거래량 증가와 함께 발생
            - **신호 평가 - 주의:** 발생 후 5거래일 안에 분산일이 나타나 매도 압력이 확인됨
            - **신호 평가 - 늦은 확인:** 랠리 8일차 이후 늦게 발생해 일반적인 신호보다 보수적으로 판단
            - **신호 평가 - 실패:** 발생 후 랠리 첫날 저가를 깨서 상승 시도가 무효화됨
            """
        )


def main() -> None:
    try:
        dashboard()
    except Exception as exc:
        st.error("앱을 불러오는 중 문제가 발생했습니다. 잠시 후 새로고침해 주세요.")
        st.caption(f"오류 내용: {exc}")


if __name__ == "__main__":
    main()
