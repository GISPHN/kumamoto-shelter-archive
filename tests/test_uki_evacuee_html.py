from __future__ import annotations

import sys
from pathlib import Path

import pytest


SCRIPTS_DIR = Path(__file__).resolve().parents[1] / "scripts"
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))

from uki_evacuee_html import parse_uki_html


def _page(observation_html: str, total: int = 114) -> bytes:
    return f"""
    <html><body>
      <p>2026年09月23日更新</p>
      <p>{observation_html}の避難者数を公表します。</p>
      <h3>避難者数一覧</h3>
      <table>
        <tr><th>No</th><th>避難所名</th><th>住所</th><th>避難世帯数</th><th>避難者数</th></tr>
        <tr><td>1</td><td>避難所A</td><td>宇城市A</td><td>40</td><td>54</td></tr>
        <tr><td>2</td><td>避難所B</td><td>宇城市B</td><td>41</td><td>60</td></tr>
        <tr><td colspan="3">合計</td><td>81</td><td>{total}</td><td>2</td></tr>
      </table>
    </body></html>
    """.encode("utf-8")


def test_parser_reads_split_circled_weekday_observation_time() -> None:
    snapshot = parse_uki_html(
        _page("9月22日(<span>㈫曜日</span>)22時00分時点"),
        "https://example.invalid/uki",
    )

    assert snapshot.observed_at_jst == "2026-09-22T22:00+09:00"
    assert snapshot.published_total == 114
    assert [record.evacuee_count for record in snapshot.records] == [54, 60]


def test_parser_keeps_support_for_plain_weekday_text() -> None:
    snapshot = parse_uki_html(
        _page("9月22日(火曜日)22時00分時点"),
        "https://example.invalid/uki",
    )

    assert snapshot.observed_at_jst == "2026-09-22T22:00+09:00"


def test_parser_uses_shelter_sum_for_one_person_published_total_mismatch() -> None:
    with pytest.warns(RuntimeWarning, match="1人差"):
        snapshot = parse_uki_html(
            _page("12月7日(月)22時00分時点", total=113),
            "https://example.invalid/uki",
        )

    assert snapshot.published_total == 114
    assert [record.evacuee_count for record in snapshot.records] == [54, 60]


def test_parser_rejects_published_total_mismatch_over_one_person() -> None:
    with pytest.raises(RuntimeError, match="合計が一致しません"):
        parse_uki_html(
            _page("12月7日(月)22時00分時点", total=112),
            "https://example.invalid/uki",
        )


def test_closed_shelter_with_stale_published_total() -> None:
    page = _page("12月25日(金)22時00分時点", total=132).replace(
        b"</table>", '<tr><td>3</td><td>小川防災拠点センター ※12月25日16時で閉鎖</td><td>宇城市C</td><td>-</td><td>-</td></tr></table>'.encode()
    )
    with pytest.warns(RuntimeWarning, match="施設別合計"):
        snapshot = parse_uki_html(page, "https://example.invalid/uki")
    assert snapshot.published_total == 114
    assert len(snapshot.records) == 2


def test_closed_shelter_without_same_day_closure_does_not_mask_mismatch() -> None:
    page = _page("12月25日(金)22時00分時点", total=132).replace(
        b"</table>", '<tr><td>3</td><td>小川防災拠点センター ※12月24日で閉鎖</td><td>宇城市C</td><td>-</td><td>-</td></tr></table>'.encode()
    )
    with pytest.raises(RuntimeError, match="合計が一致しません"):
        parse_uki_html(page, "https://example.invalid/uki")


def test_missing_count_for_open_shelter_is_rejected() -> None:
    page = _page("12月25日(金)22時00分時点").replace(b"</table>",
        '<tr><td>3</td><td>避難所C</td><td>宇城市C</td><td>-</td><td>-</td></tr></table>'.encode()
    )
    with pytest.raises(RuntimeError, match="施設行"):
        parse_uki_html(page, "https://example.invalid/uki")


def test_uki_current_table_with_same_day_closure() -> None:
    page = """
    <html><body>
      <p>2026年12月25日更新</p>
      <p>12月25日(金)22時00分時点の避難者数を公表します。</p>
      <table>
        <tr><th>No</th><th>避難所名</th><th>住所</th><th>避難世帯数</th><th>避難者数</th><th>車中泊</th></tr>
        <tr><td>5</td><td>松橋東防災拠点センター</td><td>松橋町豊福1786番地</td><td>56</td><td>73</td><td>1</td></tr>
        <tr><td>9</td><td>小川防災拠点センター ※12月25日16時で閉鎖</td><td>小川町江頭100番地</td><td>-</td><td>-</td><td>-</td></tr>
        <tr><td colspan="3">合計</td><td>66</td><td>91</td><td>2</td></tr>
      </table>
    </body></html>
    """.encode()
    with pytest.warns(RuntimeWarning, match="施設別合計"):
        snapshot = parse_uki_html(page, "https://example.invalid/uki")
    assert snapshot.published_total == 73
    assert [r.evacuee_count for r in snapshot.records] == [73]


def _single_open_page(total: int) -> bytes:
    return f"""
    <html><body>
      <p>2026年12月29日更新</p>
      <p>12月28日(月)22時00分時点の避難者数を公表します。</p>
      <table>
        <tr><th>No</th><th>避難所名</th><th>住所</th><th>避難世帯数</th><th>避難者数</th></tr>
        <tr><td>1</td><td>松橋東防災拠点センター</td><td>松橋町豊福1786番地</td><td>54</td><td>71</td></tr>
        <tr><td>2</td><td>小川防災拠点センター ※12月25日16時で閉鎖</td><td>小川町江頭100番地</td><td>-</td><td>-</td></tr>
        <tr><td colspan="3">合計</td><td>56</td><td>{total}</td></tr>
      </table>
    </body></html>
    """.encode()


def test_single_open_shelter_with_two_person_stale_total() -> None:
    with pytest.warns(RuntimeWarning, match="施設別合計"):
        snapshot = parse_uki_html(_single_open_page(73), "https://example.invalid/uki")
    assert snapshot.published_total == 71
    assert [r.evacuee_count for r in snapshot.records] == [71]


@pytest.mark.parametrize("total", [69, 74])
def test_single_open_shelter_rejects_other_large_discrepancies(total: int) -> None:
    with pytest.raises(RuntimeError, match="合計が一致しません"):
        parse_uki_html(_single_open_page(total), "https://example.invalid/uki")
