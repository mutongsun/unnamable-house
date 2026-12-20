import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from app import state as st  # noqa: E402


def make_store() -> st.StateStore:
    tmp = tempfile.mkdtemp(prefix="sparkguard_test_")
    return st.StateStore(os.path.join(tmp, "state.db"))


def test_new_target_is_pending_and_sendable():
    store = make_store()
    assert store.get("小明") is None
    assert store.can_auto_send("小明") is True
    store.close()


def test_sent_today_blocks_auto_resend():
    store = make_store()
    store.set_status("小明", st.SENT, method="emoji", note="ok")
    row = store.get("小明")
    assert row is not None and row.status == st.SENT
    assert row.label == "我方已发"
    assert store.can_auto_send("小明") is False
    store.close()


def test_unverified_blocks_auto_resend():
    store = make_store()
    store.set_status("小明", st.UNVERIFIED, note="未确认到新气泡")
    assert store.can_auto_send("小明") is False
    assert store.get("小明").label == "待核对"
    store.close()


def test_failed_blocks_auto_resend():
    store = make_store()
    store.set_status("小明", st.FAILED, note="找不到会话")
    assert store.can_auto_send("小明") is False
    assert store.get("小明").label == "待核对"
    store.close()


def test_attempts_increase_per_attempt():
    store = make_store()
    store.set_status("小明", st.SENT)
    store.set_status("小明", st.UNVERIFIED)
    assert store.get("小明").attempts == 2
    store.close()


def test_counts_by_status():
    store = make_store()
    store.set_status("A", st.SENT)
    store.set_status("B", st.UNVERIFIED)
    store.set_status("C", st.FAILED)
    counts = store.counts()
    assert counts[st.SENT] == 1
    assert counts[st.UNVERIFIED] == 1
    assert counts[st.FAILED] == 1
    store.close()


def test_reset_day_clears_records():
    store = make_store()
    store.set_status("小明", st.SENT)
    store.reset_day()
    assert store.get("小明") is None
    assert store.can_auto_send("小明") is True
    store.close()
