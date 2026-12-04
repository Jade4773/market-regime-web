import unittest
from unittest.mock import patch

import pandas as pd

from market_pulse.rules import find_active_market_cycle
from market_pulse.ui import (
    ftd_display_status,
    render_consensus_card,
    render_ftd_overview,
    render_market_card,
)


def cycle_frame(*later_rows):
    rows = [
        (100, 99, 102, 100),
        (101, 98, 102, 100),
        (101.1, 99, 102, 100),
        (101.2, 100, 102, 100),
        (104, 102, 105, 200),
        *later_rows,
    ]
    df = pd.DataFrame(
        rows,
        columns=["Close", "Low", "High", "Volume"],
        index=pd.bdate_range("2026-07-06", periods=len(rows)),
    )
    df["pct_change"] = df["Close"].pct_change() * 100
    df["volume_up"] = df["Volume"].gt(df["Volume"].shift())
    return df


class FtdMonitorTest(unittest.TestCase):
    def test_follow_through_stays_valid_beyond_three_sessions(self):
        df = cycle_frame(*[(104, 102, 105, 100)] * 5)
        _, ftd, invalidation = find_active_market_cycle(df, 1.25)

        self.assertTrue(ftd["is_active"])
        self.assertEqual(ftd["date"], "2026-07-10")
        self.assertEqual(ftd["age_sessions"], 5)
        self.assertIsNone(invalidation)

    def test_invalidation_is_available_even_when_no_rally_is_active(self):
        df = cycle_frame((98, 97, 106, 250))
        rally, ftd, invalidation = find_active_market_cycle(df, 1.25)

        self.assertIsNone(rally)
        self.assertIsNone(ftd)
        self.assertEqual(invalidation["ftd_date"], "2026-07-10")
        self.assertEqual(invalidation["date"], "2026-07-13")
        self.assertIn("랠리 첫날 저가", invalidation["reason"])

    def test_distribution_reset_records_the_invalidation_reason(self):
        df = cycle_frame(*[(104 - i * 0.4, 100, 105, 200 + i) for i in range(1, 7)])
        _, ftd, invalidation = find_active_market_cycle(df, 1.25)

        self.assertIsNone(ftd)
        self.assertEqual(invalidation["date"], "2026-07-20")
        self.assertIn("활성 분산 신호 6회", invalidation["reason"])

    def test_new_active_and_provisional_have_distinct_labels(self):
        item = {
            "last_date": "2026-07-10",
            "data_status": "마감 기준",
            "follow_through": {"date": "2026-07-10", "is_active": True, "age_sessions": 0},
        }
        self.assertEqual(ftd_display_status(item)[1], "new")
        item["data_status"] = "장중 잠정"
        self.assertEqual(ftd_display_status(item)[1], "provisional")
        item["last_date"] = "2026-07-13"
        item["follow_through"]["age_sessions"] = 1
        self.assertEqual(ftd_display_status(item)[1], "new")
        item["data_status"] = "마감 기준"
        self.assertEqual(ftd_display_status(item)[1], "active")

    def test_overview_shows_active_ftd_with_caution_and_excludes_invalidated_ftd(self):
        item = {
            "name": "KOSPI",
            "last_date": "2026-07-17",
            "regime": "주의",
            "explanation": "50일선 이탈을 확인해야 합니다.",
            "follow_through": {"date": "2026-07-10", "is_active": True, "age_sessions": 5},
        }
        invalidated = {"name": "나스닥종합", "follow_through": {"is_active": False}}
        with patch("market_pulse.ui.st.markdown") as markdown, patch("market_pulse.ui.st.button"):
            render_ftd_overview([item, invalidated])

        html = markdown.call_args.args[0]
        self.assertIn("FTD 유효", html)
        self.assertIn("2026-07-10 발생", html)
        self.assertIn("50일선 이탈", html)
        self.assertNotIn("나스닥종합", html)
        self.assertNotIn("ftd-monitor fresh", html)

    def test_cards_without_ftd_keep_the_badge_stack_in_one_html_block(self):
        item = {
            "ticker": "^IXIC",
            "name": "나스닥종합",
            "last_date": "2026-07-17",
            "close": 25000,
            "change_pct": 0.1,
            "regime": "매도/방어",
            "explanation": "유효 FTD 없음",
            "score": 24,
            "consensus": {"opinion": "매도/방어", "explanation": "방어 우세", "score": 24},
            "signals": {},
            "volume_change_pct": 1,
            "volume_ticker": "^IXIC",
            "distribution_count": 0,
            "distribution_cluster_count": 0,
            "distribution_clustered": False,
            "ma50": 24500,
            "follow_through": None,
        }
        for render in (render_consensus_card, render_market_card):
            with (
                self.subTest(card=render.__name__),
                patch("market_pulse.ui.st.markdown") as markdown,
                patch("market_pulse.ui.st.caption"),
                patch("market_pulse.ui.render_signal_jump_buttons"),
            ):
                render(item)

                html = markdown.call_args.args[0]
                stack = html.split('<div class="badge-stack">', 1)[1].split("</div>", 1)[0]
                self.assertTrue(all(line.strip() for line in stack.strip().splitlines()))
                self.assertIn('class="regime-badge"', stack)
                self.assertNotIn('class="ftd-badge', stack)
