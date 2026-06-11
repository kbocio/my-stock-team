#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""report-pptx: 종목 리서치 마크다운(reports/{종목명}.md)을 디자인된 PPTX로 변환.

사용법:
    python build_pptx.py <종목명>                 # reports/<종목명>.md -> reports/<종목명>.pptx
    python build_pptx.py --in <경로.md> --out <경로.pptx>

설계 사양 (CLAUDE.md 산출물 규칙 + 사용자 사양):
  · 슬라이드 순서 고정: 표지 → 종목 개요 → 재무 요약(표·최근3개년) → 가격/추세(차트)
                        → 뉴스·심리 → 리스크 → 한 줄 종합
  · 디자인: KB 옐로우(#FFBC00) 포인트 + 그레이/화이트 본문, 차분한 금융 톤
  · 한글 폰트: 맑은 고딕 하나로 고정
  · 수치 옆 (출처/기준일)은 원문 그대로 보존 — 출처 없는 숫자를 새로 만들지 않음
  · 매수/매도·목표가 단정 표현은 변환 전 경고(가드레일)
  · 표는 슬라이드 밖으로 잘리지 않게 행 수·폰트 자동 축소
"""
from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

from pptx import Presentation
from pptx.chart.data import CategoryChartData
from pptx.dml.color import RGBColor
from pptx.enum.chart import XL_CHART_TYPE, XL_LEGEND_POSITION
from pptx.enum.text import MSO_ANCHOR, PP_ALIGN
from pptx.util import Emu, Pt

# ──────────────────────────────────────────────────────────────────────────
# 디자인 시스템
# ──────────────────────────────────────────────────────────────────────────
FONT = "맑은 고딕"                      # 한글 폰트 단일 고정 (글자 깨짐 방지)
KB_YELLOW = RGBColor(0xFF, 0xBC, 0x00)  # 포인트색
INK = RGBColor(0x33, 0x33, 0x33)        # 본문 진회색
SUBTLE = RGBColor(0x77, 0x77, 0x77)     # 보조 회색
LINE = RGBColor(0xE0, 0xE0, 0xE0)       # 옅은 구분선
ROW_ALT = RGBColor(0xF7, 0xF7, 0xF7)    # 표 줄무늬
WHITE = RGBColor(0xFF, 0xFF, 0xFF)
HEADER_INK = RGBColor(0x20, 0x20, 0x20)  # 노란 헤더 위 글자

# 16:9 슬라이드 (EMU). 1 inch = 914400 EMU
SLIDE_W = Emu(12192000)
SLIDE_H = Emu(6858000)
MARGIN = Emu(640080)                     # 좌우 0.7"
CONTENT_TOP = Emu(1500000)               # 제목 아래 본문 시작
CONTENT_W = Emu(SLIDE_W - 2 * MARGIN)
CONTENT_BOTTOM = Emu(SLIDE_H - 520000)   # 하단 여백(잘림 방지 기준선)

DISCLAIMER = "본 리포트는 학습·연구 목적의 분석이며 투자 권유가 아닙니다."

# 단정/권유 표현 가드레일 (발견 시 경고만 — 자동 삭제하지 않음)
FORBIDDEN = [
    r"지금\s*(사|매수|파|매도)", r"매수\s*하(세요|십시오|자)", r"매도\s*하(세요|십시오|자)",
    r"꼭\s*사", r"반드시\s*(사|매수|팔|매도)", r"목표가(는|\s)\s*[\d,]+\s*원",
    r"강력\s*추천", r"무조건",
]


# ──────────────────────────────────────────────────────────────────────────
# 마크다운 파싱
# ──────────────────────────────────────────────────────────────────────────
class Section:
    def __init__(self, heading: str):
        self.heading = heading
        self.paras: list[str] = []      # 일반 문단
        self.bullets: list[str] = []    # 불릿
        self.tables: list[list[list[str]]] = []  # [표][행][셀]


def _clean_heading(h: str) -> str:
    """번호·원문자·이모지 제거해 키워드 매칭용으로 정규화."""
    h = re.sub(r"[#*`]", "", h).strip()
    h = re.sub(r"^[①-⑳0-9]+[.)\s]*", "", h)
    h = re.sub(r"[^\w가-힣 /·]", "", h).strip()
    return h


def _inline(text: str) -> str:
    """인라인 마크다운 제거(**bold**, `code`, [txt](url))."""
    text = re.sub(r"\[([^\]]+)\]\([^)]*\)", r"\1", text)
    text = re.sub(r"[*`_]", "", text)
    return text.strip()


def parse_markdown(md: str) -> tuple[str, list[Section]]:
    """마크다운을 (문서 제목, 섹션 리스트)로 파싱."""
    lines = md.splitlines()
    title = ""
    sections: list[Section] = []
    cur = Section("__preamble__")
    tbl_buf: list[str] = []

    def flush_table():
        nonlocal tbl_buf
        rows = _parse_table(tbl_buf)
        if rows:
            cur.tables.append(rows)
        tbl_buf = []

    for raw in lines:
        line = raw.rstrip()
        # 표 라인 누적
        if line.lstrip().startswith("|"):
            tbl_buf.append(line.strip())
            continue
        elif tbl_buf:
            flush_table()

        m = re.match(r"^(#{1,6})\s+(.*)$", line)
        if m:
            level, text = len(m.group(1)), _inline(m.group(2))
            if level == 1 and not title:
                title = text
                continue
            cur = Section(text)
            sections.append(cur)
            continue

        bm = re.match(r"^\s*[-*]\s+(.*)$", line)
        nm = re.match(r"^\s*\d+\.\s+(.*)$", line)
        if bm:
            cur.bullets.append(_inline(bm.group(1)))
        elif nm:
            cur.bullets.append(_inline(nm.group(1)))
        elif line.strip():
            cur.paras.append(_inline(line.strip()))

    if tbl_buf:
        flush_table()
    if cur.heading == "__preamble__" and not sections:
        sections.append(cur)
    return title, sections


def _parse_table(buf: list[str]) -> list[list[str]]:
    """마크다운 표 → 행렬. 구분선(---) 행은 제거."""
    rows = []
    for ln in buf:
        cells = [c.strip() for c in ln.strip().strip("|").split("|")]
        if all(re.fullmatch(r":?-{2,}:?", c) or c == "" for c in cells) and rows:
            continue  # 헤더 구분선
        rows.append([_inline(c) for c in cells])
    # 셀 수 정규화
    if not rows:
        return []
    ncol = max(len(r) for r in rows)
    return [r + [""] * (ncol - len(r)) for r in rows]


# ──────────────────────────────────────────────────────────────────────────
# 섹션 → 슬라이드 분류
# ──────────────────────────────────────────────────────────────────────────
SLIDE_SPECS = [
    ("개요",   ["개요", "overview", "기업", "사업"]),
    ("재무",   ["재무", "financ", "실적", "손익"]),
    ("가격추세", ["가격", "추세", "차트", "주가", "price", "chart", "기술"]),
    ("뉴스심리", ["뉴스", "심리", "센티", "sentiment", "이슈"]),
    ("리스크", ["리스크", "위험", "risk"]),
    ("종합",   ["종합", "결론", "의견", "요약", "summary", "한 줄"]),
]


def classify(sections: list[Section]) -> dict[str, Section]:
    """섹션 heading 키워드로 7개 슬롯에 배정. 먼저 매칭된 것을 우선."""
    buckets: dict[str, Section] = {}
    for sec in sections:
        h = _clean_heading(sec.heading).lower()
        if not h or h == "__preamble__":
            continue
        for key, kws in SLIDE_SPECS:
            if key in buckets:
                continue
            if any(kw in h for kw in kws):
                buckets[key] = sec
                break
    return buckets


def find_basis_date(md: str) -> str:
    """문서 전체에서 기준일/작성일 날짜를 추출."""
    m = re.search(r"(기준일|작성일|기준)\s*[:：]?\s*(\d{4}[-./]\d{1,2}[-./]\d{1,2})", md)
    if m:
        return m.group(2).replace(".", "-").replace("/", "-")
    m = re.search(r"\b(\d{4}[-./]\d{1,2}[-./]\d{1,2})\b", md)
    return m.group(1).replace(".", "-").replace("/", "-") if m else ""


# ──────────────────────────────────────────────────────────────────────────
# 숫자/표 유틸
# ──────────────────────────────────────────────────────────────────────────
def to_number(s: str):
    """'78,300원', '+12.3%', '(1.2)' 등을 float로. 실패 시 None."""
    if s is None:
        return None
    t = s.strip()
    neg = t.startswith("(") and t.endswith(")")
    t = re.sub(r"[^\d.\-]", "", t.replace(",", ""))
    if t in ("", "-", ".", "--"):
        return None
    try:
        v = float(t)
        return -v if neg else v
    except ValueError:
        return None


YEAR_RE = re.compile(r"(19|20)\d{2}")


def slice_recent_years(table: list[list[str]], keep: int = 3) -> list[list[str]]:
    """헤더에 연도가 있으면 라벨열 + 최근 N개 연도열만 남긴다 (재무 최근 3개년)."""
    if not table:
        return table
    header = table[0]
    year_cols = [i for i, c in enumerate(header) if YEAR_RE.search(c)]
    if len(year_cols) <= keep:
        return table
    keep_cols = [0] + year_cols[-keep:]
    return [[row[i] if i < len(row) else "" for i in keep_cols] for row in table]


def cap_rows(table: list[list[str]], max_body: int) -> tuple[list[list[str]], bool]:
    """헤더 1 + 본문 max_body 로 제한. 넘치면 잘라내고 truncated=True."""
    if len(table) <= max_body + 1:
        return table, False
    return table[: max_body + 1], True


# ──────────────────────────────────────────────────────────────────────────
# 렌더링 헬퍼
# ──────────────────────────────────────────────────────────────────────────
def _set_font(run, size, bold=False, color=INK):
    run.font.name = FONT
    run.font.size = Pt(size)
    run.font.bold = bold
    run.font.color.rgb = color
    # 동아시아 폰트도 동일 지정 (한글 깨짐 방지)
    rPr = run._r.get_or_add_rPr()
    latin = rPr.find("{http://schemas.openxmlformats.org/drawingml/2006/main}latin")
    ea = rPr.makeelement("{http://schemas.openxmlformats.org/drawingml/2006/main}ea", {"typeface": FONT})
    rPr.append(ea)
    if latin is None:
        rPr.append(rPr.makeelement("{http://schemas.openxmlformats.org/drawingml/2006/main}latin", {"typeface": FONT}))


def add_textbox(slide, left, top, width, height, anchor=MSO_ANCHOR.TOP):
    box = slide.shapes.add_textbox(left, top, width, height)
    tf = box.text_frame
    tf.word_wrap = True
    tf.vertical_anchor = anchor
    return box, tf


def _para(tf, text, size, *, bold=False, color=INK, align=PP_ALIGN.LEFT,
          bullet=False, space_after=6, first=False):
    p = tf.paragraphs[0] if first and not tf.paragraphs[0].runs else tf.add_paragraph()
    p.alignment = align
    p.space_after = Pt(space_after)
    if bullet:
        text = "•  " + text
    run = p.add_run()
    run.text = text
    _set_font(run, size, bold=bold, color=color)
    return p


def add_bg(slide, fill=WHITE):
    slide.background.fill.solid()
    slide.background.fill.fore_color.rgb = fill


def add_accent_bar(slide):
    """좌상단 KB 옐로우 세로 포인트 바."""
    bar = slide.shapes.add_shape(1, MARGIN, Emu(560000), Emu(96000), Emu(620000))
    bar.fill.solid(); bar.fill.fore_color.rgb = KB_YELLOW
    bar.line.fill.background()
    bar.shadow.inherit = False


def add_header(slide, title, kicker=""):
    """슬라이드 상단 제목 + 포인트 바 + 하단 얇은 라인."""
    add_bg(slide)
    add_accent_bar(slide)
    _, tf = add_textbox(slide, Emu(MARGIN + 170000), Emu(540000),
                        Emu(CONTENT_W - 170000), Emu(680000))
    if kicker:
        _para(tf, kicker, 11, color=SUBTLE, first=True, space_after=2)
        _para(tf, title, 26, bold=True, color=INK)
    else:
        _para(tf, title, 26, bold=True, color=INK, first=True)
    # 하단 푸터 라인 + 디스클레이머
    foot = slide.shapes.add_shape(1, MARGIN, Emu(SLIDE_H - 360000),
                                  CONTENT_W, Emu(9000))
    foot.fill.solid(); foot.fill.fore_color.rgb = LINE; foot.line.fill.background()
    foot.shadow.inherit = False
    _, ftf = add_textbox(slide, MARGIN, Emu(SLIDE_H - 330000), CONTENT_W, Emu(260000))
    _para(ftf, DISCLAIMER, 8, color=SUBTLE, first=True, space_after=0)


def add_table(slide, table, top, *, max_body=7):
    """디자인된 표를 그린다. 행 초과 시 잘라내고 (이하 생략) 표기. 반환: 표 하단 y."""
    table, truncated = cap_rows(table, max_body)
    nrow, ncol = len(table), len(table[0])

    # 폰트/행높이: 열·행 수에 따라 자동 축소 (슬라이드 밖 잘림 방지)
    body_size = 12 if ncol <= 4 else (11 if ncol <= 6 else 9.5)
    if nrow > 6:
        body_size = min(body_size, 10)
    row_h = Emu(int(min(430000, max(300000, (CONTENT_BOTTOM - top) / nrow))))
    total_h = Emu(int(row_h) * nrow)

    gfx = slide.shapes.add_table(nrow, ncol, MARGIN, top, CONTENT_W, total_h)
    tbl = gfx.table
    tbl.first_row = False; tbl.horz_banding = False
    # 첫 열은 넓게, 나머지 균등
    first_w = int(CONTENT_W * (0.30 if ncol > 3 else 0.34))
    rest = int((int(CONTENT_W) - first_w) / (ncol - 1)) if ncol > 1 else int(CONTENT_W)
    tbl.columns[0].width = Emu(first_w)
    for j in range(1, ncol):
        tbl.columns[j].width = Emu(rest)

    for i, row in enumerate(table):
        tbl.rows[i].height = row_h
        for j in range(ncol):
            cell = tbl.cell(i, j)
            cell.margin_left = Emu(70000); cell.margin_right = Emu(70000)
            cell.margin_top = Emu(20000); cell.margin_bottom = Emu(20000)
            cell.vertical_anchor = MSO_ANCHOR.MIDDLE
            is_head = (i == 0)
            cell.fill.solid()
            if is_head:
                cell.fill.fore_color.rgb = KB_YELLOW
            else:
                cell.fill.fore_color.rgb = ROW_ALT if i % 2 == 0 else WHITE
            tf = cell.text_frame; tf.word_wrap = True
            p = tf.paragraphs[0]
            p.alignment = PP_ALIGN.LEFT if j == 0 else PP_ALIGN.RIGHT
            run = p.add_run(); run.text = row[j] if j < len(row) else ""
            _set_font(run, body_size, bold=is_head,
                      color=HEADER_INK if is_head else INK)

    bottom = Emu(int(top) + int(total_h))
    if truncated:
        _, tf = add_textbox(slide, MARGIN, bottom, CONTENT_W, Emu(220000))
        _para(tf, "(지면 관계상 일부 행 생략 — 전체는 원문 참조)", 8.5,
              color=SUBTLE, first=True, space_after=0)
        bottom = Emu(int(bottom) + 220000)
    return bottom


def add_bullets(slide, items, top, *, size=13, max_items=6, width=None):
    width = width or CONTENT_W
    _, tf = add_textbox(slide, MARGIN, top, width, Emu(CONTENT_BOTTOM - top))
    shown = items[:max_items]
    for k, it in enumerate(shown):
        if not it.strip():
            continue
        _para(tf, it, size, bullet=True, first=(k == 0), space_after=8, color=INK)
    return tf


def first_table(sec: Section):
    return sec.tables[0] if sec and sec.tables else None


# ──────────────────────────────────────────────────────────────────────────
# 슬라이드 빌더
# ──────────────────────────────────────────────────────────────────────────
def slide_cover(prs, name, basis_date, subtitle):
    s = prs.slides.add_slide(prs.slide_layouts[6])
    add_bg(s)
    # 좌측 굵은 KB 옐로우 밴드
    band = s.shapes.add_shape(1, 0, 0, Emu(220000), SLIDE_H)
    band.fill.solid(); band.fill.fore_color.rgb = KB_YELLOW; band.line.fill.background()
    band.shadow.inherit = False
    _, tf = add_textbox(s, Emu(900000), Emu(2300000), Emu(10000000), Emu(2400000))
    _para(tf, "종목 리서치 리포트", 15, color=SUBTLE, first=True, space_after=14)
    _para(tf, name, 48, bold=True, color=INK, space_after=10)
    if subtitle:
        _para(tf, subtitle, 16, color=SUBTLE, space_after=18)
    meta = f"작성일 {basis_date}" if basis_date else "작성일 —"
    _para(tf, meta, 13, color=INK, space_after=4)
    _para(tf, "가치·펀더멘탈 관점 · 장기 보유", 12, color=SUBTLE)
    _, dtf = add_textbox(s, Emu(900000), Emu(SLIDE_H - 520000), Emu(10000000), Emu(300000))
    _para(dtf, DISCLAIMER, 9, color=SUBTLE, first=True)


def slide_overview(prs, sec):
    s = prs.slides.add_slide(prs.slide_layouts[6])
    add_header(s, "종목 개요", "OVERVIEW")
    top = CONTENT_TOP
    tbl = first_table(sec)
    if tbl:
        top = add_table(s, tbl, top, max_body=6)
        top = Emu(int(top) + 200000)
    items = (sec.bullets or sec.paras) if sec else ["개요 정보가 원문에 없습니다."]
    if items:
        add_bullets(s, items, top, max_items=5)


def slide_financials(prs, sec):
    s = prs.slides.add_slide(prs.slide_layouts[6])
    add_header(s, "재무 요약", "FINANCIALS · 최근 3개년")
    top = CONTENT_TOP
    tbl = first_table(sec)
    if tbl:
        tbl = slice_recent_years(tbl, keep=3)   # 최근 3개년으로 축약
        top = add_table(s, tbl, top, max_body=7)
        top = Emu(int(top) + 200000)
    else:
        _, tf = add_textbox(s, MARGIN, top, CONTENT_W, Emu(400000))
        _para(tf, "재무 표가 원문에 없습니다.", 12, color=SUBTLE, first=True)
        top = Emu(int(top) + 400000)
    if sec and sec.bullets:
        add_bullets(s, sec.bullets, top, size=12, max_items=3)


def _chart_from_table(tbl):
    """표에서 (카테고리, 시리즈명, 값들)을 추출. 실패 시 None."""
    if not tbl or len(tbl) < 2:
        return None
    header = tbl[0]
    cats = [c for c in header[1:] if c]
    if len(cats) < 2:
        return None
    # 가격/종가 우선, 없으면 첫 숫자 행
    best = None
    for row in tbl[1:]:
        label = row[0]
        vals = [to_number(c) for c in row[1:1 + len(cats)]]
        if sum(v is not None for v in vals) >= max(2, len(cats) - 1):
            score = 2 if re.search(r"종가|가격|price|종합", label, re.I) else 1
            if best is None or score > best[0]:
                best = (score, label, [v if v is not None else 0.0 for v in vals])
    if not best:
        return None
    return cats, best[1], best[2]


def slide_price(prs, sec):
    s = prs.slides.add_slide(prs.slide_layouts[6])
    add_header(s, "가격 / 추세", "PRICE & TREND")
    top = CONTENT_TOP
    chart = _chart_from_table(first_table(sec)) if sec else None
    if chart:
        cats, series_name, vals = chart
        cd = CategoryChartData()
        cd.categories = cats
        cd.add_series(series_name, vals)
        cx = Emu(int(CONTENT_W * 0.60))
        gframe = s.shapes.add_chart(XL_CHART_TYPE.LINE_MARKERS, MARGIN, top,
                                    cx, Emu(3500000), cd)
        ch = gframe.chart
        ch.has_legend = True
        ch.legend.position = XL_LEGEND_POSITION.BOTTOM
        ch.legend.include_in_layout = False
        ch.has_title = False
        try:
            plot = ch.plots[0]
            plot.series[0].format.line.color.rgb = KB_YELLOW
            plot.series[0].format.line.width = Pt(2.25)
            for ax in (ch.category_axis, ch.value_axis):
                ax.tick_labels.font.size = Pt(10)
                ax.tick_labels.font.name = FONT
        except Exception:
            pass
        # 우측 추세 코멘트
        bx = Emu(int(MARGIN) + int(cx) + 220000)
        bw = Emu(int(CONTENT_W) - int(cx) - 220000)
        _, tf = add_textbox(s, bx, top, bw, Emu(3500000))
        _para(tf, "추세 코멘트", 12, bold=True, color=INK, first=True, space_after=8)
        for k, b in enumerate((sec.bullets or sec.paras)[:5]):
            _para(tf, b, 10.5, bullet=True, color=INK, space_after=7)
    else:
        # 차트 불가 → 표/불릿 폴백
        tbl = first_table(sec)
        if tbl:
            top = add_table(s, tbl, top, max_body=6)
            top = Emu(int(top) + 180000)
        add_bullets(s, (sec.bullets or sec.paras) if sec else
                    ["가격·추세 데이터가 원문에 없습니다."], top, size=12, max_items=4)


def slide_news(prs, sec):
    s = prs.slides.add_slide(prs.slide_layouts[6])
    add_header(s, "뉴스 · 심리", "NEWS & SENTIMENT")
    items = (sec.bullets or sec.paras) if sec else ["뉴스·심리 정보가 원문에 없습니다."]
    add_bullets(s, items, CONTENT_TOP, size=12, max_items=6)


def slide_risk(prs, sec):
    s = prs.slides.add_slide(prs.slide_layouts[6])
    add_header(s, "리스크", "RISK")
    items = (sec.bullets or sec.paras) if sec else ["리스크 정보가 원문에 없습니다."]
    add_bullets(s, items, CONTENT_TOP, size=12, max_items=6)


def slide_summary(prs, sec, name):
    s = prs.slides.add_slide(prs.slide_layouts[6])
    add_bg(s)
    # 상단 KB 옐로우 띠
    top_band = s.shapes.add_shape(1, 0, 0, SLIDE_W, Emu(150000))
    top_band.fill.solid(); top_band.fill.fore_color.rgb = KB_YELLOW
    top_band.line.fill.background(); top_band.shadow.inherit = False
    _, tf = add_textbox(s, MARGIN, Emu(900000), CONTENT_W, Emu(700000))
    _para(tf, "한 줄 종합", 26, bold=True, color=INK, first=True)
    # 종합 본문: 가장 핵심 한 줄(첫 불릿/문단) 크게, 나머지 보조
    body = []
    if sec:
        body = sec.bullets or sec.paras
    headline = body[0] if body else "종합 의견이 원문에 없습니다."
    _, htf = add_textbox(s, MARGIN, Emu(2050000), CONTENT_W, Emu(2400000),
                         anchor=MSO_ANCHOR.TOP)
    _para(htf, headline, 18, color=INK, first=True, space_after=14)
    for b in body[1:4]:
        _para(htf, b, 12.5, bullet=True, color=SUBTLE, space_after=8)
    _, dtf = add_textbox(s, MARGIN, Emu(SLIDE_H - 600000), CONTENT_W, Emu(400000))
    _para(dtf, "※ 본 자료는 매수·매도 또는 목표가를 단정하지 않으며, 판단 근거까지만 제시합니다.",
          9.5, color=SUBTLE, first=True, space_after=4)
    _para(dtf, DISCLAIMER, 9, color=SUBTLE)


# ──────────────────────────────────────────────────────────────────────────
# 가드레일 체크
# ──────────────────────────────────────────────────────────────────────────
def check_guardrails(md: str) -> list[str]:
    warns = []
    for pat in FORBIDDEN:
        for m in re.finditer(pat, md):
            ctx = md[max(0, m.start() - 25): m.end() + 25].replace("\n", " ")
            warns.append(f"단정/권유 표현 의심: …{ctx.strip()}…")
    return warns


# ──────────────────────────────────────────────────────────────────────────
# 메인
# ──────────────────────────────────────────────────────────────────────────
def build(in_path: Path, out_path: Path) -> Path:
    md = in_path.read_text(encoding="utf-8")
    title, sections = parse_markdown(md)
    name = title or in_path.stem
    name = re.sub(r"\(.*?\)", "", name).strip() or in_path.stem  # '삼성전자 (005930)…' → '삼성전자'
    basis_date = find_basis_date(md)
    buckets = classify(sections)

    # 종목 코드/부제 추출 (표지 부제용)
    code_m = re.search(r"\((\d{6})\)", title or md)
    subtitle = f"{code_m.group(1)}" if code_m else ""

    for w in check_guardrails(md):
        print(f"[가드레일 경고] {w}", file=sys.stderr)

    prs = Presentation()
    prs.slide_width = SLIDE_W
    prs.slide_height = SLIDE_H

    slide_cover(prs, name, basis_date, subtitle)          # 1 표지
    slide_overview(prs, buckets.get("개요"))               # 2 개요
    slide_financials(prs, buckets.get("재무"))             # 3 재무(최근3개년)
    slide_price(prs, buckets.get("가격추세"))              # 4 가격/추세(차트)
    slide_news(prs, buckets.get("뉴스심리"))               # 5 뉴스·심리
    slide_risk(prs, buckets.get("리스크"))                 # 6 리스크
    slide_summary(prs, buckets.get("종합"), name)          # 7 한 줄 종합

    out_path.parent.mkdir(parents=True, exist_ok=True)
    prs.save(str(out_path))
    return out_path


def main(argv=None):
    ap = argparse.ArgumentParser(description="종목 리서치 .md → 디자인된 .pptx")
    ap.add_argument("name", nargs="?", help="종목명 (reports/<종목명>.md 를 읽음)")
    ap.add_argument("--in", dest="in_path", help="입력 .md 경로 (name 대신)")
    ap.add_argument("--out", dest="out_path", help="출력 .pptx 경로")
    ap.add_argument("--reports-dir", default="reports", help="기본 reports 폴더")
    a = ap.parse_args(argv)

    rdir = Path(a.reports_dir)
    if a.in_path:
        in_path = Path(a.in_path)
    elif a.name:
        in_path = rdir / f"{a.name}.md"
    else:
        ap.error("종목명 또는 --in 경로가 필요합니다.")
        return 2

    if not in_path.exists():
        print(f"[오류] 입력 파일이 없습니다: {in_path}", file=sys.stderr)
        return 1

    out_path = Path(a.out_path) if a.out_path else in_path.with_suffix(".pptx")
    result = build(in_path, out_path)
    print(f"[완료] {in_path} → {result}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
