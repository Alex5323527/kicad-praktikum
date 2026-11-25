"""Кнопки при занятом KiCad (AS_BUSY). Запуск Python-ом KiCad из папки практикума:

  "<KiCad>/bin/python.exe" tests/test_plugin_busy.py

Окна и KiCad подменены заглушками; проверка в настоящем KiCad — tests/live_busy.py.
"""
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "plugin"))
import praktikum_check  # noqa: E402
import praktikum_common as pc  # noqa: E402
import praktikum_hint  # noqa: E402
from kipy.errors import ApiError  # noqa: E402
from kipy.proto.common import ApiStatusCode  # noqa: E402

BUSY = ApiError("KiCad returned error: KiCad is busy and cannot respond to API requests right now",
                code=ApiStatusCode.AS_BUSY)
BAD = ApiError("bad", code=ApiStatusCode.AS_BAD_REQUEST)
PASSED = {"ok": True, "id": "001", "level": 1, "passed": True, "new_errors": {}, "report": "C:/r.html",
          "defects": [{"fixed": True, "title": "t", "detail": "d"}]}
HINT = {"ok": True, "defect_no": 1, "level": 2, "texts": ["a", "b"],
        "select": {"refs": ["R1"], "uuids": ["u"], "pos": [1, 2]}, "report": "r"}


class Busy(unittest.TestCase):
    def press(self, module, answer, save=None, text=("плата",), retry=(), select=BUSY):
        """Нажать кнопку: save — ответ на сохранение, text — ответы на запрос содержимого."""
        board = mock.Mock()
        board.save.side_effect = save
        board.get_as_string.side_effect = list(text)
        board.clear_selection.side_effect = select
        seen = {}

        def core(cmd, path, snap):
            seen["text"], seen["snap"] = Path(snap).read_text(encoding="utf-8"), snap
            return answer
        with mock.patch.object(module, "kicad_board", return_value=(None, board)), \
                mock.patch.object(pc, "board_path", return_value="x"), \
                mock.patch.object(pc, "core", side_effect=core), \
                mock.patch.object(pc, "working", side_effect=lambda text, fn: fn()), \
                mock.patch.object(pc, "BUSY_PAUSE", 0), \
                mock.patch.object(pc, "config", return_value={"workspace": seen.setdefault("ws", "Z:/нет")}), \
                mock.patch.object(module, "show") as show, \
                mock.patch.object(pc, "show") as err, \
                mock.patch.object(pc, "ask_retry", side_effect=list(retry)) as ask:
            pc.run(module.main)
        return seen, show, err, ask

    def test_tool_active_checks_snapshot_without_questions(self):
        seen, show, err, ask = self.press(praktikum_check, PASSED, save=[BUSY])
        self.assertEqual(seen["text"], "плата")
        self.assertFalse(Path(seen["snap"]).exists(), "временный снимок не удалён")
        ask.assert_not_called()
        err.assert_not_called()
        self.assertIn("выполнено", show.call_args[0][1])
        self.assertIn("Ctrl+S", show.call_args[0][1])

    def test_no_save_reminder_when_saved(self):
        _, show, _, _ = self.press(praktikum_check, PASSED)
        self.assertNotIn("Ctrl+S", show.call_args[0][1])

    def test_hint_with_tool_active_keeps_text_and_coordinates(self):
        _, show, err, ask = self.press(praktikum_hint, HINT, save=[BUSY])
        self.assertIn("X=1", show.call_args[0][1])
        ask.assert_not_called()
        err.assert_not_called()

    def test_hint_text_survives_any_selection_failure(self):
        _, show, err, _ = self.press(praktikum_hint, HINT, select=NotImplementedError("ReferencePoint"))
        self.assertIn("X=1", show.call_args[0][1])
        err.assert_not_called()

    def test_save_failure_other_than_busy_is_shown(self):
        _, show, err, _ = self.press(praktikum_check, PASSED, save=[BAD])
        err.assert_called_once()
        show.assert_not_called()

    def test_snapshot_refused_asks_then_continues(self):
        seen, show, err, ask = self.press(praktikum_check, PASSED, text=[BUSY] * pc.BUSY_TRIES + ["ок"], retry=[True])
        ask.assert_called_once()
        self.assertEqual(seen["text"], "ок")

    def test_cancel_is_quiet(self):
        seen, show, err, _ = self.press(praktikum_check, PASSED, text=[BUSY] * 50, retry=[False])
        self.assertNotIn("text", seen)
        show.assert_not_called()
        err.assert_not_called()


if __name__ == "__main__":
    unittest.main()
